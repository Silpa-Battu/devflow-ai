"""Release recommendation and human approval, with an audit trail and a Markdown report."""
import time
from typing import List

import hmac

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse

from app.api import cicd, risk
from app.api.pulls import _pull
from app.api.repositories import _data_dir, _repo_folder
from app.api.reviews import jobs
from app.core.config import get_settings
from app.core.rate_limit import rate_limited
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
            step = f" (step: {job['failed_step']})" if job.get("failed_step") else ""
            link = f" {job['url']}" if run.get("event") == "external" and job.get("url") else ""
            out.append(f"  failed job {job['name']}{step}: {why}{link}")
    return out


@router.post("/repositories/{repo_id}/assessments", response_model=ReleaseAssessment, status_code=201,
             dependencies=[Depends(rate_limited)])
def create_assessment(repo_id: str, request: AssessmentRequest) -> dict:
    """Combine rule checks, the AI review (optional), risk and CI into a release recommendation.
    The result is saved and waits for a human decision."""
    started = time.monotonic()
    _repo_folder(repo_id)
    base, head = request.base, request.head
    if request.pr_number is not None:
        pr = _pull(repo_id, request.pr_number)
        base, head = pr["merge_base_sha"], pr["head_sha"]

    # Risk also runs the rule checks and validates the review (same commits, completed).
    risk_result = risk.assess(repo_id, base, head, request.review_id)
    rules_result = run_rules(_repo_folder(repo_id), base, head)
    findings = rules_result["findings"]
    if request.review_id:
        job = jobs.get(_data_dir(), request.review_id)
        from app.services.config import path_matches
        findings += [f for f in job["result"]["findings"] if f["source"] == "llm"
                     and not path_matches(f["file_path"], rules_result["config"]["ignore_paths"])]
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
        "ci": ci,
        "duration_seconds": round(time.monotonic() - started, 1),
        "config": rules_result["config"],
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
    expected = get_settings().decision_token
    if expected and not hmac.compare_digest(request.token.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="Decisions on this server need the owner's decision token.")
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


@router.get("/dashboard/summary")
def dashboard_summary() -> dict:
    """Real numbers for the dashboard, computed from saved repositories and assessments."""
    from app.services.repositories import importer

    items = store.list_all(_data_dir())
    by_status = {s: 0 for s in ("ready", "ready_with_warnings", "blocked", "insufficient_evidence")}
    by_risk = {r: 0 for r in ("low", "medium", "high", "critical")}
    findings = {s: 0 for s in SEVERITIES}
    ci = {"passed": 0, "failed": 0, "other": 0}
    durations = []
    for a in items:
        by_status[a["status"]] = by_status.get(a["status"], 0) + 1
        by_risk[a["risk"]["level"]] = by_risk.get(a["risk"]["level"], 0) + 1
        for f in a["findings"]:
            findings[f["severity"]] = findings.get(f["severity"], 0) + 1
        key = a.get("ci_status") if a.get("ci_status") in ("passed", "failed") else "other"
        ci[key] += 1
        if a.get("duration_seconds") is not None:
            durations.append(a["duration_seconds"])
    decided = [a for a in items if a["decision"]["decision"]]
    return {
        "repositories": len(importer.list_repositories(_data_dir())),
        "assessments": len(items),
        "decisions": len(decided),
        "by_status": by_status,
        "by_risk": by_risk,
        "findings_by_severity": findings,
        "ci_results": ci,
        "average_analysis_seconds": round(sum(durations) / len(durations), 1) if durations else None,
        "recent": [{
            "id": a["id"], "repo_id": a["repo_id"], "pr_number": a.get("pr_number"),
            "status": a["status"], "risk": a["risk"]["level"], "ci_status": a.get("ci_status"),
            "decision": a["decision"]["decision"], "reviewer": a["decision"]["reviewer"],
            "created_at": a["created_at"],
        } for a in items[:8]],
    }
