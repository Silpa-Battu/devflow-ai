import pytest
from fastapi.testclient import TestClient

from app.api import cicd as cicd_api
from app.api import repositories
from app.core.config import Settings
from app.main import app
from app.services.release import store
from app.services.release.policy import decide
from app.services.release.report import to_markdown
from app.services.repositories import importer
from tests.test_cicd import fake_github

client = TestClient(app)

LOW_RISK = {"level": "low", "score": 1, "impact": {"summary": "No sensitive areas."}}
CI_PASSED = {"status": "passed", "runs": []}


def _finding(severity, source="rule"):
    return {"severity": severity, "title": f"{severity} issue", "file_path": "a.kt",
            "line_start": 1, "source": source}


def test_clean_change_with_review_is_ready():
    assert decide([], LOW_RISK, CI_PASSED, review_included=True)["status"] == "ready"


def test_critical_finding_blocks():
    result = decide([_finding("critical")], LOW_RISK, CI_PASSED, True)
    assert result["status"] == "blocked"
    assert "critical finding" in result["blockers"][0]


def test_failed_ci_blocks():
    ci = {"status": "failed", "runs": [{"name": "Build", "failed_jobs": [{"name": "test"}]}]}
    result = decide([], LOW_RISK, ci, True)
    assert result["status"] == "blocked" and "Build / test" in result["blockers"][0]


@pytest.mark.parametrize("ci", [None, {"status": "no_runs"}, {"status": "running"}])
def test_missing_ci_means_insufficient_evidence(ci):
    assert decide([], LOW_RISK, ci, True)["status"] == "insufficient_evidence"


def test_warnings_only():
    risky = {"level": "high", "score": 9, "impact": {"summary": "Touches login."}}
    result = decide([_finding("high", "llm")], risky, CI_PASSED, review_included=False,
                    policy={"warn_without_ai_review": True})
    assert result["status"] == "ready_with_warnings"
    assert len(result["warnings"]) == 3          # high finding, no AI review, high risk


def test_optional_ai_review_not_run_is_skipped_by_default():
    result = decide([], LOW_RISK, CI_PASSED, review_included=False)
    assert result["status"] == "ready"
    assert {c["check"]: c["result"] for c in result["checks"]}["AI code review"] == "skipped"


def test_risk_warning_names_factors_when_no_area():
    risk = {"level": "medium", "score": 4, "impact": {"summary": "No sensitive app areas detected.", "areas": []},
            "factors": [{"factor": "Change size", "points": 2}, {"factor": "Build configuration changed", "points": 1}]}
    w = decide([], risk, CI_PASSED, True)["warnings"][0]
    assert w == "Release risk is medium: driven by change size, build configuration changed."


def test_policy_can_require_ai_review():
    result = decide([], LOW_RISK, CI_PASSED, False, policy={"require_ai_review": True})
    assert result["status"] == "insufficient_evidence"


def _saved(tmp_path, status="blocked"):
    return store.save(tmp_path, {"repo_id": "r", "status": status})


def test_decision_is_recorded_once(tmp_path):
    item = _saved(tmp_path, "ready")
    done = store.record_decision(tmp_path, item["id"], "approve", "Shilpa", "")
    assert done["decision"]["decision"] == "approve" and not done["decision"]["overrode_recommendation"]
    with pytest.raises(store.DecisionError, match="already recorded"):
        store.record_decision(tmp_path, item["id"], "reject", "Shilpa", "")


def test_override_needs_justification(tmp_path):
    item = _saved(tmp_path, "blocked")
    with pytest.raises(store.DecisionError, match="justification"):
        store.record_decision(tmp_path, item["id"], "approve", "Shilpa", "ok")
    done = store.record_decision(tmp_path, item["id"], "approve", "Shilpa", "Hotfix approved by lead, risk accepted")
    assert done["decision"]["overrode_recommendation"] is True


@pytest.mark.parametrize("decision, reviewer", [("ship-it", "Shilpa"), ("approve", "  ")])
def test_bad_decisions_rejected(tmp_path, decision, reviewer):
    item = _saved(tmp_path, "ready")
    with pytest.raises(store.DecisionError):
        store.record_decision(tmp_path, item["id"], decision, reviewer, "")


def test_unknown_or_unsafe_ids(tmp_path):
    for bad in ("000000000000", "../../etc/passwd"):
        with pytest.raises(store.AssessmentNotFound):
            store.get(tmp_path, bad)


def test_full_release_flow(monkeypatch, tmp_path, fake_android_repo):
    settings = Settings(data_dir=str(tmp_path / "data"))
    monkeypatch.setattr(repositories, "get_settings", lambda: settings)
    monkeypatch.setattr(importer, "fetch_github_metadata",
                        lambda ref, api_base: {"default_branch": "main", "size_kb": 10, "private": False})
    monkeypatch.setattr(importer, "github_clone_url", lambda ref: fake_android_repo.as_uri())
    monkeypatch.setattr(cicd_api, "get_github_client", lambda: fake_github())
    client.post("/repositories/import", json={"url": "https://github.com/demo/fake-app"})

    response = client.post("/repositories/demo__fake-app/assessments", json={})
    assert response.status_code == 201, response.text
    a = response.json()
    assert a["status"] == "blocked"                       # committed .env + failing CI
    assert any("CI failed" in b for b in a["blockers"])
    assert a["decision"]["decision"] is None
    assert a["ci_status"] == "failed" and a["ci_summary"]
    assert a["ci"]["runs"][0]["failed_jobs"][0]["failed_step"] == "Gradle build"

    bad = client.post(f"/assessments/{a['id']}/decision", json={"decision": "approve", "reviewer": "Shilpa"})
    assert bad.status_code == 400                         # override without justification
    ok = client.post(f"/assessments/{a['id']}/decision",
                     json={"decision": "reject", "reviewer": "Shilpa", "note": "Remove .env and fix CI"})
    assert ok.json()["decision"]["decision"] == "reject"

    report = client.get(f"/assessments/{a['id']}/report.md").text
    assert "BLOCKED" in report and "REJECT" in report and "Secret file committed" in report
    assert len(client.get("/repositories/demo__fake-app/assessments").json()) == 1

    summary = client.get("/dashboard/summary").json()
    assert summary["repositories"] == 1 and summary["assessments"] == 1
    assert summary["by_status"]["blocked"] == 1 and summary["decisions"] == 1
    assert summary["ci_results"]["failed"] == 1
    assert summary["recent"][0]["decision"] == "reject"
    assert a["duration_seconds"] is not None


def test_ai_review_can_be_skipped_without_warning():
    result = decide([], LOW_RISK, None, False,
                    policy={"evaluate_ci": False, "warn_without_ai_review": False})
    assert result["status"] == "ready"
    assert {c["check"]: c["result"] for c in result["checks"]}["AI code review"] == "skipped"
