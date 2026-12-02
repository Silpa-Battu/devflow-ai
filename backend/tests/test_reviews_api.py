"""Review API tests with a fake model and jobs that run immediately (no background thread)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import repositories, reviews
from app.core.config import Settings
from app.llm.base import LLMError
from app.llm.ollama_provider import OllamaProvider
from app.main import app
from app.services.repositories import importer
from app.services.review.jobs import ReviewJobStore
from tests.test_review_services import FakeModel

client = TestClient(app)


class RunNow:
    """Stands in for the background thread pool: runs the job straight away."""
    def submit(self, fn, *args):
        fn(*args)


@pytest.fixture
def setup(monkeypatch, tmp_path, fake_android_repo):
    settings = Settings(data_dir=str(tmp_path / "data"))
    monkeypatch.setattr(repositories, "get_settings", lambda: settings)
    monkeypatch.setattr(reviews, "get_settings", lambda: settings)
    monkeypatch.setattr(importer, "fetch_github_metadata",
                        lambda ref, api_base: {"default_branch": "main", "size_kb": 10, "private": False})
    monkeypatch.setattr(importer, "github_clone_url", lambda ref: fake_android_repo.as_uri())
    monkeypatch.setattr(reviews, "jobs", ReviewJobStore(executor=RunNow()))
    monkeypatch.setattr(reviews, "get_provider", lambda: FakeModel())
    client.post("/repositories/import", json={"url": "https://github.com/demo/fake-app"})


def test_review_job_completes(setup):
    response = client.post("/repositories/demo__fake-app/reviews", json={})
    assert response.status_code == 202, response.text
    job = client.get(f"/reviews/{response.json()['id']}").json()
    assert job["status"] == "completed"
    assert job["result"]["overall_risk"] == "critical"
    titles = [f["title"] for f in job["result"]["findings"]]
    assert "Email validation removed" in titles
    assert "Secret file committed: .env" in titles
    assert len(client.get("/repositories/demo__fake-app/reviews").json()) == 1


def test_review_rejects_bad_ref(setup):
    response = client.post("/repositories/demo__fake-app/reviews", json={"base": "--evil"})
    assert response.status_code == 400


def test_unknown_review_is_404(setup):
    assert client.get("/reviews/000000000000").status_code == 404
    assert client.get("/reviews/../../etc").status_code == 404


def _ollama_answering(content=None, status=200):
    def handler(request):
        body = json.loads(request.content)
        assert body["think"] is False and body["stream"] is False
        return httpx.Response(status, json={"message": {"content": content}})
    return OllamaProvider("http://ollama", "qwen3:8b", timeout=5, transport=httpx.MockTransport(handler))


def test_ollama_provider_parses_json():
    provider = _ollama_answering('<think></think>{"summary": "ok", "findings": []}')
    assert provider.generate_json("s", "p", {}) == {"summary": "ok", "findings": []}


@pytest.mark.parametrize("content, status", [("not json", 200), ("[1, 2]", 200), ("{}", 500)])
def test_ollama_provider_errors(content, status):
    with pytest.raises(LLMError):
        _ollama_answering(content, status).generate_json("s", "p", {})


def test_rules_endpoint(setup):
    response = client.get("/repositories/demo__fake-app/rules")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["severity_counts"]["critical"] == 1
    assert body["findings"][0]["id"] == "R001"


def test_risk_endpoint(setup):
    body = client.get("/repositories/demo__fake-app/risk").json()
    assert body["level"] == "critical"                  # committed .env
    assert body["review_id"] == ""

    job = client.post("/repositories/demo__fake-app/reviews", json={}).json()
    with_ai = client.get("/repositories/demo__fake-app/risk", params={"review_id": job["id"]}).json()
    assert with_ai["confidence"] == "medium"
    assert with_ai["finding_counts"]["high"] == 1       # the AI finding is now included

    other = client.get("/repositories/demo__fake-app/risk",
                       params={"base": "HEAD~1", "head": "HEAD~1", "review_id": job["id"]})
    assert other.status_code == 400                      # review was for different commits
