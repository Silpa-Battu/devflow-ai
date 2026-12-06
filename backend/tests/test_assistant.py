"""Explainable AI assistant: facts first, grounded AI explanation, honest fallback."""
import pytest
from fastapi.testclient import TestClient

from app import cli
from app.api import assistant as assistant_api
from app.api import repositories
from app.core.config import Settings
from app.llm.base import LLMError, LLMProvider
from app.main import app
from app.services.assistant.context import code_snippet, extract_locations, locate
from app.services.assistant.explainer import explain, gather_facts, quick_explanation, validate_explanation
from app.services.repositories import importer
from app.services.review.jobs import ReviewJobStore

client = TestClient(app)
LOGIN = "app/src/main/java/com/demo/Login.kt"
COMPILE_ERROR = ("> Task :app:compileDebugKotlin FAILED\n"
                 "e: file:///home/runner/work/app/app/src/main/java/com/demo/Login.kt:2:5 Unresolved reference: validate\n")


class FakeExplainer(LLMProvider):
    def __init__(self, fail=False):
        self.fail = fail

    @property
    def name(self):
        return "fake/explainer"

    def generate_json(self, system, prompt, schema):
        if self.fail:
            raise LLMError("model timed out")
        assert "log line 2" in prompt and "println(email)" in prompt   # facts reached the model
        return {
            "summary": "A function was removed but is still called.",
            "what_happened": "Login.kt calls validate(), which no longer exists.",
            "root_causes": [
                {"cause": "validate() was deleted", "based_on": "log line 2", "confidence": "high"},
                {"cause": "A Gradle cache issue", "based_on": "Foo.kt:99", "confidence": "high"},
            ],
            "fix_steps": [{"step": "Restore validate()", "detail": "Or update the call site.", "code": "fun validate() {}"}],
            "verify": "Run ./gradlew compileDebugKotlin",
            "prevent": "Search for callers before deleting functions.",
        }


@pytest.mark.parametrize("text, expected", [
    (COMPILE_ERROR, ("home/runner/work/app/app/src/main/java/com/demo/Login.kt", 2)),
    ("at com.demo.Login.check(Login.kt:12)", ("Login.kt", 12)),
    ("/Users/ci/App/LoginView.swift:42:9: error: cannot find 'vm'", ("Users/ci/App/LoginView.swift", 42)),
])
def test_extract_locations(text, expected):
    assert extract_locations(text)[0] == expected


def test_locate_ci_path_in_repo():
    files = [LOGIN, "app/src/test/java/com/demo/LoginTest.kt"]
    assert locate("home/runner/work/app/app/src/main/java/com/demo/Login.kt", files) == LOGIN
    assert locate("Login.kt", files) == LOGIN
    assert locate("Missing.kt", files) is None


def test_snippet_marks_line_and_never_reads_secrets(fake_android_repo):
    snip = code_snippet(fake_android_repo, LOGIN, 2)
    assert "    2> " in snip["code"] and "println(email)" in snip["code"]
    assert code_snippet(fake_android_repo, ".env", 1) is None


def test_facts_find_the_failing_code(fake_android_repo):
    facts = gather_facts(COMPILE_ERROR, "why does my build fail?", fake_android_repo)
    assert facts["log"]["primary_category"] == "compilation"
    assert facts["code"][0]["path"] == LOGIN and facts["code"][0]["line"] == 2
    assert quick_explanation(facts)["source"] == "devflow-rules"


def test_ai_explanation_is_checked_against_facts(fake_android_repo):
    facts = gather_facts(COMPILE_ERROR, "", fake_android_repo)
    result = explain(facts, FakeExplainer())
    assert result["source"] == "ai" and result["model"] == "fake/explainer"
    grounded = {c["cause"]: c for c in result["root_causes"]}
    assert grounded["validate() was deleted"]["grounded"] is True
    bad = grounded["A Gradle cache issue"]
    assert bad["grounded"] is False and bad["confidence"] == "low"   # cites a file not in the facts


def test_ai_failure_falls_back_to_instant_explanation(fake_android_repo):
    facts = gather_facts(COMPILE_ERROR, "", fake_android_repo)
    result = explain(facts, FakeExplainer(fail=True))
    assert result["source"] == "devflow-rules" and result["ai_error"] == "model timed out"
    assert result["fix_steps"]


def test_explaining_a_finding():
    finding = {"title": "Cleartext (HTTP) traffic enabled", "description": "Unencrypted traffic.",
               "recommendation": "Use HTTPS.", "file_path": "app/src/main/AndroidManifest.xml",
               "line_start": 4, "confidence": "high", "source": "rule", "severity": "high", "evidence": "x"}
    quick = quick_explanation(gather_facts(finding=finding))
    assert quick["fix_steps"][0]["detail"] == "Use HTTPS."


def test_validator_drops_junk():
    out = validate_explanation({"root_causes": ["junk", {"cause": "x", "based_on": "", "confidence": "sure"}],
                                "fix_steps": [{"detail": "no step name"}]}, {"code": [], "log": None})
    assert out["root_causes"][0]["grounded"] is False and out["root_causes"][0]["confidence"] == "low"
    assert out["fix_steps"] == []


class RunNow:
    def submit(self, fn, *args):
        fn(*args)


def test_assistant_api(monkeypatch, tmp_path, fake_android_repo):
    settings = Settings(data_dir=str(tmp_path / "data"))
    monkeypatch.setattr(repositories, "get_settings", lambda: settings)
    monkeypatch.setattr(importer, "fetch_github_metadata",
                        lambda ref, api_base: {"default_branch": "main", "size_kb": 10, "private": False})
    monkeypatch.setattr(importer, "github_clone_url", lambda ref: fake_android_repo.as_uri())
    monkeypatch.setattr(assistant_api, "jobs", ReviewJobStore(executor=RunNow(), folder_name="assistant"))
    monkeypatch.setattr(assistant_api, "get_provider", lambda: FakeExplainer())
    client.post("/repositories/import", json={"url": "https://github.com/demo/fake-app"})

    body = client.post("/assistant/explain", json={"error_text": COMPILE_ERROR, "repo_id": "demo__fake-app"}).json()
    assert body["facts"]["code"][0]["path"] == LOGIN
    assert body["quick"]["summary"]
    job = client.get(f"/assistant/jobs/{body['job_id']}").json()
    assert job["status"] == "completed" and job["result"]["source"] == "ai"

    assert client.post("/assistant/explain", json={}).status_code == 400
    assert client.get("/assistant/jobs/../../etc").status_code == 404


def test_cli_explain_without_ai(fake_android_repo, tmp_path, capsys):
    log = tmp_path / "build.log"
    log.write_text(COMPILE_ERROR)
    assert cli.main(["explain", "--log", str(log), "--repo", str(fake_android_repo), "--no-ai"]) == 0
    out = capsys.readouterr().out
    assert "FACTS" in out and LOGIN in out and "Code does not compile" in out


def test_grounding_accepts_real_facts_in_any_wording(fake_android_repo):
    facts = gather_facts(COMPILE_ERROR, "", fake_android_repo)
    raw = {"root_causes": [
        {"cause": "a", "based_on": "lines 1-3 of Login.kt", "confidence": "medium"},          # shown file
        {"cause": "b", "based_on": "log line 2 [compilation]: e: file:///...", "confidence": "high"},
        {"cause": "c", "based_on": "log line 999", "confidence": "high"},                     # not in the log
        {"cause": "d", "based_on": "my experience", "confidence": "high"},
    ]}
    result = {c["cause"]: c["grounded"] for c in validate_explanation(raw, facts)["root_causes"]}
    assert result == {"a": True, "b": True, "c": False, "d": False}
