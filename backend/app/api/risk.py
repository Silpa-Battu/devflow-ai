"""Release risk + user-impact estimate for a commit range or a PR."""
from typing import Optional

from fastapi import APIRouter, HTTPException

from app.api import reviews
from app.api.pulls import _pull
from app.api.repositories import _data_dir, _repo_folder
from app.schemas.risk import RiskAssessment
from app.services.repositories import changes
from app.services.review.jobs import JobNotFound
from app.services.risk.analyzer import analyze_risk
from app.services.rules.mobile_rules import run_rules

router = APIRouter(tags=["risk"])


def assess(repo_id: str, base: str, head: str, review_id: Optional[str]) -> dict:
    folder = _repo_folder(repo_id)
    try:
        changeset = changes.get_changes(folder, base, head)
        rules_result = run_rules(folder, base, head)
        findings = rules_result["findings"]
    except changes.InvalidReference as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if review_id:
        try:
            job = reviews.jobs.get(_data_dir(), review_id)
        except JobNotFound:
            raise HTTPException(status_code=404, detail=f"Review {review_id!r} not found.")
        if job["repo_id"] != repo_id or job["status"] != "completed":
            raise HTTPException(status_code=400, detail="That review is not a completed review of this repository.")
        result = job["result"]
        if (result["base_commit"], result["head_commit"]) != (changeset["base_commit"], changeset["head_commit"]):
            raise HTTPException(status_code=400, detail="That review was for a different set of commits.")
        from app.services.config import path_matches
        findings += [f for f in result["findings"] if f["source"] == "llm"      # rules already counted
                     and not path_matches(f["file_path"], rules_result["config"]["ignore_paths"])]

    risk = analyze_risk(changeset, findings, ai_review_included=bool(review_id),
                        critical_paths=rules_result["critical_paths"])
    return {"repo_id": repo_id, "base_commit": changeset["base_commit"],
            "head_commit": changeset["head_commit"], "review_id": review_id or "", **risk}


@router.get("/repositories/{repo_id}/risk", response_model=RiskAssessment)
def risk_for_range(repo_id: str, base: str = "HEAD~1", head: str = "HEAD",
                   review_id: Optional[str] = None) -> dict:
    """Explained risk level, affected users and rollout advice. Add review_id to include AI findings."""
    return assess(repo_id, base, head, review_id)


@router.get("/repositories/{repo_id}/pulls/{number}/risk", response_model=RiskAssessment)
def risk_for_pull(repo_id: str, number: int, review_id: Optional[str] = None) -> dict:
    pr = _pull(repo_id, number)
    return assess(repo_id, pr["merge_base_sha"], pr["head_sha"], review_id)
