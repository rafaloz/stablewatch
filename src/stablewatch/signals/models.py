from dataclasses import dataclass
from enum import Enum


class Severity(str, Enum):
    INFO = "info"
    WARN = "warn"
    ALERT = "alert"


@dataclass(frozen=True)
class Alert:
    symbol: str
    name: str
    kind: str  # "peg" | "supply_24h" | "supply_snapshot"
    severity: Severity
    headline: str
    detail: str
