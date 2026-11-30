"""Download a public GitHub repository into backend/data/repos/<owner>__<name>.

Safety rules:
- Only https://github.com/<owner>/<repo> URLs are accepted.
- Size and visibility are checked with the GitHub API *before* downloading.
- Only recent history is downloaded (shallow clone), with a time limit.
- Nothing inside the repository is ever executed.
- Every path is checked to stay inside data/repos.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from app.services.repositories.git import run_git

_GITHUB_URL = re.compile(
    r"^https://github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$"
)
_REPO_ID = re.compile(r"^[a-z0-9-]{1,39}__[a-z0-9._-]{1,100}$")


class RepositoryImportError(Exception):
    """The repository can't be imported (bad URL, private, too big...)."""


class RepositoryNotFound(Exception):
    """No imported repository with this id."""


@dataclass(frozen=True)
class GitHubRepoRef:
    owner: str
    name: str

    @property
    def repo_id(self) -> str:
        return f"{self.owner}__{self.name}".lower()

    @property
    def web_url(self) -> str:
        return f"https://github.com/{self.owner}/{self.name}"


def parse_github_url(url: str) -> GitHubRepoRef:
    match = _GITHUB_URL.match(url.strip())
    if not match:
        raise RepositoryImportError(
            "Only public GitHub URLs like https://github.com/owner/repo are supported right now."
        )
    owner, name = match.groups()
    if name.startswith("."):
        raise RepositoryImportError("Invalid repository name.")
    return GitHubRepoRef(owner, name)


def github_clone_url(ref: GitHubRepoRef) -> str:
    """Where to clone from. Kept as a function so tests can point it at a local repo."""
    return f"{ref.web_url}.git"


def repos_root(data_dir: Path) -> Path:
    root = (Path(data_dir) / "repos").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def repo_path(data_dir: Path, repo_id: str) -> Path:
    """Folder of an imported repo. Rejects ids that could escape data/repos."""
    if not _REPO_ID.match(repo_id):
        raise RepositoryNotFound(f"Invalid repository id: {repo_id!r}")
    root = repos_root(data_dir)
    path = (root / repo_id).resolve()
    if path.parent != root:
        raise RepositoryNotFound(f"Invalid repository id: {repo_id!r}")
    return path


def _metadata_file(data_dir: Path, repo_id: str) -> Path:
    return repos_root(data_dir) / f"{repo_id}.json"


def fetch_github_metadata(ref: GitHubRepoRef, api_base: str, timeout: float = 10.0) -> dict:
    """Ask GitHub about the repo before downloading anything."""
    import httpx

    try:
        response = httpx.get(
            f"{api_base}/repos/{ref.owner}/{ref.name}",
            timeout=timeout,
            headers={"Accept": "application/vnd.github+json"},
        )
    except httpx.HTTPError as exc:
        raise RepositoryImportError(f"Could not reach GitHub: {exc}")
    if response.status_code == 404:
        raise RepositoryImportError("Repository not found, or it is not public.")
    if response.status_code == 403:
        raise RepositoryImportError("GitHub API rate limit reached. Try again in a few minutes.")
    if response.status_code != 200:
        raise RepositoryImportError(f"GitHub API returned status {response.status_code}.")
    data = response.json()
    return {
        "default_branch": data.get("default_branch") or "main",
        "size_kb": int(data.get("size") or 0),
        "private": bool(data.get("private")),
    }


def import_repository(
    url: str,
    data_dir: Path,
    *,
    depth: int,
    timeout: int,
    max_size_mb: int,
    api_base: str,
) -> Tuple[dict, bool]:
    """Import a repo. Returns (metadata, already_imported)."""
    ref = parse_github_url(url)
    dest = repo_path(data_dir, ref.repo_id)
    meta_file = _metadata_file(data_dir, ref.repo_id)

    if dest.exists() and meta_file.exists():
        return json.loads(meta_file.read_text(encoding="utf-8")), True
    if dest.exists():
        raise RepositoryImportError(
            f"An unfinished download exists at {dest}. Delete that folder and try again."
        )

    github = fetch_github_metadata(ref, api_base)
    if github["private"]:
        raise RepositoryImportError("Private repositories are not supported yet.")
    size_mb = github["size_kb"] / 1024
    if size_mb > max_size_mb:
        raise RepositoryImportError(
            f"Repository is {size_mb:.0f} MB; the limit is {max_size_mb} MB."
        )

    run_git(
        ["clone", "--depth", str(depth), "--single-branch", "--no-tags",
         "--", github_clone_url(ref), str(dest)],
        timeout=timeout,
    )

    metadata = {
        "id": ref.repo_id,
        "owner": ref.owner,
        "name": ref.name,
        "url": ref.web_url,
        "default_branch": github["default_branch"],
        "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "history_depth": depth,
    }
    meta_file.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata, False


def load_metadata(data_dir: Path, repo_id: str) -> dict:
    path = repo_path(data_dir, repo_id)
    meta_file = _metadata_file(data_dir, repo_id)
    if not (path.exists() and meta_file.exists()):
        raise RepositoryNotFound(f"Repository {repo_id!r} has not been imported.")
    return json.loads(meta_file.read_text(encoding="utf-8"))


def list_repositories(data_dir: Path) -> List[dict]:
    result = []
    for meta_file in sorted(repos_root(data_dir).glob("*.json")):
        try:
            result.append(load_metadata(data_dir, meta_file.stem))
        except (RepositoryNotFound, ValueError):
            continue
    return result
