"""Release recommendation and human approval, with an audit trail and a Markdown report."""
from typing import List

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from app.api import cicd, risk
from app.api.pulls import _pull
from app.api.repositories import _data_dir, _repo_folder
from app.api.reviews import jobs
from app.llm.prompts.code_review import SEVERITIES
from app.schemas.release import AssessmentRequest, DecisionRequest, ReleaseAssessment
from app.services.release import store
from app.services.release.policy import decide
from app.services.release.report import to_markdown
from app.services.rules.mobile_rules import run_rules

router = APIRouter(tags=["release"])


def _ci_summary(ci: dict) -> List[str]:
    out = []
    for run in ci.get("runs", []):
        out.append(f"{run['name']}: {run['conclusion'] or run['status']}")
        for job in run["failed_jobs"]:
            why = job["analysis"]["summary"] if job.get("analysis") else (job.get("log_error") or "")
            out.append(f"  failed job {job['name']} (step: {job['failed_step']}): {why}")
    return out


@router.post("/repositories/{repo_id}/assessments", response_model=ReleaseAssessment, status_code=201)
def create_assessment(repo_id: str, request: AssessmentRequest) -> dict:
    """Combine rule checks, the AI review (optional), risk and CI into a release recommendation.
    The result is saved and waits for a human decision."""
    _repo_folder(repo_id)
    base, head = request.base, request.head
    if request.pr_number is not None:
        pr = _pull(repo_id, request.pr_number)
        base, head = pr["merge_base_sha"], pr["head_sha"]

    # Risk also runs the rule checks and validates the review (same commits, completed).
    risk_result = risk.assess(repo_id, base, head, request.review_id)
    findings = run_rules(_repo_folder(repo_id), base, head)["findings"]
    if request.review_id:
        job = jobs.get(_data_dir(), request.review_id)
        findings += [f for f in job["result"]["findings"] if f["source"] == "llm"]
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    findings.sort(key=lambda f: (rank[f["severity"]], f["file_path"], f["line_start"]))
    for n, f in enumerate(findings, start=1):
        f["id"] = f"A{n:03d}"

    ci = cicd.build_report(repo_id, risk_result["head_commit"]) if request.include_ci else None
    if ci:
        risk_result["missing_information"] = [m for m in risk_result["missing_information"]
                                              if not m.startswith("CI/CD results")]

    decision = decide(findings, risk_result, ci, review_included=bool(request.review_id))
    assessment = {
        "repo_id": repo_id,
        "pr_number": request.pr_number,
        "base_commit": risk_result["base_commit"],
        "head_commit": risk_result["head_commit"],
        "review_id": request.review_id,
        **decision,
        "findings": findings,
        "risk": risk_result,
        "ci_status": ci["status"] if ci else "not_requested",
        "ci_summary": _ci_summary(ci) if ci else [],
    }
    return store.save(_data_dir(), assessment)


@router.get("/assessments/{assessment_id}", response_model=ReleaseAssessment)
def get_assessment(assessment_id: str) -> dict:
    try:
        return store.get(_data_dir(), assessment_id)
    except store.AssessmentNotFound:
        raise HTTPException(status_code=404, detail="Assessment not found.")


@router.post("/assessments/{assessment_id}/decision", response_model=ReleaseAssessment)
def record_decision(assessment_id: str, request: DecisionRequest) -> dict:
    """The human decision. Approving a blocked / insufficient-evidence assessment needs a written reason."""
    try:
        return store.record_decision(_data_dir(), assessment_id, request.decision, request.reviewer, request.note)
    except store.AssessmentNotFound:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    except store.DecisionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/assessments/{assessment_id}/report.md", response_class=PlainTextResponse)
def assessment_report(assessment_id: str) -> str:
    """Markdown report to paste into a PR, ticket or release notes."""
    return to_markdown(get_assessment(assessment_id))


@router.get("/repositories/{repo_id}/assessments", response_model=List[ReleaseAssessment])
def list_assessments(repo_id: str) -> List[dict]:
    _repo_folder(repo_id)
    return store.list_for_repo(_data_dir(), repo_id)
