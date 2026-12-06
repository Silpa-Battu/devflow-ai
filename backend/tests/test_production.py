"""Settings used when DevFlow AI runs as a public website."""
import pytest
from fastapi.testclient import TestClient

from app.api import repositories
from app.core import rate_limit
from app.core.config import Settings, get_settings
from app.main import app
from app.services.repositories import importer

client = TestClient(app)


@pytest.fixture
def public_server(monkeypatch, tmp_path, fake_android_repo):
    for k, v in {"AI_ENABLED": "false", "DECISION_TOKEN": "owner-secret", "RATE_LIMIT_PER_HOUR": "3",
                 "DATA_DIR": str(tmp_path / "data")}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    rate_limit.reset()
    monkeypatch.setattr(repositories, "get_settings", lambda: Settings())
    monkeypatch.setattr(importer, "fetch_github_metadata",
                        lambda ref, api_base: {"default_branch": "main", "size_kb": 10, "private": False})
    monkeypatch.setattr(importer, "github_clone_url", lambda ref: fake_android_repo.as_uri())
    yield
    get_settings.cache_clear()
    rate_limit.reset()


def test_health_reports_public_settings(public_server):
    body = client.get("/health").json()
    assert body["ai_enabled"] is False and body["decisions_locked"] is True


def test_ai_features_are_off_but_instant_explanations_work(public_server):
    client.post("/repositories/import", json={"url": "https://github.com/demo/fake-app"})
    assert client.post("/repositories/demo__fake-app/reviews", json={}).status_code == 503
    body = client.post("/assistant/explain", json={"error_text": "Lint found 2 errors"}).json()
    assert body["job_id"] is None and body["quick"]["summary"]


def test_decisions_need_the_owner_token(public_server, monkeypatch):
    from app.api import cicd as cicd_api
    from tests.test_cicd import fake_github
    monkeypatch.setattr(cicd_api, "get_github_client", lambda: fake_github())
    client.post("/repositories/import", json={"url": "https://github.com/demo/fake-app"})
    a = client.post("/repositories/demo__fake-app/assessments", json={}).json()
    denied = client.post(f"/assessments/{a['id']}/decision", json={"decision": "reject", "reviewer": "x"})
    assert denied.status_code == 403
    ok = client.post(f"/assessments/{a['id']}/decision",
                     json={"decision": "reject", "reviewer": "Shilpa", "token": "owner-secret"})
    assert ok.status_code == 200


def test_rate_limit_per_visitor(public_server):
    codes = [client.post("/ci/analyze-log", json={"log": "x"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
