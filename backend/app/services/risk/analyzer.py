"""Explainable release-risk indicator and user-impact estimate.

This is a transparent, rule-based score (in the spirit of just-in-time defect prediction:
size, sensitive areas, findings, tests). It is NOT a trained or validated prediction model,
and every point it adds is listed with its reason and evidence.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

# Sensitive app areas, detected from changed file paths.
# (pattern, area name, who is affected, why it matters, extra rollout advice, points)
AREAS = [
    (r"auth(?!or)|login|signin|sign_in|signup|session|oauth|password|biometric",
     "Authentication", "All users who sign in",
     "A bug here can lock users out or expose accounts.",
     "Test sign-in, sign-out, session expiry and password reset on a real device.", 3),
    (r"payment|billing|purchase|checkout|subscription|wallet|iap|invoice",
     "Payments", "Paying users",
     "Errors can charge users wrongly or block purchases, which directly costs revenue.",
     "Test purchase, cancel and refund flows in the store's sandbox before release.", 3),
    (r"migration|database|/db/|room|realm|sqlite|datastore|sharedpref|keystore|encrypt|crypto",
     "Stored user data", "Every user who updates the app",
     "Data bugs can lose or corrupt what users saved, and are hard to undo after release.",
     "Test upgrading from the previous app version with real data before release.", 3),
    (r"secret|credential|signing|provision|\.jks$|\.keystore$|\.p12$|\.mobileprovision$|\.enc$|\.age$"
     r"|google-services\.json$|googleservice-info\.plist$",
     "App secrets & signing", "All users of the next release",
     "If secrets or signing break, release builds fail or ship without working API keys.",
     "Make a signed release build on CI from a clean checkout and check that API keys work in it.", 2),
    (r"(^|/)androidmanifest\.xml$|info\.plist$|permission",
     "Permissions & app configuration", "All users",
     "Permission and manifest changes affect store review and what users are asked to allow.",
     "Check the store listing / data-safety form and the permission prompts.", 2),
    (r"application\.(kt|java|swift)$|mainactivity|appdelegate|scenedelegate|splash|startup|initializer",
     "App startup", "All users",
     "A crash at startup makes the app unusable for everyone who updates.",
     "Watch crash-free rate and startup time closely in the first hours.", 3),
    (r"network|/api/|(^|/)api\w*\.(kt|java|swift|dart)$|retrofit|okhttp|http|graphql|websocket|interceptor",
     "Networking", "Users of online features",
     "Network changes can break loading, syncing or error handling.",
     "Test with slow, offline and flaky connections.", 2),
    (r"notification|fcm|firebase.?messaging|push",
     "Notifications", "Users with notifications on",
     "Broken or duplicated notifications annoy users quickly.",
     "Test notification delivery and tap-through on Android 13+ (permission prompt).", 1),
    (r"navigation|navgraph|deeplink|deep_link|router",
     "Navigation & deep links", "Users moving between screens or opening links",
     "Navigation bugs can trap users on a screen or break links from emails and ads.",
     "Test back navigation, process death, and every deep link.", 1),
    (r"webview",
     "WebView", "Users of in-app web pages",
     "WebView changes can open security holes (JavaScript bridges, file access).",
     "Review JavaScript and file-access settings.", 2),
]
_AREA_PATTERNS = [(re.compile(a[0], re.IGNORECASE), *a[1:]) for a in AREAS]

SEVERITY_POINTS = {"critical": 5, "high": 3, "medium": 1, "low": 0, "info": 0}
# "critical" is never reached by score alone: it requires an actual critical finding.
LEVELS = [(8, "high"), (4, "medium"), (0, "low")]
MAX_AREA_POINTS = 5

ROLLOUT = {
    "low": ["Normal release is reasonable.", "Monitor crash reports for the first day."],
    "medium": ["Use a staged rollout (e.g. 20% → 50% → 100%).",
               "Watch crash-free users and key flows before each increase."],
    "high": ["Use a slow staged rollout (e.g. 5% → 20% → 50% → 100% over several days).",
             "Put the risky change behind a feature flag so it can be switched off without a new release.",
             "Prepare a rollback plan and have someone on call after release."],
    "critical": ["Do not release until the critical findings are fixed and re-checked.",
                 "After fixing, re-run DevFlow and follow the high-risk rollout plan."],
}


def _level(score: int, has_critical: bool) -> str:
    if has_critical:
        return "critical"
    for threshold, name in LEVELS:
        if score >= threshold:
            return name
    return "low"


def analyze_risk(changeset: dict, findings: List[dict], ai_review_included: bool,
                 ci_included: bool = False, critical_paths: Optional[List[str]] = None) -> dict:
    factors: List[dict] = []

    def add(name: str, points: int, detail: str, evidence: Optional[List[str]] = None) -> None:
        if points:
            factors.append({"factor": name, "points": points, "detail": detail,
                            "evidence": (evidence or [])[:10]})

    files = [f for f in changeset["files"] if not f["binary"]]
    lines = changeset["lines_added"] + changeset["lines_deleted"]

    # 1) Size of the change
    size_points = 3 if lines > 500 else 2 if lines > 200 else 1 if lines > 50 else 0
    add("Change size", size_points, f"{lines} lines changed across {len(files)} files.")
    if len(files) > 20:
        add("Many files touched", 2, f"{len(files)} files changed; wide changes are harder to review.")
    elif len(files) > 8:
        add("Many files touched", 1, f"{len(files)} files changed.")

    # 2) Sensitive areas -> user impact
    areas: List[dict] = []
    area_points_left = MAX_AREA_POINTS     # touching many areas adds up, but only to a limit
    for pattern, name, users, why, advice, points in _AREA_PATTERNS:
        hits = [f["path"] for f in files if pattern.search(f["path"])]
        if hits:
            areas.append({"area": name, "users_affected": users, "why": why,
                          "advice": advice, "files": hits[:10]})
            given = min(points, area_points_left)
            area_points_left -= given
            if given:
                add(f"Touches {name.lower()}", given, why, hits)
            else:
                factors.append({"factor": f"Touches {name.lower()}", "points": 0,
                                "detail": why + " (area points already at their limit)",
                                "evidence": hits[:10]})

    # 2b) Code the team marked as critical in .devflow.yml
    if critical_paths:
        from app.services.config import path_matches
        hits = [f["path"] for f in files if path_matches(f["path"], critical_paths)]
        if hits:
            add("Touches team-critical code", 3, "Files your team marked as critical in .devflow.yml changed.", hits)

    # 3) Build and dependency changes
    build = [f["path"] for f in files if f["category"] == "build"]
    if build:
        add("Build configuration changed", 1, "Build or dependency files changed.", build)

    pipeline = [f["path"] for f in files if f["category"] == "ci"]
    if pipeline:
        add("CI/release pipeline changed", 1, "Changes to how the app is built, tested or shipped.", pipeline)

    # 4) Findings from rules and the AI review
    counts: Dict[str, int] = {}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    for severity in ("critical", "high", "medium"):
        n = counts.get(severity, 0)
        if n:
            per = SEVERITY_POINTS[severity]
            pts = min(n * per, per * 3)          # cap so one noisy file can't dominate
            examples = [f"{f['title']} ({f['file_path']}:{f['line_start']})"
                        for f in findings if f["severity"] == severity]
            add(f"{severity.capitalize()} findings", pts, f"{n} {severity} finding(s).", examples)

    # 5) Tests
    source = [f for f in files if f["category"] == "source"]
    tests = [f["path"] for f in files if f["category"] == "test"]
    if source and not tests:
        add("No test changes", 1, "Code changed but no tests were added or updated.")
    if tests:
        add("Tests updated", -1, f"{len(tests)} test file(s) changed alongside the code.", tests)

    score = max(0, sum(f["points"] for f in factors))
    level = _level(score, counts.get("critical", 0) > 0)

    rollout = list(ROLLOUT[level])
    for a in areas:
        rollout.append(f"{a['area']}: {a['advice']}")

    missing = []
    if not ai_review_included:
        missing.append("AI code review not included. Run a review and pass its id for a fuller picture.")
    if not ci_included:
        missing.append("CI/CD results not included yet.")
    missing.append("User impact is estimated from which code areas changed, not from real usage, "
                   "crash or analytics data.")

    if areas:
        impact_summary = "Likely affects: " + "; ".join(f"{a['area']} ({a['users_affected']})" for a in areas) + "."
    else:
        impact_summary = "No sensitive app areas detected from the changed file paths."

    confidence = "medium" if ai_review_included else "low"
    return {
        "level": level,
        "score": score,
        "factors": sorted(factors, key=lambda f: -f["points"]),
        "impact": {"summary": impact_summary, "areas": areas},
        "rollout": rollout,
        "finding_counts": counts,
        "confidence": confidence,
        "missing_information": missing,
        "method": "Transparent rule-based risk indicator (size, sensitive areas, findings, tests). "
                  "Not a trained or validated prediction model.",
    }
