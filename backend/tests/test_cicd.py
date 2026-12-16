"""CI/CD analysis tests with realistic Android logs and a fake GitHub API."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import cicd as cicd_api
from app.api import pulls as pulls_api
from app.api import repositories
from app.core.config import Settings
from app.main import app
from app.services.cicd.github_actions import commit_runs, pipeline_history
from app.services.cicd.log_analyzer import analyze_log
from app.services.cicd.workflow_checks import check_workflows
from app.services.github.client import GitHubClient
from app.services.repositories import importer

client = TestClient(app)

DEPENDENCY_LOG = """2026-12-01T10:00:00.0000000Z \x1b[32m> Task :app:preBuild\x1b[0m
2026-12-01T10:00:01.0000000Z > Task :app:dataBindingMergeDependencyArtifactsDebug FAILED
2026-12-01T10:00:01.1000000Z FAILURE: Build failed with an exception.
2026-12-01T10:00:01.2000000Z * What went wrong:
2026-12-01T10:00:01.3000000Z Execution failed for task ':app:dataBindingMergeDependencyArtifactsDebug'.
2026-12-01T10:00:01.4000000Z > Could not resolve all files for configuration ':app:debugRuntimeClasspath'.
2026-12-01T10:00:01.5000000Z    > Could not find com.squareup.retrofit2:retrofit:9.9.9.
2026-12-01T10:00:01.6000000Z      Required by: project :app
"""

COMPILE_LOG = """> Task :app:compileDebugKotlin FAILED
e: file:///home/runner/work/app/src/main/java/com/demo/Login.kt:12:5 Unresolved reference: validateEmail
FAILURE: Build failed with an exception.
"""

TEST_LOG = """> Task :app:testDebugUnitTest
com.demo.LoginViewModelTest > rejectsBlankEmail FAILED
    java.lang.AssertionError: expected:<false> but was:<true>
3 tests completed, 1 failed
> Task :app:testDebugUnitTest FAILED
"""


def test_dependency_failure_is_found_with_exact_line():
    result = analyze_log(DEPENDENCY_LOG)
    assert result["primary_category"] == "dependency_resolution"
    assert result["failed_tasks"] == [":app:dataBindingMergeDependencyArtifactsDebug"]
    first = result["errors"][0]
    assert first["line_number"] == 6 and "Could not resolve all files" in first["line"]
    assert "\x1b" not in first["line"] and not first["line"].startswith("2026")   # cleaned
    assert result["hypotheses"][0]["based_on"].startswith("log line 6")
    assert "suggestions, not facts" in result["note"]


def test_compile_error():
    result = analyze_log(COMPILE_LOG)
    assert result["primary_category"] == "compilation"
    assert "Login.kt:12:5" in result["errors"][0]["line"]


def test_test_failure_names_the_failing_test():
    result = analyze_log(TEST_LOG)
    assert result["primary_category"] == "test_failure"
    assert result["failed_tests"] == ["com.demo.LoginViewModelTest > rejectsBlankEmail"]


@pytest.mark.parametrize("line, category", [
    ("java.lang.OutOfMemoryError: Java heap space", "out_of_memory"),
    ("The job running on runner X has exceeded the maximum execution time of 360 minutes.", "timeout"),
    ("Keystore was tampered with, or password was incorrect", "signing"),
    ("Android Gradle plugin requires Java 17 to run. You are currently using Java 11.", "sdk_setup"),
    ("Lint found 3 errors, 12 warnings.", "lint"),
])
def test_other_categories(line, category):
    assert analyze_log(line)["primary_category"] == category


def test_unknown_log_is_honest():
    result = analyze_log("all good\nnothing to see")
    assert result["primary_category"] is None
    assert result["summary"] == "No known failure pattern found in this log."


def test_secrets_in_logs_are_redacted():
    result = analyze_log("Bad credentials for token ghp_" + "a" * 36)
    assert "ghp_" not in result["errors"][0]["line"]


def test_workflow_checks(tmp_path):
    wf = tmp_path / ".github/workflows/android.yml"
    wf.parent.mkdir(parents=True)
    wf.write_text("on: [push]\njobs:\n  build:\n    runs-on: ubuntu-latest\n    steps:\n"
                  "      - uses: actions/checkout@v3\n      - run: ./gradlew assembleDebug\n")
    kinds = {s["kind"] for s in check_workflows(tmp_path, [".github/workflows/android.yml"], True)}
    assert kinds == {"caching", "concurrency", "timeouts", "maintenance", "triggers"}

    wf.write_text("on:\n  pull_request:\nconcurrency:\n  group: x\n  cancel-in-progress: true\n"
                  "jobs:\n  build:\n    timeout-minutes: 30\n    steps:\n      - uses: actions/checkout@v4\n"
                  "      - uses: gradle/actions/setup-gradle@v4\n      - run: ./gradlew build\n")
    assert check_workflows(tmp_path, [".github/workflows/android.yml"], True) == []


def fake_github(head_sha="b" * 40):
    """A tiny fake of the GitHub Actions API."""
    def handler(request):
        path = request.url.path
        q = request.url.params
        if path.endswith("/actions/runs") and q.get("head_sha"):
            return httpx.Response(200, json={"workflow_runs": [
                {"id": 1, "name": "Android CI", "event": "pull_request", "status": "completed",
                 "conclusion": "failure", "run_attempt": 1, "html_url": "https://gh/run/1",
                 "run_started_at": "2026-12-01T10:00:00Z", "updated_at": "2026-12-01T10:12:00Z"}]})
        if path.endswith("/actions/runs"):
            return httpx.Response(200, json={"workflow_runs": [
                {"id": 10, "name": "Android CI", "conclusion": "success", "run_attempt": 2, "head_sha": "c" * 40,
                 "run_started_at": "2026-12-01T09:00:00Z", "updated_at": "2026-12-01T09:10:00Z"},
                {"id": 11, "name": "Android CI", "conclusion": "failure", "run_attempt": 1, "head_sha": "d" * 40,
                 "run_started_at": "2026-12-01T08:00:00Z", "updated_at": "2026-12-01T08:10:00Z"},
                {"id": 12, "name": "Android CI", "conclusion": "success", "run_attempt": 1, "head_sha": "d" * 40,
                 "run_started_at": "2026-12-01T07:00:00Z", "updated_at": "2026-12-01T07:10:00Z"}]})
        if path.endswith("/jobs"):
            return httpx.Response(200, json={"jobs": [
                {"id": 99, "name": "build", "conclusion": "failure" if "/runs/1/" in path else "success",
                 "html_url": "https://gh/job/99",
                 "steps": [{"name": "Gradle build", "conclusion": "failure" if "/runs/1/" in path else "success",
                            "started_at": "2026-12-01T10:00:00Z", "completed_at": "2026-12-01T10:05:00Z"}]}]})
        if path.endswith("/logs"):
            return httpx.Response(302, headers={"Location": "https://logs.example.com/job99.txt"})
        if request.url.host == "logs.example.com":
            assert "authorization" not in request.headers          # token never sent to storage
            return httpx.Response(200, text=DEPENDENCY_LOG)
        return httpx.Response(404)
    return GitHubClient("https://api.github.com", token="test-token", transport=httpx.MockTransport(handler))


def test_commit_runs_downloads_and_analyzes_failed_log():
    result = commit_runs(fake_github(), "o", "r", "b" * 40)
    assert result["status"] == "failed"
    job = result["runs"][0]["failed_jobs"][0]
    assert job["failed_step"] == "Gradle build"
    assert job["analysis"]["primary_category"] == "dependency_resolution"
    assert result["runs"][0]["duration_seconds"] == 720


def test_pipeline_history_finds_flaky_and_slow_steps():
    history = pipeline_history(fake_github(), "o", "r", "main")
    reasons = {f["reason"] for f in history["flaky_candidates"]}
    assert "passed on attempt 2 after failing" in reasons
    assert "both failed and passed on the same commit" in reasons
    assert history["workflows"][0]["failure_rate"] == 0.33
    assert history["slowest_steps"][0]["average_seconds"] == 300


def test_ci_endpoints(monkeypatch, tmp_path, fake_android_repo):
    settings = Settings(data_dir=str(tmp_path / "data"))
    monkeypatch.setattr(repositories, "get_settings", lambda: settings)
    monkeypatch.setattr(importer, "fetch_github_metadata",
                        lambda ref, api_base: {"default_branch": "main", "size_kb": 10, "private": False})
    monkeypatch.setattr(importer, "github_clone_url", lambda ref: fake_android_repo.as_uri())
    monkeypatch.setattr(cicd_api, "get_github_client", lambda: fake_github())
    client.post("/repositories/import", json={"url": "https://github.com/demo/fake-app"})

    report = client.get("/repositories/demo__fake-app/ci").json()
    assert report["status"] == "failed"
    assert report["runs"][0]["failed_jobs"][0]["analysis"]["summary"].startswith("Dependency could not be resolved")
    kinds = {o["kind"] for o in report["optimizations"]}
    assert "slow_step" in kinds and "flaky" in kinds and "concurrency" in kinds
    assert "failing_workflow" not in kinds              # only 3 history runs, below the minimum of 5

    pasted = client.post("/ci/analyze-log", json={"log": COMPILE_LOG}).json()
    assert pasted["primary_category"] == "compilation"


def test_screenshot_failures_get_a_specific_hint():
    log = ("ForYouScreenScreenshotTests > forYouScreenPopulatedFeed FAILED\n"
           "    java.lang.AssertionError at ForYouScreenScreenshotTests.kt:73\n"
           "18 tests completed, 1 failed\n")
    result = analyze_log(log)
    assert result["hypotheses"][0]["title"] == "Screenshot tests differ from their reference images"
    assert result["summary"].startswith("Screenshot tests differ")


def test_buildkite_status_and_external_checks_count_as_ci():
    def handler(request):
        path = request.url.path
        if path.endswith("/actions/runs"):
            return httpx.Response(200, json={"workflow_runs": []})
        if path.endswith("/check-runs"):
            return httpx.Response(200, json={"check_runs": [
                {"name": "Bitrise build", "status": "completed", "conclusion": "success",
                 "html_url": "https://bitrise/1", "app": {"slug": "bitrise", "name": "Bitrise"}},
                {"name": "Android CI", "status": "completed", "conclusion": "success",
                 "app": {"slug": "github-actions", "name": "GitHub Actions"}}]})
        if path.endswith("/status"):
            return httpx.Response(200, json={"statuses": [
                {"context": "buildkite/simplenote-ios", "state": "failure", "target_url": "https://buildkite/9"}]})
        return httpx.Response(404)
    client = GitHubClient("https://api.github.com", token="t", transport=httpx.MockTransport(handler))
    result = commit_runs(client, "o", "r", "a" * 40)
    assert result["status"] == "failed"
    names = [r["name"] for r in result["runs"]]
    assert names == ["Bitrise build", "buildkite/simplenote-ios"]          # Actions check not counted twice
    failed = result["runs"][1]["failed_jobs"][0]
    assert failed["url"] == "https://buildkite/9" and "buildkite" in failed["log_error"]


def test_pending_external_status_means_running():
    def handler(request):
        if request.url.path.endswith("/status"):
            return httpx.Response(200, json={"statuses": [{"context": "ci/jenkins", "state": "pending"}]})
        if request.url.path.endswith("/actions/runs"):
            return httpx.Response(200, json={"workflow_runs": []})
        return httpx.Response(404)
    client = GitHubClient("https://api.github.com", token="t", transport=httpx.MockTransport(handler))
    assert commit_runs(client, "o", "r", "a" * 40)["status"] == "running"


def test_cla_check_is_not_ci_evidence_and_parent_status_not_double_counted():
    def handler(request):
        p = request.url.path
        if p.endswith("/actions/runs"):
            return httpx.Response(200, json={"workflow_runs": []})
        if p.endswith("/status"):
            return httpx.Response(200, json={"statuses": [
                {"context": "cla/google", "state": "success"},
                {"context": "buildkite/app", "state": "failure"},
                {"context": "buildkite/app/ui-test", "state": "failure"}]})
        return httpx.Response(404)
    client = GitHubClient("https://api.github.com", token="t", transport=httpx.MockTransport(handler))
    result = commit_runs(client, "o", "r", "a" * 40)
    assert [r["name"] for r in result["runs"]] == ["buildkite/app/ui-test"]

    def only_cla(request):
        if request.url.path.endswith("/status"):
            return httpx.Response(200, json={"statuses": [{"context": "cla/google", "state": "success"}]})
        if request.url.path.endswith("/actions/runs"):
            return httpx.Response(200, json={"workflow_runs": []})
        return httpx.Response(404)
    client = GitHubClient("https://api.github.com", token="t", transport=httpx.MockTransport(only_cla))
    assert commit_runs(client, "o", "r", "a" * 40)["status"] == "no_runs"
