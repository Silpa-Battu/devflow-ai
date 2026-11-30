"""API tests. GitHub is replaced by the local fake repo, so no internet is needed."""
import pytest
from fastapi.testclient import TestClient

from app.api import repositories
from app.core.config import Settings
from app.main import app
from app.services.repositories import importer

client = TestClient(app)


@pytest.fixture
def offline_github(monkeypatch, tmp_path, fake_android_repo):
    settings = Settings(data_dir=str(tmp_path / "data"))
    monkeypatch.setattr(repositories, "get_settings", lambda: settings)
    monkeypatch.setattr(importer, "fetch_github_metadata",
                        lambda ref, api_base: {"default_branch": "main", "size_kb": 10, "private": False})
    monkeypatch.setattr(importer, "github_clone_url", lambda ref: fake_android_repo.as_uri())


def test_import_then_changes(offline_github):
    response = client.post("/repositories/import", json={"url": "https://github.com/demo/fake-app"})
    assert response.status_code == 200, response.text
    repo = response.json()
    assert repo["id"] == "demo__fake-app"
    assert "Android" in repo["detection"]["platforms"]
    assert repo["already_imported"] is False

    again = client.post("/repositories/import", json={"url": "https://github.com/demo/fake-app"})
    assert again.json()["already_imported"] is True

    assert [r["id"] for r in client.get("/repositories").json()] == ["demo__fake-app"]
    assert len(client.get("/repositories/demo__fake-app/commits").json()) == 2

    changeset = client.get("/repositories/demo__fake-app/changes").json()
    assert changeset["files_changed"] == 3
    assert changeset["sensitive_files"] == [".env"]


def test_bad_url_is_400(offline_github):
    response = client.post("/repositories/import", json={"url": "https://evil.com/x/y"})
    assert response.status_code == 400


def test_unknown_repo_is_404(offline_github):
    assert client.get("/repositories/nobody__nothing/changes").status_code == 404


def test_unsafe_ref_is_400(offline_github):
    client.post("/repositories/import", json={"url": "https://github.com/demo/fake-app"})
    response = client.get("/repositories/demo__fake-app/changes", params={"base": "--output=x"})
    assert response.status_code == 400
