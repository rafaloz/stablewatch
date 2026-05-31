"""Curation layer on top of raw DeFiLlama data.

DeFiLlama labels some tokens as `peggedUSD` even when they aren't really
$1-pegged (RWA / yield-bearing instruments that accrue value). We filter
those out of peg-deviation alerts but still keep them for supply alerts.
"""
from __future__ import annotations

from dataclasses import dataclass

from stablewatch.sources.defillama import Stablecoin

# Tokens whose price legitimately drifts from $1 (yield accrual / rebasing
# at NAV) that DeFiLlama hasn't (or hasn't yet) flagged with yieldBearing.
MANUAL_YIELD_BEARING_SYMBOLS: set[str] = {
    "REUSD",  # Resolv reUSD — yield-bearing variant
    "BUIDL",  # BlackRock — rebases supply, price stays ~$1 but treat as RWA
    "APXUSD", # Aave-Prime tokenized USD
}

# Hard upper bound: real USD stablecoins never trade above this. Anything
# above is almost certainly a yield-bearing token mis-tagged as peggedUSD.
PRICE_YIELD_HEURISTIC = 1.02


@dataclass(frozen=True)
class Skip:
    coin: Stablecoin
    reason: str


def is_peg_eligible(coin: Stablecoin) -> tuple[bool, str]:
    """Return (eligible_for_peg_alerts, reason_if_not)."""
    if coin.price is None:
        return False, "no-price"
    if coin.price <= 0:
        return False, "bad-data (price<=0)"
    if coin.yield_bearing:
        return False, "yield-bearing (DeFiLlama)"
    if coin.symbol in MANUAL_YIELD_BEARING_SYMBOLS:
        return False, "yield-bearing (manual)"
    if coin.price > PRICE_YIELD_HEURISTIC:
        return False, f"yield-bearing (price>{PRICE_YIELD_HEURISTIC})"
    return True, ""


def partition_for_peg(coins: list[Stablecoin]) -> tuple[list[Stablecoin], list[Skip]]:
    eligible: list[Stablecoin] = []
    skipped: list[Skip] = []
    for c in coins:
        ok, reason = is_peg_eligible(c)
        if ok:
            eligible.append(c)
        else:
            skipped.append(Skip(coin=c, reason=reason))
    return eligible, skipped
