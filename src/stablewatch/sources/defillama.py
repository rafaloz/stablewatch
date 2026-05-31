from dataclasses import dataclass

import httpx

STABLECOINS_URL = "https://stablecoins.llama.fi/stablecoins"
STABLECOIN_PRICES_URL = "https://stablecoins.llama.fi/stablecoinprices"
STABLECOIN_TOTAL_CHART_URL = "https://stablecoins.llama.fi/stablecoincharts/all"


@dataclass(frozen=True)
class Stablecoin:
    id: str
    name: str
    symbol: str
    peg_type: str
    peg_mechanism: str
    gecko_id: str
    yield_bearing: bool
    circulating_usd: float
    prev_day_usd: float
    prev_week_usd: float
    price: float | None
    chains: list[str]

    @property
    def peg_target(self) -> float:
        return 1.0

    @property
    def supply_change_24h_pct(self) -> float:
        if self.prev_day_usd <= 0:
            return 0.0
        return (self.circulating_usd - self.prev_day_usd) / self.prev_day_usd * 100

    @property
    def supply_change_24h_abs(self) -> float:
        return self.circulating_usd - self.prev_day_usd


def _circ(entry: dict, key: str) -> float:
    val = entry.get(key) or {}
    return float(val.get("peggedUSD") or 0.0)


def fetch_stablecoins(top_n: int | None = None, client: httpx.Client | None = None) -> list[Stablecoin]:
    own_client = client is None
    client = client or httpx.Client(timeout=30.0)
    try:
        r = client.get(STABLECOINS_URL, params={"includePrices": "true"})
        r.raise_for_status()
        payload = r.json()
    finally:
        if own_client:
            client.close()

    rows = payload.get("peggedAssets") or []
    coins: list[Stablecoin] = []
    for entry in rows:
        if entry.get("pegType") != "peggedUSD":
            continue
        circ = _circ(entry, "circulating")
        if circ <= 0:
            continue
        coins.append(
            Stablecoin(
                id=str(entry.get("id")),
                name=entry.get("name", ""),
                symbol=entry.get("symbol", "").upper(),
                peg_type=entry["pegType"],
                peg_mechanism=entry.get("pegMechanism", ""),
                gecko_id=entry.get("gecko_id") or "",
                yield_bearing=bool(entry.get("yieldBearing", False)),
                circulating_usd=circ,
                prev_day_usd=_circ(entry, "circulatingPrevDay"),
                prev_week_usd=_circ(entry, "circulatingPrevWeek"),
                price=entry.get("price"),
                chains=list(entry.get("chains") or []),
            )
        )

    coins.sort(key=lambda c: c.circulating_usd, reverse=True)
    if top_n is not None:
        coins = coins[:top_n]
    return coins


def fetch_price_history(days: int = 30, client: httpx.Client | None = None) -> dict[str, list[tuple[int, float]]]:
    """Return {gecko_id: [(unix_ts, price), ...]} for the last `days` days.

    Skips entries where price is missing (None).
    """
    own_client = client is None
    client = client or httpx.Client(timeout=30.0)
    try:
        r = client.get(STABLECOIN_PRICES_URL)
        r.raise_for_status()
        payload = r.json()
    finally:
        if own_client:
            client.close()

    if not isinstance(payload, list) or not payload:
        return {}

    payload = payload[-days:]
    series: dict[str, list[tuple[int, float]]] = {}
    for entry in payload:
        ts = int(entry.get("date") or 0)
        prices = entry.get("prices") or {}
        for gid, price in prices.items():
            if price is None:
                continue
            series.setdefault(gid, []).append((ts, float(price)))
    return series


def fetch_total_mcap_history(days: int = 90, client: httpx.Client | None = None) -> list[tuple[int, float]]:
    """Return [(unix_ts, total_peggedUSD_circulating_usd), ...] for the last `days` days."""
    own_client = client is None
    client = client or httpx.Client(timeout=30.0)
    try:
        r = client.get(STABLECOIN_TOTAL_CHART_URL)
        r.raise_for_status()
        payload = r.json()
    finally:
        if own_client:
            client.close()

    if not isinstance(payload, list):
        return []
    payload = payload[-days:]
    out: list[tuple[int, float]] = []
    for entry in payload:
        ts = int(entry.get("date") or 0)
        circ = (entry.get("totalCirculatingUSD") or {}).get("peggedUSD")
        if circ is None:
            continue
        out.append((ts, float(circ)))
    return out
