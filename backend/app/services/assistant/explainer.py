"""Explainable AI assistant: verified facts first, then an AI explanation grounded in those facts."""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from app.llm.base import LLMError, LLMProvider
from app.llm.prompts.explain import OUTPUT_SCHEMA, SYSTEM_PROMPT, build_user_prompt
from app.services.assistant.context import find_code_context
from app.services.cicd.log_analyzer import analyze_log
from app.services.review.redact import redact

MAX_INPUT_CHARS = 200_000
_LOG_LINE = re.compile(r"\blog line (\d+)", re.IGNORECASE)
_FILE_NAME = re.compile(r"[\w./-]+\.(?:kt|kts|java|swift|m|mm|dart|xml|gradle|ts|tsx|js|jsx|py|toml|ya?ml|json|properties)\b")


def _is_grounded(based_on: str, facts: dict, facts_text: str) -> bool:
    """A cause is grounded if it cites a log line DevFlow found, or a file DevFlow showed."""
    log_lines = {str(e["line_number"]) for e in ((facts.get("log") or {}).get("errors") or [])}
    cited_lines = _LOG_LINE.findall(based_on)
    if cited_lines and all(n in log_lines for n in cited_lines):
        return True
    shown_files = [c["path"] for c in facts.get("code", [])]
    if facts.get("finding"):
        shown_files.append(str(facts["finding"].get("file_path", "")))
    for name in _FILE_NAME.findall(based_on):
        base = name.split("/")[-1]
        if any(f == name or f.endswith("/" + name) or f.split("/")[-1] == base for f in shown_files if f):
            return True
    return False


def gather_facts(error_text: str = "", question: str = "", repo: Optional[Path] = None,
                 finding: Optional[dict] = None) -> dict:
    """Everything DevFlow can verify without AI."""
    error_text = error_text[-MAX_INPUT_CHARS:]
    log = analyze_log(error_text) if error_text.strip() else None
    search_text = error_text + "\n" + question
    if finding:
        search_text += f"\n{finding.get('file_path', '')}:{finding.get('line_start', '')}"
    code = find_code_context(repo, search_text) if repo else []
    return {
        "question": question.strip()[:2000],
        "log": log,
        "code": code,
        "finding": finding,
        "has_facts": bool((log and log["errors"]) or code or finding),
    }


def facts_as_text(facts: dict, max_chars: int = 9000) -> str:
    parts: List[str] = []
    f = facts.get("finding")
    if f:
        parts.append(f"Finding ({f.get('source', '')}): {f.get('severity', '')} {f.get('title', '')} at "
                     f"{f.get('file_path', '')}:{f.get('line_start', '')}\n{f.get('description', '')}\n"
                     f"Evidence:\n{f.get('evidence', '')}")
    log = facts.get("log")
    if log:
        if log["failed_tasks"]:
            parts.append("Failed tasks: " + ", ".join(log["failed_tasks"]))
        if log["failed_tests"]:
            parts.append("Failed tests: " + ", ".join(log["failed_tests"][:5]))
        for e in log["errors"][:8]:
            parts.append(f"log line {e['line_number']} [{e['category']}]: {e['line']}")
    for c in facts.get("code", []):
        parts.append(f"Code {c['path']} lines {c['start']}-{c['end']} ('>' marks line {c['line']}):\n{c['code']}")
    text = "\n\n".join(parts) or "No verified facts: only the developer's question is available."
    return text[:max_chars]


def quick_explanation(facts: dict) -> dict:
    """Instant explanation from DevFlow's own knowledge base (no AI), always available."""
    log, finding = facts.get("log"), facts.get("finding")
    if finding:
        return {
            "summary": finding.get("title", ""),
            "what_happened": finding.get("description", ""),
            "root_causes": [{"cause": finding.get("description", ""),
                             "based_on": f"{finding.get('file_path')}:{finding.get('line_start')}",
                             "confidence": finding.get("confidence", "medium"), "grounded": True}],
            "fix_steps": [{"step": "Apply the recommendation", "detail": finding.get("recommendation", ""), "code": ""}],
            "verify": "Re-run DevFlow on the change; the finding should disappear.",
            "prevent": "",
            "missing_information": finding.get("limitations", ""),
            "source": "devflow-rules",
        }
    if log and log["hypotheses"]:
        h = log["hypotheses"][0]
        return {
            "summary": log["summary"],
            "what_happened": h["likely_cause"],
            "root_causes": [{"cause": x["likely_cause"], "based_on": x["based_on"], "confidence": "medium",
                             "grounded": True} for x in log["hypotheses"]],
            "fix_steps": [{"step": s, "detail": "", "code": ""} for s in h["next_steps"]],
            "verify": "Re-run the failed job or command and confirm the error line no longer appears.",
            "prevent": "",
            "missing_information": "",
            "source": "devflow-rules",
        }
    return {
        "summary": "No known error pattern found.",
        "what_happened": "DevFlow could not match this text to a known failure type.",
        "root_causes": [], "fix_steps": [],
        "verify": "", "prevent": "",
        "missing_information": "Paste the full error output or log, including the lines before the failure.",
        "source": "devflow-rules",
    }


def _text(v, limit=800) -> str:
    return redact(str(v).strip())[:limit] if v is not None else ""


def validate_explanation(raw: dict, facts: dict) -> dict:
    """Keep the AI honest: a root cause counts as grounded only if it cites a fact DevFlow provided."""
    facts_text = facts_as_text(facts, max_chars=50_000)
    causes = []
    for c in (raw.get("root_causes") or [])[:5]:
        if not isinstance(c, dict):
            continue
        based_on = _text(c.get("based_on"), 300)
        grounded = _is_grounded(based_on, facts, facts_text)
        confidence = _text(c.get("confidence")).lower()
        if confidence not in ("low", "medium", "high"):
            confidence = "low"
        causes.append({"cause": _text(c.get("cause"), 500), "based_on": based_on,
                       "confidence": confidence if grounded else "low", "grounded": grounded})
    steps = []
    for s in (raw.get("fix_steps") or [])[:8]:
        if isinstance(s, dict) and _text(s.get("step")):
            steps.append({"step": _text(s.get("step"), 200), "detail": _text(s.get("detail"), 800),
                          "code": _text(s.get("code"), 1500)})
    return {
        "summary": _text(raw.get("summary"), 300),
        "what_happened": _text(raw.get("what_happened"), 1200),
        "root_causes": causes,
        "fix_steps": steps,
        "verify": _text(raw.get("verify"), 600),
        "prevent": _text(raw.get("prevent"), 600),
        "missing_information": _text(raw.get("missing_information"), 600),
        "source": "ai",
    }


def explain_with_ai(facts: dict, provider: LLMProvider) -> dict:
    raw = provider.generate_json(SYSTEM_PROMPT, build_user_prompt(facts_as_text(facts), facts.get("question", "")),
                                 OUTPUT_SCHEMA)
    result = validate_explanation(raw, facts)
    result["model"] = provider.name
    return result


def explain(facts: dict, provider: Optional[LLMProvider]) -> dict:
    """AI explanation if possible; otherwise the instant one, with the reason."""
    if provider is None:
        return quick_explanation(facts)
    try:
        return explain_with_ai(facts, provider)
    except LLMError as exc:
        fallback = quick_explanation(facts)
        fallback["ai_error"] = str(exc)
        return fallback
