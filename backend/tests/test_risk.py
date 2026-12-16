from app.services.repositories.changes import get_changes
from app.services.risk.analyzer import analyze_risk
from app.services.rules.mobile_rules import run_rules


def _changeset(files, added=10, deleted=0):
    return {"files": [{"path": p, "category": c, "binary": False} for p, c in files],
            "lines_added": added, "lines_deleted": deleted}


def test_small_safe_change_is_low():
    risk = analyze_risk(_changeset([("README.md", "docs")]), [], ai_review_included=False)
    assert risk["level"] == "low"
    assert risk["impact"]["areas"] == []
    assert any("AI code review not included" in m for m in risk["missing_information"])


def test_login_change_affects_signed_in_users():
    cs = _changeset([("app/src/main/java/com/demo/LoginViewModel.kt", "source")], added=120)
    risk = analyze_risk(cs, [], ai_review_included=False)
    areas = {a["area"]: a for a in risk["impact"]["areas"]}
    assert areas["Authentication"]["users_affected"] == "All users who sign in"
    assert risk["level"] == "medium"                     # 3 (auth) + 1 (size) + 1 (no tests)
    assert any("Authentication:" in r for r in risk["rollout"])


def test_author_is_not_authentication():
    cs = _changeset([("app/src/main/java/AuthorProfile.kt", "source")])
    assert analyze_risk(cs, [], False)["impact"]["areas"] == []


def test_critical_finding_forces_critical_level():
    finding = {"severity": "critical", "title": "Hardcoded secret", "file_path": "a.kt", "line_start": 1}
    risk = analyze_risk(_changeset([("a.kt", "source")]), [finding], ai_review_included=True)
    assert risk["level"] == "critical"
    assert risk["rollout"][0].startswith("Do not release")
    assert risk["confidence"] == "medium"


def test_every_point_is_explained(risky_android_repo):
    cs = get_changes(risky_android_repo)
    risk = analyze_risk(cs, run_rules(risky_android_repo)["findings"], ai_review_included=False)
    assert risk["score"] == sum(f["points"] for f in risk["factors"])
    assert all(f["detail"] for f in risk["factors"])
    names = {a["area"] for a in risk["impact"]["areas"]}
    assert "Permissions & app configuration" in names and "Networking" in names   # Manifest, Api.kt
    assert risk["level"] == "critical"                   # hardcoded API key


def test_tests_reduce_risk():
    with_tests = _changeset([("a/Login.kt", "source"), ("a/LoginTest.kt", "test")])
    without = _changeset([("a/Login.kt", "source")])
    assert analyze_risk(with_tests, [], False)["score"] < analyze_risk(without, [], False)["score"]


def test_score_alone_never_reaches_critical():
    huge = _changeset([(f"app/src/main/java/Login{i}.kt", "source") for i in range(30)]
                      + [("app/src/main/AndroidManifest.xml", "manifest"),
                         ("app/src/main/java/PaymentRepo.kt", "source"),
                         ("app/src/main/java/MainActivity.kt", "source")], added=2000)
    risk = analyze_risk(huge, [], False)
    assert risk["level"] == "high"
    assert sum(f["points"] for f in risk["factors"] if f["factor"].startswith("Touches")) == 5


def test_secrets_store_and_buildkite_changes_are_flagged():
    from app.services.repositories.changes import categorize
    paths = [".a8c-secrets/SPCredentials.swift.age", ".buildkite/commands/release-build.sh",
             "Scripts/Build-Phases/decrypt-secrets.sh", "Simplenote.xcodeproj/project.pbxproj"]
    changeset = {"files": [{"path": p, "binary": p.endswith(".age"), "category": categorize(p)} for p in paths],
                 "lines_added": 150, "lines_deleted": 40}
    risk = analyze_risk(changeset, [], ai_review_included=False)
    names = [f["factor"] for f in risk["factors"]]
    assert "Touches app secrets & signing" in names and "CI/release pipeline changed" in names
    assert "Touches authentication" not in names
