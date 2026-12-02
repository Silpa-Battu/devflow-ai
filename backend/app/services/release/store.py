"""Saved release assessments and the human decision on each one (an audit trail).

A decision can be recorded once. To change it, create a new assessment, so the history
of what was recommended and who decided what is never rewritten.
"""
from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List

_ID = re.compile(r"^[a-f0-9]{12}$")
_lock = threading.Lock()


class AssessmentNotFound(Exception):
    pass


class DecisionError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _folder(data_dir: Path) -> Path:
    folder = Path(data_dir).resolve() / "assessments"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _write(data_dir: Path, item: dict) -> None:
    path = _folder(data_dir) / f"{item['id']}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(item, indent=2), encoding="utf-8")
    tmp.replace(path)


def save(data_dir: Path, assessment: dict) -> dict:
    item = {"id": uuid.uuid4().hex[:12], "created_at": _now(),
            "decision": {"required": True, "decision": None, "reviewer": None,
                         "note": None, "decided_at": None, "overrode_recommendation": False},
            **assessment}
    with _lock:
        _write(data_dir, item)
    return item


def get(data_dir: Path, assessment_id: str) -> dict:
    if not _ID.match(assessment_id):
        raise AssessmentNotFound(assessment_id)
    path = _folder(data_dir) / f"{assessment_id}.json"
    if not path.exists():
        raise AssessmentNotFound(assessment_id)
    return json.loads(path.read_text(encoding="utf-8"))


def record_decision(data_dir: Path, assessment_id: str, decision: str, reviewer: str, note: str) -> dict:
    if decision not in ("approve", "reject"):
        raise DecisionError("Decision must be 'approve' or 'reject'.")
    reviewer, note = reviewer.strip()[:100], note.strip()[:2000]
    if not reviewer:
        raise DecisionError("Reviewer name is required for the audit trail.")
    with _lock:
        item = get(data_dir, assessment_id)
        if item["decision"]["decision"] is not None:
            raise DecisionError("A decision was already recorded. Create a new assessment to decide again.")
        override = decision == "approve" and item["status"] in ("blocked", "insufficient_evidence")
        if override and len(note) < 10:
            raise DecisionError("Approving against DevFlow's recommendation needs a written justification "
                                "(at least 10 characters).")
        item["decision"] = {"required": True, "decision": decision, "reviewer": reviewer, "note": note or None,
                            "decided_at": _now(), "overrode_recommendation": override}
        _write(data_dir, item)
    return item


def list_all(data_dir: Path) -> List[dict]:
    items = []
    for path in _folder(data_dir).glob("*.json"):
        try:
            items.append(json.loads(path.read_text(encoding="utf-8")))
        except ValueError:
            continue
    return sorted(items, key=lambda i: i["created_at"], reverse=True)


def list_for_repo(data_dir: Path, repo_id: str) -> List[dict]:
    return [i for i in list_all(data_dir) if i.get("repo_id") == repo_id]
