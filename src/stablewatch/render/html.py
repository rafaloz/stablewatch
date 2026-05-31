from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from stablewatch.config import settings
from stablewatch.render.sparkline import area_chart, sparkline
from stablewatch.signals.models import Alert, Severity
from stablewatch.sources.defillama import Stablecoin
from stablewatch.universe import Skip, is_peg_eligible

TEMPLATES_DIR = Path(__file__).parent / "templates"

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
)

PEG_BAR_RANGE_BPS = 300


@dataclass
class MarketState:
    level: str
    label: str
    headline: str
    sub: str


def _fmt_usd(x: float) -> str:
    sign = "-" if x < 0 else "+"
    x = abs(x)
    if x >= 1e9:
        return f"{sign}${x/1e9:.2f}B"
    if x >= 1e6:
        return f"{sign}${x/1e6:.1f}M"
    return f"{sign}${x:,.0f}"


def _market_state(alerts: list[Alert], universe: list[Stablecoin]) -> MarketState:
    has_alert = any(a.severity is Severity.ALERT for a in alerts)
    has_warn = any(a.severity is Severity.WARN for a in alerts)
    n_peg = sum(1 for a in alerts if a.kind == "peg")
    n_supply = sum(1 for a in alerts if a.kind == "supply_24h")
    total_mcap_b = sum(c.circulating_usd for c in universe) / 1e9

    if has_alert:
        return MarketState(
            level="stress",
            label="Stress",
            headline=f"{n_peg} stablecoin{'s' if n_peg != 1 else ''} off peg, {n_supply} large supply move{'s' if n_supply != 1 else ''}",
            sub=f"Tracked universe ${total_mcap_b:.0f}B. Watch the cards below — these are the names under pressure right now.",
        )
    if has_warn:
        return MarketState(
            level="watch",
            label="Watch",
            headline="Minor drift on a few names, market broadly stable",
            sub=f"Tracked universe ${total_mcap_b:.0f}B. Nothing dramatic yet — keep an eye on the warnings below.",
        )
    return MarketState(
        level="calm",
        label="Calm",
        headline="All major stablecoins on peg, no unusual supply flows",
        sub=f"Tracked universe ${total_mcap_b:.0f}B. Nothing crossed the alert thresholds in this run.",
    )


def _build_signal_cards(alerts: list[Alert], universe: list[Stablecoin]) -> list[dict]:
    by_symbol = {c.symbol: c for c in universe}
    order = {Severity.ALERT: 0, Severity.WARN: 1, Severity.INFO: 2}
    cards: list[dict] = []
    for a in sorted(alerts, key=lambda x: (order[x.severity], x.kind, x.symbol)):
        coin = by_symbol.get(a.symbol)
        if a.kind == "peg" and coin is not None and coin.price is not None:
            bps = abs(coin.price - 1.0) * 10_000
            direction = "below" if coin.price < 1.0 else "above"
            cards.append(dict(
                severity=a.severity.value,
                badge=f"Peg drift — {bps:.0f} bps {direction}",
                title=coin.name,
                symbol=coin.symbol,
                line1=f"Trading at ${coin.price:.4f} — {bps:.0f} bps {direction} the $1.00 peg.",
                line2=f"${coin.circulating_usd/1e9:.2f}B circulating on {len(coin.chains)} chain(s).",
            ))
        elif a.kind == "supply_24h" and coin is not None:
            pct = coin.supply_change_24h_pct
            verb = "minted" if pct > 0 else "burned"
            cards.append(dict(
                severity=a.severity.value,
                badge=f"24h supply — {verb}",
                title=coin.name,
                symbol=coin.symbol,
                line1=f"{_fmt_usd(coin.supply_change_24h_abs)} {verb} in 24h ({pct:+.2f}%).",
                line2=f"Now ${coin.circulating_usd/1e9:.2f}B (was ${coin.prev_day_usd/1e9:.2f}B).",
            ))
        else:
            cards.append(dict(
                severity=a.severity.value,
                badge=a.kind,
                title=a.name or a.symbol,
                symbol=a.symbol,
                line1=a.headline,
                line2=a.detail,
            ))
    return cards


def _peg_sparkline(coin: Stablecoin, price_history: dict[str, list[tuple[int, float]]]) -> str:
    series = price_history.get(coin.gecko_id) if coin.gecko_id else None
    if not series:
        return ""
    vals = [p for _, p in series][-30:]
    if len(vals) < 2:
        return ""
    last = vals[-1]
    color = "#f87171" if abs(last - 1.0) >= settings.peg_warn_bps / 10_000 else "#7cd0ff"
    return sparkline(vals, baseline=1.0, color=color, fill=None, width=110, height=24)


def _build_peg_view(
    universe: list[Stablecoin],
    price_history: dict[str, list[tuple[int, float]]],
    limit: int = 15,
) -> list[dict]:
    rows: list[dict] = []
    eligible = [c for c in universe if is_peg_eligible(c)[0]][:limit]
    for c in eligible:
        if c.price is None:
            continue
        deviation_bps = (c.price - 1.0) * 10_000
        half_width = min(abs(deviation_bps) / PEG_BAR_RANGE_BPS * 50, 50)
        if deviation_bps > 0:
            bar_left = 50
            direction = "pos"
        elif deviation_bps < 0:
            bar_left = max(0, 50 - half_width)
            direction = "neg"
        else:
            bar_left = 49.5
            direction = "flat"
            half_width = 1
        rows.append(dict(
            symbol=c.symbol,
            name=c.name,
            price=c.price,
            mcap_b=c.circulating_usd / 1e9,
            direction=direction,
            bar_left=bar_left,
            bar_width=max(half_width, 1),
            sparkline=Markup(_peg_sparkline(c, price_history)),
        ))
    return rows


def _build_supply_view(universe: list[Stablecoin], limit: int = 12) -> list[dict]:
    eligible = [c for c in universe if c.circulating_usd >= settings.supply_min_abs_usd and c.prev_day_usd > 0]
    eligible.sort(key=lambda c: abs(c.supply_change_24h_pct), reverse=True)
    visible = eligible[:limit]
    if not visible:
        return []
    max_abs_pct = max(abs(c.supply_change_24h_pct) for c in visible) or 1.0
    rows = []
    for c in visible:
        pct = c.supply_change_24h_pct
        width = min(abs(pct) / max_abs_pct * 50, 50)
        direction = "pos" if pct > 0 else "neg" if pct < 0 else "flat"
        rows.append(dict(
            symbol=c.symbol,
            name=c.name,
            pct=pct,
            abs_fmt=_fmt_usd(c.supply_change_24h_abs),
            direction=direction,
            bar_width=max(width, 1),
        ))
    return rows


def _hero_chart(total_history: list[tuple[int, float]]) -> tuple[Markup, dict]:
    if not total_history:
        return Markup(""), {}
    svg = area_chart(total_history, width=1000, height=220)
    first_val = total_history[0][1]
    last_val = total_history[-1][1]
    delta = last_val - first_val
    pct = (delta / first_val * 100) if first_val else 0.0
    meta = dict(
        latest=last_val / 1e9,
        change_b=delta / 1e9,
        change_pct=pct,
        from_label=datetime.fromtimestamp(total_history[0][0], tz=timezone.utc).strftime("%b %d, %Y"),
        to_label=datetime.fromtimestamp(total_history[-1][0], tz=timezone.utc).strftime("%b %d, %Y"),
        n_days=len(total_history),
    )
    return Markup(svg), meta


def render_html(
    universe: list[Stablecoin],
    alerts: list[Alert],
    skipped: list[Skip],
    *,
    price_history: dict[str, list[tuple[int, float]]] | None = None,
    total_history: list[tuple[int, float]] | None = None,
) -> str:
    template = _env.get_template("report.html.j2")
    price_history = price_history or {}
    total_history = total_history or []

    total_mcap_b = sum(c.circulating_usd for c in universe) / 1e9
    off_peg_count = sum(1 for a in alerts if a.kind == "peg")
    supply_move_count = sum(1 for a in alerts if a.kind == "supply_24h")
    net_supply_b = sum(c.supply_change_24h_abs for c in universe) / 1e9

    hero_svg, hero_meta = _hero_chart(total_history)

    return template.render(
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        market_state=_market_state(alerts, universe),
        signal_cards=_build_signal_cards(alerts, universe),
        peg_view=_build_peg_view(universe, price_history),
        supply_view=_build_supply_view(universe),
        hero_chart_svg=hero_svg,
        hero_chart=hero_meta,
        universe=universe[:25],
        universe_count=len(universe),
        total_mcap_b=total_mcap_b,
        off_peg_count=off_peg_count,
        supply_move_count=supply_move_count,
        net_supply_b=net_supply_b,
        alerts=alerts,
        skipped=skipped,
        peg_warn=settings.peg_warn_bps,
        peg_alert=settings.peg_alert_bps,
        supply_warn=settings.supply_warn_pct,
        supply_alert=settings.supply_alert_pct,
    )


def write_html(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
