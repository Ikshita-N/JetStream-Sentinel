import os, sys, tempfile, pathlib
_tmp = tempfile.mkdtemp(prefix="sentinel-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["PII_VAULT_DATABASE_URL"] = f"sqlite:///{_tmp}/vault.db"
os.environ["APP_MODE"] = "mock"
os.environ["SEED_ON_STARTUP"] = "true"
os.environ["AUTO_PROCESS_SEED"] = "true"
os.environ["QA_SAMPLE_RATE"] = "0.10"
os.environ["USE_PRESIDIO"] = "false"
os.environ["DEMO_ACCESS_TOKEN"] = ""
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

H = {"X-Demo-Token": "jetstream-demo", "X-Reviewer": "test-reviewer"}


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def headers():
    return dict(H)
