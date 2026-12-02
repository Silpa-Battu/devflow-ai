"""Pull-request mode: analyse exactly the changes a PR introduces.

1. Ask GitHub for the PR's head commit and its merge base (what the "Files changed" tab uses).
2. Download only those commits into the already-imported repository (shallow fetch).
3. Every other DevFlow feature (changes, rules, AI review) then runs on merge_base..head.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple

from app.services.repositories.git import GitError, run_git
from app.services.repositories.importer import RepositoryImportError, repos_root

_PR_URL = re.compile(
    r"^https://github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9._-]{1,100})/pull/(\d{1,7})(?:/[a-z]*)?/?$"
)
_SHA = re.compile(r"^[0-9a-f]{40}$")


class PullRequestError(Exception):
    pass


def parse_pr_url(url: str) -> Tuple[str, str, int]:
    match = _PR_URL.match(url.strip())
    if not match:
        raise PullRequestError("Use a pull request link like https://github.com/owner/repo/pull/123")
    owner, name, number = match.groups()
    return owner, name, int(number)


def _has_commit(repo: Path, sha: str) -> bool:
    try:
        run_git(["cat-file", "-e", f"{sha}^{{commit}}"], cwd=repo)
        return True
    except GitError:
        return False


def fetch_pull_commits(repo: Path, number: int, head_sha: str, merge_base_sha: str,
                       depth: int, timeout: int) -> None:
    for sha in (head_sha, merge_base_sha):
        if not _SHA.match(sha):
            raise PullRequestError(f"Unexpected commit id from GitHub: {sha!r}")
    if not _has_commit(repo, head_sha):
        run_git(["fetch", "--depth", str(depth), "--no-tags", "origin",
                 f"+pull/{number}/head:refs/devflow/pr/{number}"], cwd=repo, timeout=timeout)
    if not _has_commit(repo, merge_base_sha):
        run_git(["fetch", "--depth", "1", "--no-tags", "origin", merge_base_sha],
                cwd=repo, timeout=timeout)
    for sha in (head_sha, merge_base_sha):
        if not _has_commit(repo, sha):
            raise PullRequestError(f"Could not download commit {sha[:7]} for PR #{number}.")


def _pull_file(data_dir: Path, repo_id: str, number: int) -> Path:
    folder = repos_root(data_dir).parent / "pulls"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{repo_id}__{number}.json"


def save_pull(data_dir: Path, repo_id: str, info: dict) -> dict:
    info = {**info, "repo_id": repo_id,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _pull_file(data_dir, repo_id, info["number"]).write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def load_pull(data_dir: Path, repo_id: str, number: int) -> dict:
    path = _pull_file(data_dir, repo_id, number)
    if not path.exists():
        raise PullRequestError(f"PR #{number} has not been imported for {repo_id}.")
    return json.loads(path.read_text(encoding="utf-8"))
