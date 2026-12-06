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


def upsert_comment(report_path: Path) -> str:
    token = os.environ["GITHUB_TOKEN"]
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    repo = os.environ["GITHUB_REPOSITORY"]
    number = pr_number_from_event()
    body = report_path.read_text(encoding="utf-8")[:65000]          # GitHub's comment size limit

    comments = _request("GET", f"{api}/repos/{repo}/issues/{number}/comments?per_page=100", token) or []
    mine = [c for c in comments if COMMENT_MARKER in (c.get("body") or "")]
    if mine:
        _request("PATCH", f"{api}/repos/{repo}/issues/comments/{mine[-1]['id']}", token, {"body": body})
        return f"updated comment on PR #{number}"
    _request("POST", f"{api}/repos/{repo}/issues/{number}/comments", token, {"body": body})
    return f"posted comment on PR #{number}"


if __name__ == "__main__":
    try:
        print(upsert_comment(Path(sys.argv[1])))
    except Exception as exc:   # a comment failure must not hide the analysis result
        print(f"::warning::DevFlow AI could not post the PR comment: {exc}")
