from functools import lru_cache
import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "deploy"


def load_env_file(path: str) -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith("#") or "=" not in cleaned:
            continue
        key, value = cleaned.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "y", "si", "sí"}


@dataclass(frozen=True)
class Settings:
    google_maps_api_key: str
    carto_api_key: str
    database_url: str
    project_output_dir: str
    google_places_daily_budget_usd: float
    google_places_enable_reviews: bool
    openai_api_key: str
    openai_model: str


@lru_cache
def get_settings() -> Settings:
    load_env_file(".env")
    return Settings(
        google_maps_api_key=os.getenv("GOOGLE_MAPS_API_KEY", ""),
        carto_api_key=os.getenv("CARTO_API_KEY", ""),
        database_url=os.getenv("DATABASE_URL", "sqlite:///data/places_publicos.sqlite"),
        project_output_dir=os.getenv(
            "PROJECT_OUTPUT_DIR",
            str(DEFAULT_OUTPUT_DIR),
        ),
        google_places_daily_budget_usd=float(os.getenv("GOOGLE_PLACES_DAILY_BUDGET_USD", "5")),
        google_places_enable_reviews=env_bool("GOOGLE_PLACES_ENABLE_REVIEWS", False),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-5.6-luna"),
    )
