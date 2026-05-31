from stablewatch.config import settings
from stablewatch.signals.models import Alert, Severity
from stablewatch.sources.defillama import Stablecoin


def check_peg(coin: Stablecoin) -> Alert | None:
    if coin.price is None:
        return None
    deviation = coin.price - coin.peg_target
    bps = abs(deviation) * 10_000
    if bps < settings.peg_warn_bps:
        return None
    severity = Severity.ALERT if bps >= settings.peg_alert_bps else Severity.WARN
    direction = "above" if deviation > 0 else "below"
    return Alert(
        symbol=coin.symbol,
        name=coin.name,
        kind="peg",
        severity=severity,
        headline=f"{coin.symbol} {coin.price:.4f} ({bps:.0f} bps {direction} $1.00)",
        detail=f"mcap ${coin.circulating_usd/1e9:.2f}B on {len(coin.chains)} chain(s)",
    )
