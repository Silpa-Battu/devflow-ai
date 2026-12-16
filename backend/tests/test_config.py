"""Team settings from .devflow.yml."""
import json
import subprocess

from app import cli
from app.services.config import apply_config, parse_config, path_matches
from app.services.risk.analyzer import analyze_risk
from app.services.rules.mobile_rules import run_rules


def _commit_config(repo, text):
    (repo / ".devflow.yml").write_text(text, encoding="utf-8")
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e.com", "commit", "-q", "--amend",
                    "--no-edit", "-a"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e.com", "add", ".devflow.yml"],
                   cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e.com", "commit", "-q", "--amend",
                    "--no-edit"], cwd=repo, check=True, capture_output=True)


def test_parse_valid_config():
    cfg = parse_config("fail_on: warnings\nignore_paths: ['docs/**']\nrules:\n  DEP-001: off\n  TST-001: info\n"
                       "critical_paths: ['app/payments/**']\n")
    assert cfg["fail_on"] == "warnings" and cfg["rules"] == {"DEP-001": "off", "TST-001": "info"}
    assert cfg["ignore_paths"] == ["docs/**"] and cfg["warnings"] == []


def test_bad_config_never_breaks_analysis():
    assert parse_config("rules: [oops")["warnings"][0].startswith(".devflow.yml is not valid YAML")
    cfg = parse_config("fail_on: sometimes\nrules:\n  NOT-A-RULE: off\n  MAN-001: urgent\ncolour: blue\n")
    assert cfg["fail_on"] is None and cfg["rules"] == {}
    assert len(cfg["warnings"]) == 4


def test_path_patterns():
    assert path_matches("docs/guide.md", ["docs/**"])
    assert path_matches("app/src/test-fixtures/a.kt", ["**/test-fixtures/**"])
    assert not path_matches("app/src/main/Login.kt", ["docs/**"])


def test_apply_config_off_severity_and_ignore():
    findings = [
        {"rule_id": "DEP-001", "severity": "info", "file_path": "app/build.gradle.kts", "limitations": "x"},
        {"rule_id": "MAN-007", "severity": "low", "file_path": "app/src/main/AndroidManifest.xml", "limitations": "x"},
        {"rule_id": "SEC-001", "severity": "critical", "file_path": "docs/example.kt", "limitations": "x"},
    ]
    cfg = parse_config("ignore_paths: ['docs/**']\nrules:\n  DEP-001: off\n  MAN-007: high\n")
    kept, stats = apply_config(findings, cfg)
    assert [f["rule_id"] for f in kept] == ["MAN-007"] and kept[0]["severity"] == "high"
    assert stats == {"ignored_by_path": 1, "disabled_by_rule": 1, "severity_changed": 1}


def test_config_is_read_from_the_analysed_commit(risky_android_repo):
    before = {f["rule_id"] for f in run_rules(risky_android_repo)["findings"]}
    assert "SEC-001" in before and "DEP-001" in before
    _commit_config(risky_android_repo, "rules:\n  DEP-001: off\n  SEC-001: off\n")
    result = run_rules(risky_android_repo)
    after = {f["rule_id"] for f in result["findings"]}
    assert "SEC-001" not in after and "DEP-001" not in after and "MAN-001" in after
    assert result["config"]["found"] and result["config"]["disabled_by_rule"] == 2


def test_critical_paths_raise_risk():
    cs = {"files": [{"path": "app/payments/Charge.kt", "category": "source", "binary": False}],
          "lines_added": 5, "lines_deleted": 0}
    plain = analyze_risk(cs, [], False)
    marked = analyze_risk(cs, [], False, critical_paths=["app/payments/**"])
    assert marked["score"] == plain["score"] + 3
    assert any(f["factor"] == "Touches team-critical code" for f in marked["factors"])


def test_cli_uses_fail_on_from_config(risky_android_repo, tmp_path):
    _commit_config(risky_android_repo, "fail_on: never\n")
    out = tmp_path / "r.json"
    code = cli.main(["check", "--repo", str(risky_android_repo), "--base", "HEAD~1", "--format", "json",
                     "--output", str(out)])
    report = json.loads(out.read_text())
    assert report["status"] == "blocked" and report["fail_on"] == "never" and code == 0
    assert cli.main(["check", "--repo", str(risky_android_repo), "--base", "HEAD~1",
                     "--fail-on", "blocked"]) == 1          # the command-line flag wins


def test_inline_devflow_ignore(risky_android_repo):
    api = risky_android_repo / "app/src/main/java/com/demo/Api.kt"
    text = api.read_text().replace('const val API_KEY', '// devflow-ignore: SEC-001 public demo key, restricted\n    const val API_KEY')
    api.write_text(text)
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e.com", "commit", "-q", "--amend", "--no-edit", "-a"],
                   cwd=risky_android_repo, check=True, capture_output=True)
    result = run_rules(risky_android_repo)
    assert "SEC-001" not in {f["rule_id"] for f in result["findings"]}
    s = result["config"]["inline_suppressions"][0]
    assert s["rule_id"] == "SEC-001" and "public demo key" in s["reason"]


def test_ignore_comment_for_another_rule_does_not_hide(risky_android_repo):
    api = risky_android_repo / "app/src/main/java/com/demo/Api.kt"
    api.write_text(api.read_text().replace('const val API_KEY', '// devflow-ignore: TST-001\n    const val API_KEY'))
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e.com", "commit", "-q", "--amend", "--no-edit", "-a"],
                   cwd=risky_android_repo, check=True, capture_output=True)
    assert "SEC-001" in {f["rule_id"] for f in run_rules(risky_android_repo)["findings"]}


def test_cli_lists_code_accepted_findings(risky_android_repo, capsys):
    from app.cli import main
    api = risky_android_repo / "app/src/main/java/com/demo/Api.kt"
    api.write_text(api.read_text().replace('const val API_KEY', '// devflow-ignore: SEC-001 demo key\n    const val API_KEY'))
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@e.com", "commit", "-q", "--amend", "--no-edit", "-a"],
                   cwd=risky_android_repo, check=True, capture_output=True)
    main(["check", "--repo", str(risky_android_repo), "--base", "HEAD~1"])
    out = capsys.readouterr()
    assert "accepted in code: SEC-001" in (out.out + getattr(out, "err", ""))
