"""The devflow command line and the GitHub PR comment step."""
import json

from app import cli, github_comment
from app.services.release.report import COMMENT_MARKER


def test_blocked_change_fails_the_check(risky_android_repo, capsys):
    code = cli.main(["check", "--repo", str(risky_android_repo), "--base", "HEAD~1"])
    assert code == 1                                           # hardcoded API key -> blocked
    out = capsys.readouterr().out
    assert "Possible hardcoded secret" in out and "AIzaSy" not in out


def test_fail_on_never_and_json_output(risky_android_repo, tmp_path):
    report_file = tmp_path / "r.json"
    code = cli.main(["check", "--repo", str(risky_android_repo), "--base", "HEAD~1",
                     "--fail-on", "never", "--format", "json", "--output", str(report_file)])
    assert code == 0
    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["status"] == "blocked"
    assert report["findings"][0]["id"] == "D001" and report["findings"][0]["severity"] == "critical"
    ci = next(c for c in report["checks"] if c["check"] == "CI/CD pipeline")
    assert ci["result"] == "skipped"


def test_markdown_report_for_pull_requests(risky_android_repo, tmp_path):
    md = tmp_path / "r.md"
    cli.main(["check", "--repo", str(risky_android_repo), "--base", "HEAD~1",
              "--format", "markdown", "--output", str(md), "--fail-on", "never"])
    text = md.read_text(encoding="utf-8")
    assert text.startswith(COMMENT_MARKER)
    assert "BLOCKED" in text and "<details>" in text and "Sensitive permission added" in text


def test_ci_log_is_analysed(risky_android_repo, tmp_path):
    log = tmp_path / "build.log"
    log.write_text("> Task :app:compileDebugKotlin FAILED\ne: file:///a/Login.kt:3:1 Unresolved reference: x\n")
    out = tmp_path / "r.json"
    cli.main(["check", "--repo", str(risky_android_repo), "--base", "HEAD~1", "--ci-log", str(log),
              "--format", "json", "--output", str(out), "--fail-on", "never"])
    assert json.loads(out.read_text())["ci_logs"][0]["primary_category"] == "compilation"


def test_base_defaults_to_latest_commit_without_remote(risky_android_repo):
    assert cli.resolve_base(risky_android_repo, None, "HEAD") == "HEAD~1"


def test_not_a_repository_is_a_usage_error(tmp_path):
    assert cli.main(["check", "--repo", str(tmp_path)]) == 2


def test_relative_paths_follow_devflow_cwd(monkeypatch, risky_android_repo):
    monkeypatch.setenv("DEVFLOW_CWD", str(risky_android_repo.parent))
    assert cli.main(["check", "--repo", risky_android_repo.name, "--base", "HEAD~1", "--fail-on", "never"]) == 0


def test_should_fail_policy():
    assert cli.should_fail("blocked", "blocked") and not cli.should_fail("ready_with_warnings", "blocked")
    assert cli.should_fail("ready_with_warnings", "warnings") and not cli.should_fail("ready", "warnings")
    assert not cli.should_fail("blocked", "never")


def test_comment_is_updated_not_duplicated(monkeypatch, tmp_path):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"number": 7}}))
    report = tmp_path / "r.md"
    report.write_text(COMMENT_MARKER + "\nreport")
    for k, v in {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r", "GITHUB_EVENT_PATH": str(event)}.items():
        monkeypatch.setenv(k, v)

    calls = []
    existing = [{"id": 1, "body": "nice PR"}, {"id": 2, "body": COMMENT_MARKER + "\nold report"}]

    def fake_request(method, url, token, body=None):
        calls.append((method, url))
        return existing if method == "GET" else {}
    monkeypatch.setattr(github_comment, "_request", fake_request)

    assert github_comment.upsert_comment(report) == "updated comment on PR #7"
    assert calls[-1] == ("PATCH", "https://api.github.com/repos/o/r/issues/comments/2")

    existing.pop()                                   # no DevFlow comment yet -> create one
    assert github_comment.upsert_comment(report) == "posted comment on PR #7"
    assert calls[-1][0] == "POST"


def test_github_annotations_point_at_lines():
    from app.github_annotations import annotations
    lines = annotations({"findings": [
        {"rule_id": "SEC-001", "severity": "critical", "title": "Possible hardcoded secret", "file_path": "app/A.kt",
         "line_start": 3, "line_end": 3, "description": "Key: in code, 100%", "recommendation": "Rotate it.", "source": "rule"},
        {"rule_id": None, "severity": "medium", "title": "Maybe a bug", "file_path": "b.kt",
         "line_start": 9, "line_end": 10, "description": "x", "recommendation": "y", "source": "llm"}]})
    assert lines[0].startswith("::error file=app/A.kt,line=3,endLine=3,title=DevFlow SEC-001 (critical)%3A")
    assert "100%25" in lines[0]                                  # escaped for GitHub
    assert lines[1].startswith("::warning file=b.kt,line=9,endLine=10") and "[AI hypothesis]" in lines[1]


def test_comment_mode_findings_stays_quiet_or_clears(monkeypatch, tmp_path):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"number": 3}}))
    md, js = tmp_path / "r.md", tmp_path / "r.json"
    md.write_text(COMMENT_MARKER + "\nreport")
    js.write_text(json.dumps({"status": "ready", "findings": []}))
    for k, v in {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r", "GITHUB_EVENT_PATH": str(event)}.items():
        monkeypatch.setenv(k, v)
    calls, existing = [], []
    monkeypatch.setattr(github_comment, "_request",
                        lambda m, u, t, b=None: (calls.append((m, b)), existing if m == "GET" else {})[1])
    assert "no comment posted" in github_comment.upsert_comment(md, js, "findings")
    existing.append({"id": 5, "body": COMMENT_MARKER + "\nold warning"})
    assert "all-clear" in github_comment.upsert_comment(md, js, "findings")
    assert "no findings" in calls[-1][1]["body"]
