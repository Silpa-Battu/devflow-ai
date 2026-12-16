"""End-to-end smoke and performance test against a running DevFlow AI server.

Runs the real user flow on the latest merged pull request of several real repositories
and reports what worked, what failed, and how long each step took.

    cd backend
    python -m scripts.smoke_test                                  # local server
    python -m scripts.smoke_test --api https://<your-api>.onrender.com --dashboard https://<your-app>.vercel.app

Standard library only, so it runs anywhere Python 3.9+ does.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

DEFAULT_REPOS = [
    "android/nowinandroid",            # Android, Kotlin, large multi-module app
    "android/architecture-samples",    # Android, smaller app
    "Automattic/simplenote-ios",       # iOS, Swift
    "kickstarter/ios-oss",             # iOS, ~3.7 GB: should be refused by the size limit
]
SAMPLE_LOG = ("> Task :app:compileDebugKotlin FAILED\n"
              "e: file:///home/runner/work/app/src/main/java/Login.kt:12:5 Unresolved reference: validateEmail\n")


def _token() -> str:
    token = os.environ.get("GITHUB_TOKEN", "")
    env = Path(__file__).resolve().parents[1] / ".env"
    if not token and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("GITHUB_TOKEN="):
                token = line.split("=", 1)[1].strip()
    return token


def call(method: str, url: str, body=None, headers=None, timeout: float = 600) -> Tuple[int, object, float]:
    """Returns (status, parsed JSON or text, seconds)."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", "User-Agent": "devflow-smoke",
                                          **(headers or {})})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw, status = resp.read(), resp.status
    except urllib.error.HTTPError as exc:
        raw, status = exc.read(), exc.code
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, str(exc), time.monotonic() - started
    seconds = time.monotonic() - started
    try:
        return status, json.loads(raw), seconds
    except ValueError:
        return status, raw.decode("utf-8", "replace"), seconds


def latest_merged_pr(repo: str, token: str) -> Optional[int]:
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    status, body, _ = call("GET", f"https://api.github.com/repos/{repo}/pulls?state=closed&per_page=30",
                           headers=headers, timeout=30)
    if status != 200 or not isinstance(body, list):
        return None
    merged = [p for p in body if p.get("merged_at")]
    return merged[0]["number"] if merged else None


def detail(body) -> str:
    if isinstance(body, dict):
        return str(body.get("detail") or body)[:160]
    return str(body)[:160]


def main() -> int:
    parser = argparse.ArgumentParser(description="DevFlow AI smoke + performance test")
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--dashboard", default="http://localhost:3000")
    parser.add_argument("--no-dashboard", action="store_true", help="skip the dashboard page check")
    parser.add_argument("--repos", nargs="*", default=DEFAULT_REPOS)
    args = parser.parse_args()
    api = args.api.rstrip("/")
    token = _token()
    rows, problems = [], []

    def step(name: str, status: int, seconds: float, ok: bool, note: str = "") -> None:
        rows.append((name, "PASS" if ok else "FAIL", status, f"{seconds:.1f}s", note))
        if not ok:
            problems.append(f"{name}: {note}")
        print(f"  {'PASS' if ok else 'FAIL':4} {seconds:6.1f}s  {name}  {note}", flush=True)

    print(f"DevFlow AI smoke test against {api}\n")
    s, body, t = call("GET", f"{api}/health", timeout=120)
    step("health", s, t, s == 200, f"ai_enabled={body.get('ai_enabled')}" if isinstance(body, dict) else detail(body))
    if s != 200:
        print("\nServer not reachable; stopping.")
        return 1

    if args.dashboard and not args.no_dashboard:
        s, page, t = call("GET", args.dashboard, timeout=120)
        why = ("not running (start it with `npm run dev` in frontend/, or pass --no-dashboard to skip)"
               if s == 0 else f"HTTP {s}")
        step("dashboard page loads", s, t, s == 200, "" if s == 200 else why)

    s, body, t = call("POST", f"{api}/ci/analyze-log", {"log": SAMPLE_LOG})
    step("CI log analysis (pasted log)", s, t, s == 200 and body.get("primary_category") == "compilation",
         str(body.get("primary_category")) if isinstance(body, dict) else detail(body))

    s, body, t = call("POST", f"{api}/assistant/explain", {"error_text": SAMPLE_LOG, "use_ai": False})
    step("assistant instant explanation", s, t, s == 200 and bool(isinstance(body, dict) and body.get("quick")),
         (body.get("quick") or {}).get("summary", "")[:60] if isinstance(body, dict) else detail(body))

    for repo in args.repos:
        print(f"\n{repo}")
        number = latest_merged_pr(repo, token)
        if number is None:
            step(f"{repo}: find a merged PR", 0, 0, False, "GitHub API returned no merged PR (rate limit or no access)")
            continue
        url = f"https://github.com/{repo}/pull/{number}"
        s, body, t = call("POST", f"{api}/pulls/import", {"url": url})
        if s == 400 and "limit" in detail(body).lower():
            step(f"{repo} #{number}: import", s, t, True, f"refused as expected: {detail(body)}")
            continue
        ok = s == 200
        files = body.get("changes", {}).get("files_changed") if ok else None
        step(f"{repo} #{number}: import PR", s, t, ok, f"{files} files changed" if ok else detail(body))
        if not ok:
            continue
        repo_id = body["pull"]["repo_id"]

        s, rules, t = call("GET", f"{api}/repositories/{repo_id}/pulls/{number}/rules")
        step(f"{repo} #{number}: mobile rules", s, t, s == 200,
             f"{len(rules.get('findings', []))} findings" if s == 200 else detail(rules))

        s, a, t = call("POST", f"{api}/repositories/{repo_id}/assessments", {"pr_number": number})
        note = (f"{a['status']} · risk {a['risk']['level']} · CI {a['ci_status']} · {len(a['findings'])} findings"
                if s == 201 else detail(a))
        step(f"{repo} #{number}: full assessment", s, t, s == 201, note)
        if s == 201:   # CI evidence must be real, not a "could not download" placeholder
            log_errors = [j.get("log_error") for r in (a.get("ci") or {}).get("runs", [])
                          for j in r.get("failed_jobs", []) if r.get("event") != "external"]
            bad = [e for e in log_errors if e and "token" in e.lower()]
            step(f"{repo} #{number}: CI logs analysed", 0, 0, not bad,
                 bad[0] if bad else f"{len(log_errors)} failed job(s), logs read" if log_errors else "no failed jobs")
        if s == 201:
            s2, md, t2 = call("GET", f"{api}/assessments/{a['id']}/report.md")
            step(f"{repo} #{number}: markdown report", s2, t2, s2 == 200 and "Release assessment" in str(md))

    s, body, t = call("GET", f"{api}/dashboard/summary")
    step("dashboard summary", s, t, s == 200,
         f"{body.get('repositories')} repos · {body.get('assessments')} assessments" if isinstance(body, dict) else "")

    passed = sum(r[1] == "PASS" for r in rows)
    print(f"\n{passed}/{len(rows)} checks passed")
    for p in problems:
        print(f"  ✗ {p}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
