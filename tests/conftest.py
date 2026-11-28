import os
import sys
import tempfile
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

_TMP_ROOT = Path(tempfile.mkdtemp(prefix="ssg_tests_"))
(_TMP_ROOT / "data").mkdir(parents=True, exist_ok=True)
(_TMP_ROOT / "dist").mkdir(parents=True, exist_ok=True)
(_TMP_ROOT / "sources").mkdir(parents=True, exist_ok=True)

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATA_DIR", str(_TMP_ROOT / "data"))
os.environ.setdefault("STORAGE_DIR", str(_TMP_ROOT / "dist"))
os.environ.setdefault("SOURCES_DIR", str(_TMP_ROOT / "sources"))
os.environ.setdefault("SQLITE_DB_PATH", str(_TMP_ROOT / "data" / "test_ssg.db"))
os.environ.setdefault("INTERNAL_SERVICE_KEY", "test-ssg-internal-key")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:8080")

import pytest
from fastapi.testclient import TestClient

from src.config import SQLITE_DB_PATH
from src.main import app
from src.shared.database import init_db


@pytest.fixture
def client():
    init_db(SQLITE_DB_PATH)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def internal_headers():
    return {"X-Internal-Key": os.environ["INTERNAL_SERVICE_KEY"]}
