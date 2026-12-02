"""PR mode tests: a local repo plays GitHub, including a refs/pull/1/head ref."""
import subprocess

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import pulls as pulls_api
from app.api import repositories
from app.core.config import Settings
from app.main import app
from app.services.github.client import GitHubClient, GitHubError
from app.services.repositories import importer, pulls

client = TestClient(app)


def _git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e.com", *args],
                          cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


@pytest.mark.parametrize("url, expected", [
    ("https://github.com/android/nowinandroid/pull/2142", ("android", "nowinandroid", 2142)),
    ("https://github.com/android/nowinandroid/pull/2142/files", ("android", "nowinandroid", 2142)),
])
def test_parse_pr_url(url, expected):
    assert pulls.parse_pr_url(url) == expected


@pytest.mark.parametrize("url", ["https://github.com/a/b", "https://github.com/a/b/pull/x",
                                 "https://gitlab.com/a/b/merge_requests/1"])
def test_rejects_bad_pr_urls(url):
    with pytest.raises(pulls.PullRequestError):
        pulls.parse_pr_url(url)


def test_github_client_reads_pull_request():
    def handler(request):
        if request.url.path.endswith("/pulls/7"):
            return httpx.Response(200, json={
                "number": 7, "title": "Add login", "user": {"login": "dev"}, "state": "open",
                "merged_at": None, "html_url": "https://github.com/o/r/pull/7",
                "base": {"ref": "main", "sha": "a" * 40}, "head": {"ref": "feat", "sha": "b" * 40},
                "changed_files": 3, "additions": 10, "deletions": 2})
        return httpx.Response(200, json={"merge_base_commit": {"sha": "c" * 40}})
    gh = GitHubClient("https://api.github.com", transport=httpx.MockTransport(handler))
    info = gh.get_pull_request("o", "r", 7)
    assert info["merge_base_sha"] == "c" * 40 and info["head_ref"] == "feat"


def test_github_client_rate_limit_message():
    gh = GitHubClient("https://api.github.com",
                      transport=httpx.MockTransport(lambda r: httpx.Response(403, json={})))
    with pytest.raises(GitHubError, match="GITHUB_TOKEN"):
        gh.get_json("/x")


@pytest.fixture
def repo_with_pr(fake_android_repo):
    """Add a PR branch to the fake repo, published as refs/pull/1/head like GitHub does."""
    base = _git(fake_android_repo, "rev-parse", "HEAD")
    _git(fake_android_repo, "checkout", "-q", "-b", "feature/location")
    manifest = fake_android_repo / "app/src/main/AndroidManifest.xml"
    manifest.write_text('<manifest>\n    <uses-permission android:name="android.permission.CAMERA" />\n'
                        '</manifest>\n', encoding="utf-8")
    _git(fake_android_repo, "commit", "-q", "-am", "Add camera")
    head = _git(fake_android_repo, "rev-parse", "HEAD")
    _git(fake_android_repo, "update-ref", "refs/pull/1/head", head)
    _git(fake_android_repo, "checkout", "-q", "-")
    return fake_android_repo, base, head


def test_import_pull_request_end_to_end(monkeypatch, tmp_path, repo_with_pr):
    repo, base, head = repo_with_pr
    settings = Settings(data_dir=str(tmp_path / "data"))
    monkeypatch.setattr(repositories, "get_settings", lambda: settings)
    monkeypatch.setattr(pulls_api, "get_settings", lambda: settings)
    monkeypatch.setattr(importer, "fetch_github_metadata",
                        lambda ref, api_base: {"default_branch": "main", "size_kb": 10, "private": False})
    monkeypatch.setattr(importer, "github_clone_url", lambda ref: repo.as_uri())

    class FakeGitHub:
        def get_pull_request(self, owner, name, number):
            return {"number": 1, "title": "Add camera", "author": "dev", "state": "open",
                    "url": "https://github.com/demo/fake-app/pull/1", "base_ref": "main",
                    "head_ref": "feature/location", "base_sha": base, "head_sha": head,
                    "merge_base_sha": base, "github_changed_files": 1, "additions": 1, "deletions": 0}
    monkeypatch.setattr(pulls_api, "get_github_client", lambda: FakeGitHub())

    response = client.post("/pulls/import", json={"url": "https://github.com/demo/fake-app/pull/1"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert [f["path"] for f in body["changes"]["files"]] == ["app/src/main/AndroidManifest.xml"]

    # The PR commits can now be used with the rules endpoint
    rules = client.get("/repositories/demo__fake-app/rules", params={"base": base, "head": head}).json()
    assert any(f["title"] == "Sensitive permission added: CAMERA" for f in rules["findings"])

    assert client.get("/repositories/demo__fake-app/pulls/1").json()["head_sha"] == head

    # Shortcut route: rules by PR number
    pr_rules = client.get("/repositories/demo__fake-app/pulls/1/rules").json()
    assert any(f["rule_id"] == "MAN-001" for f in pr_rules["findings"])
    assert client.get("/repositories/demo__fake-app/pulls/99/rules").status_code == 404
