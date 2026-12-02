from fastapi.testclient import TestClient

from app.api import health
from app.main import app

client = TestClient(app)


def test_health_when_ollama_has_model(monkeypatch):
    monkeypatch.setattr(health, "fetch_ollama_models", lambda url: ["qwen3:8b", "llama3.2:1b"])
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["ollama"] == "reachable"
    assert body["model_installed"] is True


def test_health_when_ollama_is_down(monkeypatch):
    monkeypatch.setattr(health, "fetch_ollama_models", lambda url: None)
    body = client.get("/health").json()
    assert body["ollama"] == "unreachable"
    assert body["model_installed"] is False


def test_dashboard_origin_is_allowed_others_are_not():
    ok = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    other = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in other.headers
