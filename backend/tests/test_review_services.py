"""Code review logic, tested with a fake AI model so no Ollama is needed."""
from app.llm.base import LLMError, LLMProvider
from app.services.repositories.changes import get_changes
from app.services.review.diff_context import build_file_context, parse_diff
from app.services.review.redact import redact
from app.services.review.reviewer import overall_risk, run_review, select_files
from app.services.review.validator import validate_findings

LOGIN = "app/src/main/java/com/demo/Login.kt"


class FakeModel(LLMProvider):
    """Pretends to be the AI. Returns one good finding and three bad ones."""
    def __init__(self, fail=False):
        self.fail = fail
        self.prompts = []

    @property
    def name(self):
        return "fake/model"

    def generate_json(self, system, prompt, schema):
        self.prompts.append(prompt)
        if self.fail:
            raise LLMError("model timed out")
        return {
            "summary": "Input validation was removed.",
            "findings": [
                {"category": "validation", "severity": "high", "title": "Email validation removed",
                 "description": "Blank emails are no longer rejected.", "line_start": 2, "line_end": 2,
                 "recommendation": "Restore require(email.isNotBlank()).", "confidence": "high",
                 "limitations": "Callers not checked.", "evidence": "MADE UP CODE",
                 "file_path": "some/other/file.kt"},
                {"category": "bug", "severity": "low", "title": "Invented line", "description": "x",
                 "line_start": 999, "line_end": 999, "recommendation": "x", "confidence": "low",
                 "limitations": "x"},
                {"category": "vibes", "severity": "low", "title": "Bad category", "description": "x",
                 "line_start": 1, "line_end": 1, "recommendation": "x", "confidence": "low",
                 "limitations": "x"},
                {"category": "bug", "severity": "urgent", "title": "Bad severity", "description": "x",
                 "line_start": 1, "line_end": 1, "recommendation": "x", "confidence": "low",
                 "limitations": "x"},
            ],
        }


def test_parse_diff_numbers_lines():
    diff = "@@ -1,4 +1,3 @@\n fun a() {\n-    check()\n+    run()\n }\n"
    lines = parse_diff(diff)
    assert [(l.number, l.kind) for l in lines] == [(None, "@@"), (1, " "), (None, "-"), (2, "+"), (3, " ")]


def test_redacts_secrets():
    text = 'val apiKey = "sk_live_abcdef123456"\nval key = "AIzaSyA1234567890abcdefghijklmnopqrstuv"\npassword=hunter2222'
    out = redact(text)
    assert "sk_live_abcdef123456" not in out
    assert "AIzaSy" not in out
    assert "hunter2222" not in out
    assert "apiKey" in out          # the name stays so the model still understands the code


def test_validator_trusts_only_real_facts(fake_android_repo):
    ch = get_changes(fake_android_repo)
    ctx = build_file_context(fake_android_repo, ch["base_commit"], ch["head_commit"], LOGIN, 12000)
    accepted, rejected = validate_findings(FakeModel().generate_json("", "", {}), ctx)

    assert len(accepted) == 1 and len(rejected) == 3
    finding = accepted[0]
    assert finding["file_path"] == LOGIN                       # not the model's invented path
    assert "MADE UP CODE" not in finding["evidence"]           # evidence comes from the real diff
    assert "require(email.isNotBlank())" in finding["evidence"]  # shows the removed line
    assert any("999" in r for r in rejected)


def test_select_files_skips_secrets_and_tests(fake_android_repo):
    to_review, skipped = select_files(get_changes(fake_android_repo), max_files=5)
    assert [f["path"] for f in to_review] == [LOGIN]
    reasons = {s["path"]: s["reason"] for s in skipped}
    assert "never sent" in reasons[".env"]
    assert "test" in reasons["app/src/test/java/com/demo/LoginTest.kt"]


def test_run_review_end_to_end(fake_android_repo):
    model = FakeModel()
    updates = []
    result = run_review(fake_android_repo, "HEAD~1", "HEAD", model, max_files=5, max_chars=12000,
                        progress=lambda d, t, f: updates.append((d, t, f)))
    assert result["overall_risk"] == "critical"                 # committed .env (rule SEC-002)
    assert result["severity_counts"]["high"] == 1               # the one valid AI finding
    assert result["findings"][0]["id"] == "F001"
    assert result["findings"][0]["rule_id"] == "SEC-002"        # critical rule finding sorts first
    assert result["rule_findings"] >= 1 and result["ai_findings"] == 1
    assert len(model.prompts) == 1
    assert "API_KEY" not in model.prompts[0]                   # .env never reached the model
    assert updates[0] == (0, 1, LOGIN) and updates[-1] == (1, 1, None)


def test_model_failure_is_reported_not_hidden(fake_android_repo):
    result = run_review(fake_android_repo, "HEAD~1", "HEAD", FakeModel(fail=True),
                        max_files=5, max_chars=12000)
    assert all(f["source"] == "rule" for f in result["findings"])   # rules still run
    assert result["ai_findings"] == 0
    assert result["files_reviewed"][0]["error"] == "model timed out"
    assert any("not reviewed" in m for m in result["missing_context"])


def test_overall_risk():
    assert overall_risk({"critical": 0, "high": 0, "medium": 2}) == "medium"
    assert overall_risk({"info": 1}) == "low"
    assert overall_risk({}) == "none"


def test_split_diff_by_file():
    from app.services.review.diff_context import split_diff_by_file
    diff = ("diff --git a/a.kt b/a.kt\n--- a/a.kt\n+++ b/a.kt\n@@ -1 +1 @@\n-x\n+y\n"
            "diff --git a/old.kt b/old.kt\ndeleted file mode 100644\n--- a/old.kt\n+++ /dev/null\n@@ -1 +0,0 @@\n-z\n")
    parts = split_diff_by_file(diff)
    assert set(parts) == {"a.kt", "old.kt"} and "+y" in parts["a.kt"]
