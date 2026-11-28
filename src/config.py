import os
from pathlib import Path

# Base project path (one level above src)
BASE_DIR = Path(__file__).resolve().parent.parent

# Storage configuration
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", BASE_DIR / "dist"))
SOURCES_DIR = Path(os.getenv("SOURCES_DIR", BASE_DIR / "sources"))

# Database path
SQLITE_DB_PATH = Path(os.getenv("SQLITE_DB_PATH", DATA_DIR / "data.db"))

# Server settings - Port 8001 to coexist with metrics-navigation (8000) and cms-core-api (8080)
PORT = int(os.getenv("PORT", 8001))
HOST = os.getenv("HOST", "0.0.0.0")


def get_app_env() -> str:
    return os.getenv("APP_ENV", "local").strip().lower()


def get_internal_service_key() -> str:
    return os.getenv("INTERNAL_SERVICE_KEY", "").strip()


def get_allowed_origins() -> list[str]:
    raw = (
        os.getenv("ALLOWED_ORIGINS")
        or os.getenv("CORS_ORIGINS")
        or "http://localhost:5173,http://localhost:8080"
    )
    origins = [item.strip() for item in raw.split(",") if item.strip()]
    if get_app_env() == "production":
        origins = [origin for origin in origins if origin != "*"]
    return origins


def validate_security_config() -> None:
    if get_app_env() == "production" and not get_internal_service_key():
        raise RuntimeError(
            "INTERNAL_SERVICE_KEY must be configured when APP_ENV=production (fail-closed)"
        )


# Ensure required directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
SOURCES_DIR.mkdir(parents=True, exist_ok=True)
