from stablewatch.config import settings
from stablewatch.signals.models import Alert, Severity
from stablewatch.sources.defillama import Stablecoin


def _fmt_usd(x: float) -> str:
    sign = "-" if x < 0 else "+"
    x = abs(x)
    if x >= 1e9:
        return f"{sign}${x/1e9:.2f}B"
    if x >= 1e6:
        return f"{sign}${x/1e6:.1f}M"
    return f"{sign}${x:,.0f}"


def check_supply_24h(coin: Stablecoin) -> Alert | None:
    if coin.circulating_usd < settings.supply_min_abs_usd:
        return None
    pct = coin.supply_change_24h_pct
    if abs(pct) < settings.supply_warn_pct:
        return None
    severity = Severity.ALERT if abs(pct) >= settings.supply_alert_pct else Severity.WARN
    direction = "minted" if pct > 0 else "burned"
    return Alert(
        symbol=coin.symbol,
        name=coin.name,
        kind="supply_24h",
        severity=severity,
        headline=f"{coin.symbol} {direction} {_fmt_usd(coin.supply_change_24h_abs)} in 24h ({pct:+.2f}%)",
        detail=f"now ${coin.circulating_usd/1e9:.2f}B (was ${coin.prev_day_usd/1e9:.2f}B)",
    )
