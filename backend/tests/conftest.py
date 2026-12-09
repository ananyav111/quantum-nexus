"""Test fixtures: an isolated PostgreSQL test database seeded with the demo ecosystem."""
import os
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://nexus:nexus_dev_pw@localhost:5432/quantum_nexus_test")
os.environ["DRIFT_SCAN_INTERVAL_MINUTES"] = "0"
os.environ["API_RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["LOGIN_RATE_LIMIT_PER_MINUTE"] = "1000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import seed  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.database import get_engine  # noqa: E402
from app.main import app  # noqa: E402

PW = "QuantumNexus#2026"


@pytest.fixture(scope="session", autouse=True)
def seeded_db():
    assert "test" in get_settings().database_url, "Refusing to run tests against a non-test database"
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parent.parent / "alembic"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")  # exercises the real migrations
    get_engine()
    seed.run(reset_first=True)
    yield


def login(client: TestClient, email: str) -> TestClient:
    r = client.post("/api/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture()
def ciso():
    with TestClient(app) as c:
        yield login(c, "ciso@apexbank.demo")


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
