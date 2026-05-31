from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="STABLEWATCH_", extra="ignore")

    # Peg deviation in basis points (1bp = 0.01%). 50 bps = 0.5% from $1.
    peg_warn_bps: int = 30
    peg_alert_bps: int = 75

    # Supply-change thresholds vs previous snapshot.
    supply_warn_pct: float = 1.0
    supply_alert_pct: float = 3.0
    supply_min_abs_usd: float = 50_000_000  # ignore tiny coins

    # Universe: top-N stablecoins by mcap on DeFiLlama (None = all).
    top_n: int | None = 40

    snapshots_dir: Path = DATA_DIR / "snapshots"


settings = Settings()