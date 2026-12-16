"""Collect GitHub Actions evidence for one commit, plus recent pipeline history."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional

from app.services.cicd.log_analyzer import analyze_log
from app.services.github.client import GitHubClient, GitHubError

FAILED = {"failure", "timed_out", "startup_failure"}


def _seconds(start: Optional[str], end: Optional[str]) -> Optional[int]:
    if not start or not end:
        return None
    try:
        a = datetime.fromisoformat(start.replace("Z", "+00:00"))
        b = datetime.fromisoformat(end.replace("Z", "+00:00"))
    except ValueError:
        return None
    return max(0, int((b - a).total_seconds()))


def _jobs(client: GitHubClient, base: str, run_id: int) -> List[dict]:
    return client.get_json(f"{base}/actions/runs/{run_id}/jobs?per_page=100").get("jobs", [])


def commit_runs(client: GitHubClient, owner: str, repo: str, head_sha: str,
                max_logs: int = 3) -> dict:
    base = f"/repos/{owner}/{repo}"
    runs = client.get_json(f"{base}/actions/runs?head_sha={head_sha}&per_page=30").get("workflow_runs", [])
    logs_left = max_logs
    result_runs: List[dict] = []

    for run in runs:
        failed_jobs: List[dict] = []
        jobs = _jobs(client, base, run["id"])
        for job in jobs:
            if job.get("conclusion") not in FAILED:
                continue
            failed_step = next((s["name"] for s in job.get("steps", []) if s.get("conclusion") in FAILED), None)
            entry = {"name": job.get("name", ""), "conclusion": job.get("conclusion"),
                     "failed_step": failed_step, "url": job.get("html_url", ""),
                     "analysis": None, "log_error": None}
            if logs_left > 0:
                logs_left -= 1
                try:
                    entry["analysis"] = analyze_log(client.get_text(f"{base}/actions/jobs/{job['id']}/logs"))
                except GitHubError as exc:
                    entry["log_error"] = str(exc)
            else:
                entry["log_error"] = "Log not downloaded (limit per analysis reached)."
            failed_jobs.append(entry)

        result_runs.append({
            "name": run.get("name", ""),
            "event": run.get("event", ""),
            "status": run.get("status", ""),
            "conclusion": run.get("conclusion"),
            "attempt": run.get("run_attempt", 1),
            "url": run.get("html_url", ""),
            "duration_seconds": _seconds(run.get("run_started_at") or run.get("created_at"), run.get("updated_at")),
            "jobs_total": len(jobs),
            "failed_jobs": failed_jobs,
        })

    result_runs += external_checks(client, base, head_sha)

    if not result_runs:
        status = "no_runs"
    elif any(r["status"] != "completed" for r in result_runs):
        status = "running"
    elif any(r["conclusion"] in FAILED for r in result_runs):
        status = "failed"
    else:
        status = "passed"
    return {"status": status, "runs": result_runs}


EXTERNAL_NOTE = ("Logs live in {provider}; DevFlow reads GitHub Actions logs directly. "
                 "Paste this job's log into the assistant (or `devflow explain --log`) for an analysis.")
# Checks that are not builds or tests: a contributor agreement passing is not evidence the app works.
NOT_CI = re.compile(r"(^|[/ _-])(cla|dco|license|licence|semantic|wip|stale|labels?|title|pr-title|conventional)"
                    r"($|[/ _-])", re.IGNORECASE)
STATE_TO_CONCLUSION = {"success": "success", "failure": "failure", "error": "failure", "pending": None}


def external_checks(client: GitHubClient, base: str, head_sha: str) -> List[dict]:
    """CI that reports to GitHub without being GitHub Actions: check runs from other apps and
    commit statuses (Buildkite, Jenkins, Bitrise, CircleCI, Codemagic...). Failures are listed with a
    link; their logs stay with that provider."""
    out: List[dict] = []

    def entry(name: str, provider: str, done: bool, conclusion: Optional[str], url: str) -> dict:
        failed = conclusion in FAILED
        return {"name": name, "event": "external", "status": "completed" if done else "in_progress",
                "conclusion": conclusion, "attempt": 1, "url": url or "", "duration_seconds": None,
                "jobs_total": 1, "provider": provider,
                "failed_jobs": [{"name": name, "conclusion": conclusion, "failed_step": None, "url": url or "",
                                 "analysis": None, "log_error": EXTERNAL_NOTE.format(provider=provider)}]
                               if failed else []}
    try:
        checks = client.get_json(f"{base}/commits/{head_sha}/check-runs?per_page=100").get("check_runs", [])
    except GitHubError:
        checks = []
    for c in checks:
        app = (c.get("app") or {})
        if app.get("slug") == "github-actions" or NOT_CI.search(c.get("name", "")):
            continue                                   # Actions are covered, with logs, above
        out.append(entry(c.get("name", "check"), app.get("name") or "an external CI service",
                         c.get("status") == "completed", c.get("conclusion"), c.get("html_url") or c.get("details_url")))
    try:
        statuses = client.get_json(f"{base}/commits/{head_sha}/status").get("statuses", [])
    except GitHubError:
        statuses = []
    failing = [s.get("context", "") for s in statuses if s.get("state") in ("failure", "error")]
    for s in statuses:
        state = s.get("state")
        context = s.get("context", "status")
        if NOT_CI.search(context):
            continue
        if state in ("failure", "error") and any(c.startswith(context + "/") for c in failing):
            continue          # an overall status (buildkite/app) that only repeats a failing step below it
        provider = context.split("/")[0] or "an external CI service"
        out.append(entry(context, provider, state != "pending", STATE_TO_CONCLUSION.get(state, state), s.get("target_url")))
    return out


def pipeline_history(client: GitHubClient, owner: str, repo: str, branch: str,
                     runs_to_check: int = 20, runs_for_steps: int = 5) -> dict:
    base = f"/repos/{owner}/{repo}"
    runs = client.get_json(
        f"{base}/actions/runs?branch={branch}&status=completed&per_page={runs_to_check}"
    ).get("workflow_runs", [])

    per_workflow: Dict[str, dict] = defaultdict(lambda: {"runs": 0, "failed": 0, "durations": []})
    by_commit: Dict[tuple, set] = defaultdict(set)
    flaky: List[dict] = []
    for run in runs:
        name = run.get("name", "")
        stats = per_workflow[name]
        stats["runs"] += 1
        if run.get("conclusion") in FAILED:
            stats["failed"] += 1
        d = _seconds(run.get("run_started_at") or run.get("created_at"), run.get("updated_at"))
        if d is not None:
            stats["durations"].append(d)
        by_commit[(name, run.get("head_sha"))].add(run.get("conclusion"))
        if run.get("run_attempt", 1) > 1 and run.get("conclusion") == "success":
            flaky.append({"workflow": name, "commit": (run.get("head_sha") or "")[:7],
                          "reason": f"passed on attempt {run['run_attempt']} after failing"})
    for (name, sha), conclusions in by_commit.items():
        if "success" in conclusions and conclusions & FAILED:
            flaky.append({"workflow": name, "commit": (sha or "")[:7],
                          "reason": "both failed and passed on the same commit"})

    step_times: Dict[str, List[int]] = defaultdict(list)
    for run in [r for r in runs if r.get("conclusion") == "success"][:runs_for_steps]:
        for job in _jobs(client, base, run["id"]):
            for step in job.get("steps", []):
                d = _seconds(step.get("started_at"), step.get("completed_at"))
                if d is not None:
                    step_times[f"{run.get('name', '')} / {job.get('name', '')} / {step.get('name', '')}"].append(d)
    slowest = sorted(({"step": k, "average_seconds": round(sum(v) / len(v)), "samples": len(v)}
                      for k, v in step_times.items()), key=lambda x: -x["average_seconds"])[:5]

    workflows = [{
        "workflow": name,
        "runs": s["runs"],
        "failure_rate": round(s["failed"] / s["runs"], 2) if s["runs"] else 0.0,
        "average_minutes": round(sum(s["durations"]) / len(s["durations"]) / 60, 1) if s["durations"] else None,
    } for name, s in per_workflow.items()]

    return {"branch": branch, "runs_analyzed": len(runs), "workflows": workflows,
            "flaky_candidates": flaky[:10], "slowest_steps": slowest}
