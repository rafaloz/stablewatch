"""Generate a paste-ready Twitter/X thread from the latest signals.

Designed for manual posting. Each tweet is <= 280 characters.
"""
from __future__ import annotations

from datetime import datetime, timezone

from stablewatch.signals.models import Alert, Severity
from stablewatch.sources.defillama import Stablecoin

MAX_TWEET = 280
SEVERITY_EMOJI = {Severity.ALERT: "🚨", Severity.WARN: "⚠️", Severity.INFO: "ℹ️"}


def _fmt_usd(x: float) -> str:
    sign = "-" if x < 0 else "+"
    x = abs(x)
    if x >= 1e9:
        return f"{sign}${x/1e9:.2f}B"
    if x >= 1e6:
        return f"{sign}${x/1e6:.0f}M"
    return f"{sign}${x:,.0f}"


def _alert_line(a: Alert) -> str:
    emoji = SEVERITY_EMOJI.get(a.severity, "•")
    return f"{emoji} {a.headline}"


def build_thread(universe: list[Stablecoin], alerts: list[Alert]) -> list[str]:
    """Return list of tweet strings (each <=280 chars)."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    order = {Severity.ALERT: 0, Severity.WARN: 1, Severity.INFO: 2}
    ranked = sorted(alerts, key=lambda a: (order[a.severity], a.kind, a.symbol))

    total_mcap = sum(c.circulating_usd for c in universe) / 1e9
    top3 = universe[:3]
    top3_str = ", ".join(f"{c.symbol} ${c.circulating_usd/1e9:.1f}B" for c in top3)

    head = (
        f"📊 Stablecoin pulse — {ts}\n\n"
        f"USD stablecoin mcap tracked: ${total_mcap:.1f}B across {len(universe)} coins\n"
        f"Top: {top3_str}\n\n"
        f"{len(ranked)} signal{'s' if len(ranked)!=1 else ''} fired this run 👇"
    )

    tweets: list[str] = [head[:MAX_TWEET]]

    if not ranked:
        tweets.append("No peg deviations or material supply changes right now. Market quiet. 😴")
        return tweets

    # Group up to 3 signals per tweet to keep threads short and readable.
    chunk: list[str] = []
    for a in ranked:
        line = _alert_line(a)
        # detail truncated to keep tweet under 280 chars when joined
        detail = f"  ↳ {a.detail}" if a.detail else ""
        candidate = "\n".join(chunk + [line, detail] if detail else chunk + [line])
        if len(candidate) > MAX_TWEET - 4:  # leave room for trailing newline
            if chunk:
                tweets.append("\n".join(chunk))
            chunk = [line] + ([detail] if detail else [])
        else:
            chunk.append(line)
            if detail:
                chunk.append(detail)
    if chunk:
        tweets.append("\n".join(chunk))

    tweets.append(
        "Data: DeFiLlama. Yield-bearing/RWA tokens excluded from peg checks; supply alerts still apply.\n"
        "More at stablewatch (link)."
    )
    return tweets


def format_thread(tweets: list[str]) -> str:
    return "\n\n---\n\n".join(f"[{i+1}/{len(tweets)}]\n{t}" for i, t in enumerate(tweets))
