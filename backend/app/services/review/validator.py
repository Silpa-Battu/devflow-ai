"""Check the AI model's answer before anyone sees it.

The model is never trusted with facts DevFlow can check itself:
- file_path is set by DevFlow, not the model
- line numbers must point at lines that are actually in the diff
- evidence is copied from the real diff, never from the model's text
"""
from __future__ import annotations

from typing import List, Tuple

from app.llm.prompts.code_review import CATEGORIES, CONFIDENCES, SEVERITIES
from app.services.review.diff_context import FileContext

MAX_FINDINGS_PER_FILE = 5


def _text(value, limit: int = 600) -> str:
    return str(value).strip()[:limit] if value is not None else ""


def validate_findings(raw: dict, context: FileContext) -> Tuple[List[dict], List[str]]:
    """Returns (accepted findings, reasons for each rejected finding)."""
    accepted: List[dict] = []
    rejected: List[str] = []
    items = raw.get("findings") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return [], ["model answer had no findings list"]

    for item in items:
        if len(accepted) >= MAX_FINDINGS_PER_FILE:
            rejected.append("over the per-file limit")
            continue
        if not isinstance(item, dict):
            rejected.append("finding was not an object")
            continue

        category = _text(item.get("category")).lower()
        severity = _text(item.get("severity")).lower()
        confidence = _text(item.get("confidence")).lower() or "low"
        title = _text(item.get("title"), 160)
        if category not in CATEGORIES:
            rejected.append(f"unknown category {category!r}")
            continue
        if severity not in SEVERITIES:
            rejected.append(f"unknown severity {severity!r}")
            continue
        if confidence not in CONFIDENCES:
            confidence = "low"
        if not title:
            rejected.append("finding had no title")
            continue

        try:
            start = int(item.get("line_start"))
            end = int(item.get("line_end", start))
        except (TypeError, ValueError):
            rejected.append(f"{title!r}: line number is not a number")
            continue
        if end < start:
            start, end = end, start
        if start not in context.valid_lines:
            rejected.append(f"{title!r}: line {start} is not part of the changed code")
            continue
        end = max(n for n in context.valid_lines if start <= n <= max(end, start))

        accepted.append({
            "category": category,
            "severity": severity,
            "title": title,
            "description": _text(item.get("description")),
            "file_path": context.path,
            "line_start": start,
            "line_end": end,
            "evidence": context.evidence(start, end),
            "recommendation": _text(item.get("recommendation")),
            "confidence": confidence,
            "limitations": _text(item.get("limitations")) or "Static review of the diff only.",
            "source": "llm",
        })
    return accepted, rejected
