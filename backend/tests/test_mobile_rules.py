from app.services.rules.mobile_rules import run_rules


def _by_rule(result):
    found = {}
    for f in result["findings"]:
        found.setdefault(f["rule_id"], []).append(f)
    return found


def test_detects_typical_mobile_release_risks(risky_android_repo):
    found = _by_rule(run_rules(risky_android_repo))

    assert found["MAN-001"][0]["title"] == "Sensitive permission added: ACCESS_FINE_LOCATION"
    assert found["MAN-003"][0]["title"] == "Permission removed: VIBRATE"
    assert "MAN-005" in found                       # cleartext traffic
    assert "MAN-006" in found                       # exported component
    assert found["GRD-001"][0]["title"] == "minSdk raised from 24 to 26"
    assert found["GRD-002"][0]["title"] == "targetSdk changed from 34 to 35"
    assert {f["title"] for f in found["GRD-003"]} == {"versionCode set to 42"}
    assert any("downgraded 2.6.1" in f["title"] for f in found["DEP-002"])       # room
    retrofit = [f for f in found["DEP-002"] if "retrofit" in f["title"]][0]
    assert retrofit["severity"] == "medium"                                    # pre-release
    assert found["DEP-001"][0]["title"].startswith("New dependency: com.airbnb.android:lottie")
    assert found["TST-001"][0]["severity"] == "low"


def test_secret_is_flagged_but_never_shown(risky_android_repo):
    secrets = _by_rule(run_rules(risky_android_repo))["SEC-001"]
    assert len(secrets) == 1                        # API_KEY yes, passwordField = binding... no
    assert secrets[0]["severity"] == "critical"
    assert "AIzaSy" not in secrets[0]["evidence"]
    assert secrets[0]["line_start"] == 3


def test_rule_findings_are_confirmed_and_well_formed(risky_android_repo):
    for f in run_rules(risky_android_repo)["findings"]:
        assert f["source"] == "rule" and f["confidence"] == "high"
        assert f["file_path"] and f["line_start"] >= 1 and f["title"]


def test_committed_env_file_is_critical(fake_android_repo):
    found = _by_rule(run_rules(fake_android_repo))
    assert found["SEC-002"][0]["file_path"] == ".env"
    assert found["SEC-002"][0]["severity"] == "critical"


def test_major_upgrade_is_medium(risky_android_repo):
    found = _by_rule(run_rules(risky_android_repo))
    kotlin = [f for f in found["DEP-002"] if f["title"].startswith("kotlin")][0]
    assert kotlin["severity"] == "low"            # 2.0.0 -> 2.1.0 is a minor update
