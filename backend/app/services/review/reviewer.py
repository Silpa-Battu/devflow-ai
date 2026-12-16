"""Run an AI code review over the files changed between two commits."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from app.llm.base import LLMError, LLMProvider
from app.llm.prompts.code_review import OUTPUT_SCHEMA, SEVERITIES, SYSTEM_PROMPT, build_user_prompt
from app.services.repositories.changes import get_changes
from app.services.review.diff_context import build_file_context
from app.services.review.validator import validate_findings
from app.services.rules.mobile_rules import run_rules

# Review order: app code first, then the manifest, then build and CI files.
REVIEW_PRIORITY = {"source": 0, "manifest": 1, "build": 2, "ci": 3}
REVIEWABLE_CATEGORIES = set(REVIEW_PRIORITY)

LIMITATIONS = [
    "Only the changed lines (plus 3 lines of context) were reviewed; the rest of the code base was not.",
    "The code was not compiled, run or tested by DevFlow AI.",
    "Findings are AI-generated hypotheses; check each one against the evidence before acting.",
]

ProgressCallback = Callable[[int, int, Optional[str]], None]


def select_files(changeset: dict, max_files: int,
                 ignore_paths: Optional[List[str]] = None) -> Tuple[List[dict], List[dict]]:
    """Decide which changed files go to the model, and why the others don't."""
    reviewable: List[dict] = []
    skipped: List[dict] = []
    for f in changeset["files"]:
        reason = None
        if ignore_paths:
            from app.services.config import path_matches
            if path_matches(f["path"], ignore_paths):
                skipped.append({"path": f["path"], "reason": "ignored by .devflow.yml"})
                continue
        if f["sensitive"]:
            reason = "secret/sensitive file: never sent to the AI model"
        elif f["binary"]:
            reason = "binary file"
        elif f["status"] == "deleted":
            reason = "file was deleted"
        elif "/dependencies/" in f"/{f['path']}" and f["path"].endswith(".txt"):
            reason = "generated dependency list: used by risk analysis, not sent to the AI model"
        elif f["category"] not in REVIEWABLE_CATEGORIES:
            reason = f"{f['category']} file: not reviewed in this version"
        if reason:
            skipped.append({"path": f["path"], "reason": reason})
        else:
            reviewable.append(f)

    reviewable.sort(key=lambda f: (REVIEW_PRIORITY[f["category"]],
                                   -(f["lines_added"] + f["lines_deleted"])))
    for f in reviewable[max_files:]:
        skipped.append({"path": f["path"], "reason": f"over the limit of {max_files} files per review"})
    return reviewable[:max_files], skipped


def overall_risk(severity_counts: Dict[str, int]) -> str:
    """Decided by DevFlow from the validated findings, not by the model."""
    for level in ("critical", "high", "medium"):
        if severity_counts.get(level):
            return level
    if severity_counts.get("low") or severity_counts.get("info"):
        return "low"
    return "none"


def run_review(
    repo: Path,
    base: str,
    head: str,
    provider: LLMProvider,
    *,
    max_files: int,
    max_chars: int,
    progress: Optional[ProgressCallback] = None,
) -> dict:
    changeset = get_changes(repo, base, head)
    from app.services.config import load_config
    ignore_paths = load_config(repo, changeset["head_commit"])["ignore_paths"]
    to_review, skipped = select_files(changeset, max_files, ignore_paths)
    total = len(to_review)

    findings: List[dict] = []
    files_reviewed: List[dict] = []
    missing_context: List[str] = []

    # 1) Instant, confirmed mobile rule checks (no AI).
    try:
        findings.extend(run_rules(repo, base, head)["findings"])
    except Exception as exc:  # a rule bug must not block the AI review
        missing_context.append(f"Mobile rule checks failed: {exc}")
    rule_count = len(findings)

    # 2) AI review of the most important changed files.

    for index, f in enumerate(to_review):
        if progress:
            progress(index, total, f["path"])
        started = time.monotonic()
        entry = {"path": f["path"], "status": f["status"], "findings": 0, "rejected": [],
                 "truncated": False, "summary": "", "error": None, "seconds": 0.0}
        try:
            context = build_file_context(repo, changeset["base_commit"], changeset["head_commit"],
                                         f["path"], max_chars)
            entry["truncated"] = context.truncated
            if context.truncated:
                missing_context.append(f"{f['path']}: diff was too long and was cut short.")
            raw = provider.generate_json(
                SYSTEM_PROMPT,
                build_user_prompt(f["path"], f["status"], context.rendered, context.truncated),
                OUTPUT_SCHEMA,
            )
            accepted, rejected = validate_findings(raw, context)
            findings.extend(accepted)
            entry.update(findings=len(accepted), rejected=rejected,
                         summary=str(raw.get("summary", ""))[:400])
        except LLMError as exc:
            entry["error"] = str(exc)
            missing_context.append(f"{f['path']}: not reviewed ({exc})")
        entry["seconds"] = round(time.monotonic() - started, 1)
        files_reviewed.append(entry)

    if progress:
        progress(total, total, None)

    severity_rank = {s: i for i, s in enumerate(SEVERITIES)}
    findings.sort(key=lambda x: (severity_rank[x["severity"]], x["file_path"], x["line_start"]))
    for number, finding in enumerate(findings, start=1):
        finding["id"] = f"F{number:03d}"

    counts = {s: 0 for s in SEVERITIES}
    for finding in findings:
        counts[finding["severity"]] += 1

    if total == 0:
        missing_context.append("No reviewable source, build, manifest or CI files changed in this range.")

    return {
        "model": provider.name,
        "base": base,
        "head": head,
        "base_commit": changeset["base_commit"],
        "head_commit": changeset["head_commit"],
        "files_changed": changeset["files_changed"],
        "files_reviewed": files_reviewed,
        "skipped_files": skipped,
        "findings": findings,
        "rule_findings": rule_count,
        "ai_findings": len(findings) - rule_count,
        "severity_counts": counts,
        "overall_risk": overall_risk(counts),
        "missing_context": missing_context,
        "limitations": LIMITATIONS,
    }
