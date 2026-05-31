from __future__ import annotations

import argparse
from pathlib import Path

from rich.console import Console
from rich.table import Table

from stablewatch.config import settings
from stablewatch.render.html import render_html, write_html
from stablewatch.render.twitter import build_thread, format_thread
from stablewatch.signals.models import Alert, Severity
from stablewatch.signals.peg import check_peg
from stablewatch.signals.supply import check_supply_24h
from stablewatch.sources.defillama import (
    Stablecoin,
    fetch_price_history,
    fetch_stablecoins,
    fetch_total_mcap_history,
)
from stablewatch.universe import Skip, partition_for_peg

console = Console()

SEVERITY_STYLE = {
    Severity.INFO: "cyan",
    Severity.WARN: "yellow",
    Severity.ALERT: "bold red",
}


def _render_universe(coins: list[Stablecoin]) -> None:
    table = Table(title=f"Universe (top {len(coins)} USD stablecoins by mcap)")
    table.add_column("Symbol")
    table.add_column("Name")
    table.add_column("Mcap", justify="right")
    table.add_column("Price", justify="right")
    table.add_column("24h Δ", justify="right")
    table.add_column("Mech")
    table.add_column("Chains", justify="right")
    for c in coins[:20]:
        price = f"{c.price:.4f}" if c.price is not None else "-"
        pct_str = f"{c.supply_change_24h_pct:+.2f}%"
        table.add_row(
            c.symbol,
            c.name,
            f"${c.circulating_usd/1e9:.2f}B",
            price,
            pct_str,
            c.peg_mechanism or "-",
            str(len(c.chains)),
        )
    console.print(table)


def _render_skipped(skipped: list[Skip]) -> None:
    if not skipped:
        return
    table = Table(title=f"Skipped from peg checks ({len(skipped)})", style="dim")
    table.add_column("Symbol")
    table.add_column("Name")
    table.add_column("Price", justify="right")
    table.add_column("Mcap", justify="right")
    table.add_column("Reason")
    for s in skipped:
        price = f"{s.coin.price:.4f}" if s.coin.price is not None else "-"
        table.add_row(
            s.coin.symbol,
            s.coin.name,
            price,
            f"${s.coin.circulating_usd/1e9:.2f}B",
            s.reason,
        )
    console.print(table)


def _render_alerts(alerts: list[Alert]) -> None:
    if not alerts:
        console.print("[dim]No alerts above thresholds.[/dim]")
        return
    order = {Severity.ALERT: 0, Severity.WARN: 1, Severity.INFO: 2}
    alerts = sorted(alerts, key=lambda a: (order[a.severity], a.kind, a.symbol))
    table = Table(title=f"Alerts ({len(alerts)})")
    table.add_column("Sev")
    table.add_column("Kind")
    table.add_column("Headline")
    table.add_column("Detail", style="dim")
    for a in alerts:
        style = SEVERITY_STYLE[a.severity]
        table.add_row(
            f"[{style}]{a.severity.value.upper()}[/{style}]",
            a.kind,
            a.headline,
            a.detail,
        )
    console.print(table)


def _compute_alerts(coins: list[Stablecoin]) -> tuple[list[Alert], list[Skip]]:
    peg_eligible, peg_skipped = partition_for_peg(coins)
    alerts: list[Alert] = []
    for coin in peg_eligible:
        a = check_peg(coin)
        if a is not None:
            alerts.append(a)
    for coin in coins:
        a = check_supply_24h(coin)
        if a is not None:
            alerts.append(a)
    order = {Severity.ALERT: 0, Severity.WARN: 1, Severity.INFO: 2}
    alerts.sort(key=lambda a: (order[a.severity], a.kind, a.symbol))
    return alerts, peg_skipped


def run_once(
    top_n: int | None,
    html_path: Path | None,
    twitter: bool,
    quiet: bool,
    history: bool,
) -> int:
    coins = fetch_stablecoins(top_n=top_n)
    if not coins:
        console.print("[red]No stablecoins returned from DeFiLlama.[/red]")
        return 1
    alerts, skipped = _compute_alerts(coins)

    if not quiet:
        console.print(
            f"[bold]stablewatch[/bold]  peg±{settings.peg_warn_bps}/{settings.peg_alert_bps} bps  "
            f"supply±{settings.supply_warn_pct}/{settings.supply_alert_pct}%"
        )
        _render_universe(coins)
        _render_skipped(skipped)
        _render_alerts(alerts)

    if html_path is not None:
        price_history: dict[str, list[tuple[int, float]]] = {}
        total_history: list[tuple[int, float]] = []
        if history:
            console.print("[dim]fetching history…[/dim]")
            try:
                price_history = fetch_price_history(days=30)
                total_history = fetch_total_mcap_history(days=90)
            except Exception as exc:  # noqa: BLE001
                console.print(f"[yellow]history fetch failed: {exc} — rendering without charts[/yellow]")
        html = render_html(coins, alerts, skipped, price_history=price_history, total_history=total_history)
        write_html(html_path, html)
        console.print(f"[green]wrote HTML →[/green] {html_path}")

    if twitter:
        tweets = build_thread(coins, alerts)
        console.print()
        console.print("[bold cyan]── Twitter thread (copy/paste) ──[/bold cyan]")
        print(format_thread(tweets))

    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="stablewatch", description="Stablecoin peg + supply monitor")
    parser.add_argument("--top", type=int, default=settings.top_n, help="Top-N stablecoins by mcap")
    parser.add_argument("--html", type=Path, default=None, metavar="PATH", help="Write static HTML report to PATH")
    parser.add_argument("--twitter", action="store_true", help="Print a paste-ready Twitter/X thread")
    parser.add_argument("--quiet", action="store_true", help="Suppress rich console tables (useful with --html/--twitter)")
    parser.add_argument("--no-history", dest="history", action="store_false", help="Skip slow history fetches (dev mode; no sparklines or hero chart)")
    parser.set_defaults(history=True)
    args = parser.parse_args()
    raise SystemExit(run_once(top_n=args.top, html_path=args.html, twitter=args.twitter, quiet=args.quiet, history=args.history))


if __name__ == "__main__":
    main()
