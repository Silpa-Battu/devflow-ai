"""CI/CD analysis: GitHub Actions results for a commit or PR, uploaded logs, and optimizations."""
from fastapi import APIRouter, Depends, HTTPException

from app.api.pulls import _pull, get_github_client
from app.api.repositories import _data_dir, _repo_folder
from app.core.config import get_settings
from app.core.rate_limit import rate_limited
from app.schemas.cicd import CIReport, LogAnalysis, LogAnalysisRequest
from app.services.cicd.github_actions import commit_runs, pipeline_history
from app.services.cicd.log_analyzer import MAX_LOG_CHARS, analyze_log
from app.services.cicd.workflow_checks import check_workflows
from app.services.github.client import GitHubError
from app.services.repositories import changes, importer
from app.services.repositories.detector import detect_project

router = APIRouter(tags=["ci/cd"])


@router.post("/ci/analyze-log", response_model=LogAnalysis, dependencies=[Depends(rate_limited)])
def analyze_uploaded_log(request: LogAnalysisRequest) -> dict:
    """Paste any CI log (GitHub Actions, Jenkins, Bitrise...) to find the failure and likely cause."""
    if len(request.log) > MAX_LOG_CHARS:
        raise HTTPException(status_code=413, detail="Log is larger than 2 MB; paste the end of it.")
    return analyze_log(request.log)


def build_report(repo_id: str, head: str) -> dict:
    folder = _repo_folder(repo_id)
    meta = importer.load_metadata(_data_dir(), repo_id)
    try:
        head_sha = changes._resolve(folder, changes._check_ref(head))
    except changes.InvalidReference as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    detection = detect_project(folder)
    optimizations = check_workflows(folder, detection["ci_workflows"], "Android" in detection["platforms"])
    missing = []
    if not detection["ci_workflows"]:
        missing.append("No GitHub Actions workflow files found in this repository.")

    client = get_github_client()
    if not client.token:
        missing.append("No GITHUB_TOKEN set: CI logs cannot be downloaded and API limits are low.")
    status, runs, history = "unavailable", [], None
    try:
        commit = commit_runs(client, meta["owner"], meta["name"], head_sha)
        status, runs = commit["status"], commit["runs"]
        history = pipeline_history(client, meta["owner"], meta["name"], meta["default_branch"])
    except GitHubError as exc:
        missing.append(f"GitHub Actions data unavailable: {exc}")

    if status == "no_runs":
        missing.append("No GitHub Actions runs found for this commit.")
    if history:
        for wf in history["workflows"]:
            if wf["runs"] >= 5 and wf["failure_rate"] >= 0.5:
                optimizations.append({
                    "kind": "failing_workflow",
                    "title": f"Workflow keeps failing on {history['branch']}: {wf['workflow']}",
                    "detail": f"Failed in {round(wf['failure_rate'] * 100)}% of its last {wf['runs']} completed runs.",
                    "evidence": "GitHub Actions run history",
                    "impact": "A check that always fails gets ignored; fix it or disable it so real failures stand out."})
        for step in history["slowest_steps"][:3]:
            if step["average_seconds"] >= 120:
                optimizations.append({
                    "kind": "slow_step", "title": f"Slow step: {step['step']}",
                    "detail": f"Takes about {step['average_seconds'] // 60} min on average "
                              f"({step['samples']} recent successful runs).",
                    "evidence": "GitHub Actions run history", "impact": "Biggest place to save pipeline time."})
        for f in history["flaky_candidates"][:3]:
            optimizations.append({
                "kind": "flaky", "title": f"Possible flaky workflow: {f['workflow']}",
                "detail": f"Commit {f['commit']} {f['reason']}.", "evidence": "GitHub Actions run history",
                "impact": "Flaky checks waste re-runs and teach people to ignore failures."})

    return {"repo_id": repo_id, "head_commit": head_sha, "status": status, "runs": runs,
            "optimizations": optimizations, "history": history, "missing_information": missing}


@router.get("/repositories/{repo_id}/ci", response_model=CIReport)
def ci_for_commit(repo_id: str, head: str = "HEAD") -> dict:
    """CI status, failure analysis and pipeline optimization suggestions for a commit."""
    return build_report(repo_id, head)


@router.get("/repositories/{repo_id}/pulls/{number}/ci", response_model=CIReport)
def ci_for_pull(repo_id: str, number: int) -> dict:
    return build_report(repo_id, _pull(repo_id, number)["head_sha"])
