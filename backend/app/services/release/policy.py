"""Release readiness decision. DevFlow RECOMMENDS; a human makes the final decision.

Outcomes:
- blocked               a configured release-blocking condition exists
- insufficient_evidence required information is missing, so DevFlow will not say "ready"
- ready_with_warnings   no blockers, but non-blocking risks remain
- ready                 required checks passed and no notable risks were found
"""
from __future__ import annotations

from typing import Dict, List, Optional

DEFAULT_POLICY = {
    "block_on_critical_findings": True,
    "block_on_ci_failure": True,
    "evaluate_ci": True,                # False in pre-merge mode: the PR's own checks report CI
    "require_ci_results": True,         # no CI evidence -> insufficient_evidence
    "require_ai_review": False,         # off by default: AI review is slow on CPU-only machines
    "warn_without_ai_review": False,    # True to warn on every PR that had no AI review
    "warn_on_high_findings": True,
    "warn_on_risk_levels": ["medium", "high"],
}

STATUS_TEXT = {
    "blocked": "Blocked: do not release until the blocking issues are resolved.",
    "insufficient_evidence": "Insufficient evidence: required information is missing, so readiness cannot be confirmed.",
    "ready_with_warnings": "Ready with warnings: no blockers, but review the warnings before releasing.",
    "ready": "Ready: required checks passed and no notable risks were found.",
}


def decide(findings: List[dict], risk: dict, ci: Optional[dict], review_included: bool,
           policy: Optional[Dict] = None) -> dict:
    policy = {**DEFAULT_POLICY, **(policy or {})}
    checks: List[dict] = []
    blockers: List[str] = []
    gaps: List[str] = []
    warnings: List[str] = []

    def check(name: str, result: str, detail: str) -> None:
        checks.append({"check": name, "result": result, "detail": detail})

    # 1) Findings (rules = confirmed, llm = AI hypotheses)
    critical = [f for f in findings if f["severity"] == "critical"]
    high = [f for f in findings if f["severity"] == "high"]
    if critical and policy["block_on_critical_findings"]:
        names = "; ".join(f"{f['title']} ({f['file_path']}:{f['line_start']})" for f in critical[:5])
        blockers.append(f"{len(critical)} critical finding(s): {names}")
        check("Critical findings", "fail", names)
    else:
        check("Critical findings", "pass", "None.")
    if high and policy["warn_on_high_findings"]:
        warnings.append(f"{len(high)} high-severity finding(s) to review.")
        check("High-severity findings", "warning", f"{len(high)} found.")
    else:
        check("High-severity findings", "pass", "None.")

    # 2) CI/CD
    ci_status = (ci or {}).get("status", "unavailable")
    if not policy["evaluate_ci"]:
        check("CI/CD pipeline", "skipped", "Not evaluated here; see this pull request's own checks.")
    elif ci_status == "failed":
        failed = [r["name"] if r["name"] == j["name"] else f"{r['name']} / {j['name']}"
                  for r in ci["runs"] for j in r["failed_jobs"]]
        detail = ", ".join(failed[:5]) or "A workflow failed."
        (blockers if policy["block_on_ci_failure"] else warnings).append(f"CI failed: {detail}")
        check("CI/CD pipeline", "fail", detail)
    elif ci_status == "passed":
        check("CI/CD pipeline", "pass", "All workflow runs for this commit passed.")
    else:
        detail = {"running": "CI is still running.", "no_runs": "No CI results found for this commit (GitHub Actions, checks or commit statuses).",
                  "unavailable": "CI results could not be retrieved."}.get(ci_status, ci_status)
        (gaps if policy["require_ci_results"] else warnings).append(detail)
        check("CI/CD pipeline", "missing", detail)

    # 3) AI review
    if review_included:
        check("AI code review", "pass", "Included.")
    elif policy["require_ai_review"]:
        gaps.append("AI code review is required by policy but was not run.")
        check("AI code review", "missing", "Required by policy.")
    elif not policy["warn_without_ai_review"]:
        check("AI code review", "skipped", "Not run here (run `devflow check --ai` locally for an AI review).")
    else:
        warnings.append("AI code review was not run; only rule checks were applied to the code.")
        check("AI code review", "warning", "Not run (optional in this policy).")

    # 4) Risk
    level = risk["level"]
    if level in policy["warn_on_risk_levels"]:
        if (risk.get("impact") or {}).get("areas", True):
            why = risk["impact"]["summary"]
        else:
            top = [f["factor"].lower() for f in risk.get("factors", []) if f["points"] > 0][:3]
            why = "driven by " + ", ".join(top) + "." if top else risk["impact"]["summary"]
        warnings.append(f"Release risk is {level}: {why}")
        check("Release risk", "warning", f"{level} (score {risk['score']}).")
    elif level == "critical":
        check("Release risk", "fail", "critical (driven by critical findings).")
    else:
        check("Release risk", "pass", f"{level} (score {risk['score']}).")

    if blockers:
        status = "blocked"
    elif gaps:
        status = "insufficient_evidence"
    elif warnings:
        status = "ready_with_warnings"
    else:
        status = "ready"

    return {
        "status": status,
        "recommendation": STATUS_TEXT[status],
        "blockers": blockers,
        "missing_evidence": gaps,
        "warnings": warnings,
        "checks": checks,
        "policy": policy,
    }
