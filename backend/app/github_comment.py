"""Post or update the DevFlow AI comment on a GitHub pull request (used by the GitHub Action).

Uses only the Python standard library and the workflow's own GITHUB_TOKEN.
Updates its previous comment instead of adding a new one on every push.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

from app.services.release.report import COMMENT_MARKER


def _request(method: str, url: str, token: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
        "User-Agent": "devflow-ai",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read() or b"null")


def pr_number_from_event() -> int:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    return int(event["pull_request"]["number"])


ALL_CLEAR = (COMMENT_MARKER + "\n## DevFlow AI: ✅ no findings\n\nThe latest commit has no DevFlow findings. "
             "This comment replaces an earlier report.\n")


def upsert_comment(report_path: Path, json_path: Path = None, mode: str = "always") -> str:
    """mode: always | findings (comment only when there is something to say)."""
    token = os.environ["GITHUB_TOKEN"]
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    repo = os.environ["GITHUB_REPOSITORY"]
    number = pr_number_from_event()
    body = report_path.read_text(encoding="utf-8")[:65000]          # GitHub's comment size limit

    quiet = False
    if mode == "findings" and json_path is not None:
        report = json.loads(Path(json_path).read_text(encoding="utf-8"))
        quiet = not report.get("findings") and report.get("status") in ("ready", "ready_with_warnings")

    comments = _request("GET", f"{api}/repos/{repo}/issues/{number}/comments?per_page=100", token) or []
    mine = [c for c in comments if COMMENT_MARKER in (c.get("body") or "")]
    if quiet:
        if mine:   # don't leave an old warning standing once the PR is clean
            _request("PATCH", f"{api}/repos/{repo}/issues/comments/{mine[-1]['id']}", token, {"body": ALL_CLEAR})
            return f"replaced the old report with an all-clear on PR #{number}"
        return f"no findings on PR #{number}; no comment posted (comment: findings)"
    if mine:
        _request("PATCH", f"{api}/repos/{repo}/issues/comments/{mine[-1]['id']}", token, {"body": body})
        return f"updated comment on PR #{number}"
    _request("POST", f"{api}/repos/{repo}/issues/{number}/comments", token, {"body": body})
    return f"posted comment on PR #{number}"


if __name__ == "__main__":
    try:
        json_arg = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        print(upsert_comment(Path(sys.argv[1]), json_arg, os.environ.get("DEVFLOW_COMMENT_MODE", "always")))
    except Exception as exc:   # a comment failure must not hide the analysis result
        print(f"::warning::DevFlow AI could not post the PR comment: {exc}")
