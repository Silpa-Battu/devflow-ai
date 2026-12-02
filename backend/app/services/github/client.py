"""Small read-only GitHub API client. The token is optional and never logged or returned."""
from __future__ import annotations

from typing import Optional


class GitHubError(Exception):
    """GitHub could not be reached or refused the request."""


class GitHubClient:
    def __init__(self, api_base: str, token: str = "", timeout: float = 15.0, transport=None):
        self.api_base = api_base.rstrip("/")
        self.token = token.strip()
        self.timeout = timeout
        self.transport = transport       # lets tests fake GitHub

    def _headers(self) -> dict:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def get_json(self, path: str) -> dict:
        import httpx

        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.get(f"{self.api_base}{path}", headers=self._headers())
        except httpx.HTTPError as exc:
            raise GitHubError(f"Could not reach GitHub: {exc}")
        if response.status_code == 404:
            raise GitHubError("Not found on GitHub (or the repository is private).")
        if response.status_code in (401, 403, 429):
            hint = "" if self.token else " Add a read-only GITHUB_TOKEN to backend/.env for higher limits."
            raise GitHubError(f"GitHub refused the request ({response.status_code}).{hint}")
        if response.status_code != 200:
            raise GitHubError(f"GitHub returned {response.status_code}.")
        return response.json()

    def get_text(self, path: str, max_bytes: int = 3_000_000) -> str:
        """Download plain text (e.g. a job log). GitHub redirects logs to storage; httpx drops
        the Authorization header when it follows a redirect to another host."""
        import httpx

        try:
            with httpx.Client(timeout=60.0, transport=self.transport, follow_redirects=True) as client:
                response = client.get(f"{self.api_base}{path}", headers=self._headers())
        except httpx.HTTPError as exc:
            raise GitHubError(f"Could not download from GitHub: {exc}")
        if response.status_code in (401, 403):
            raise GitHubError("GitHub needs a token to download CI logs. Add GITHUB_TOKEN to backend/.env.")
        if response.status_code == 410:
            raise GitHubError("This log has expired on GitHub (logs are kept for a limited time).")
        if response.status_code != 200:
            raise GitHubError(f"GitHub returned {response.status_code} for the log.")
        return response.text[-max_bytes:]

    def get_pull_request(self, owner: str, repo: str, number: int) -> dict:
        data = self.get_json(f"/repos/{owner}/{repo}/pulls/{number}")
        base, head = data["base"], data["head"]
        compare = self.get_json(f"/repos/{owner}/{repo}/compare/{base['sha']}...{head['sha']}")
        return {
            "number": data["number"],
            "title": data.get("title") or "",
            "author": (data.get("user") or {}).get("login", ""),
            "state": "merged" if data.get("merged_at") else data.get("state", ""),
            "url": data.get("html_url", ""),
            "base_ref": base.get("ref", ""),
            "head_ref": head.get("ref", ""),
            "base_sha": base["sha"],
            "head_sha": head["sha"],
            # GitHub's "Files changed" tab compares the PR head with this merge base.
            "merge_base_sha": compare["merge_base_commit"]["sha"],
            "github_changed_files": int(data.get("changed_files") or 0),
            "additions": int(data.get("additions") or 0),
            "deletions": int(data.get("deletions") or 0),
        }
