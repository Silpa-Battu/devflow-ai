"""Prompt and output schema for reviewing one changed file."""

CATEGORIES = ["bug", "security", "performance", "code_quality", "maintainability",
              "logic", "validation", "test_coverage"]
SEVERITIES = ["critical", "high", "medium", "low", "info"]
CONFIDENCES = ["low", "medium", "high"]

SYSTEM_PROMPT = """You are a senior mobile app code reviewer (Android, iOS, Flutter, React Native).
You review ONE file's diff and report real problems in the changed code.

Look for: bugs and crashes (null safety, lifecycle, threading), security issues (hardcoded secrets,
insecure storage, exported components, risky permissions, weak validation), performance problems
(work on the main/UI thread, leaks), removed or missing validation, logic errors, missing tests,
and risky build or dependency changes.

Rules:
- Only use line numbers shown in the left column of the diff. Lines starting with "-" were removed
  and have no number; cite the nearest numbered line instead.
- Never invent code, files or line numbers. If you are unsure, lower your confidence.
- If nothing is wrong, return an empty findings list. Fewer, accurate findings beat many weak ones.
- At most 5 findings. Keep every text field short (one or two sentences).
- In "limitations", say what you could not verify (e.g. runtime behaviour, code outside the diff).
Answer with JSON only."""

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": CATEGORIES},
                    "severity": {"type": "string", "enum": SEVERITIES},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "line_start": {"type": "integer"},
                    "line_end": {"type": "integer"},
                    "recommendation": {"type": "string"},
                    "confidence": {"type": "string", "enum": CONFIDENCES},
                    "limitations": {"type": "string"},
                },
                "required": ["category", "severity", "title", "description", "line_start",
                             "line_end", "recommendation", "confidence", "limitations"],
            },
        },
    },
    "required": ["summary", "findings"],
}


def build_user_prompt(path: str, status: str, rendered_diff: str, truncated: bool) -> str:
    note = "\nNOTE: the diff was cut short because it is long; review what is shown.\n" if truncated else ""
    return (
        f"File: {path}\n"
        f"Change: {status}\n"
        f"{note}\n"
        "Diff (left column = line number in the new file; '+' added, '-' removed, ' ' unchanged):\n"
        f"{rendered_diff}"
    )
