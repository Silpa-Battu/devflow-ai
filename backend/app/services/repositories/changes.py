"""What changed between two commits: files, line counts, file categories.

Secret files (.env, keystores, google-services.json...) are flagged as sensitive.
Later steps must never send sensitive files to the AI model.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.services.repositories.detector import BUILD_FILE_NAMES, LANGUAGES, is_test_path
from app.services.repositories.git import GitError, run_git

# A git reference like HEAD, HEAD~3, main, origin/main or a commit hash.
# Must not start with "-" so nobody can sneak in a git option.
_SAFE_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/~^-]{0,99}$")

SENSITIVE_NAMES = {
    "google-services.json", "GoogleService-Info.plist", "local.properties",
    "keystore.properties", "secrets.properties", "credentials.json",
}
SENSITIVE_EXTENSIONS = {".jks", ".keystore", ".pem", ".key", ".p12", ".pfx", ".p8", ".mobileprovision"}
CI_PATHS = (".github/", ".circleci/", ".buildkite/", "fastlane/", ".gitlab-ci.yml", "Jenkinsfile",
            "bitrise.yml", "bitrise.yaml", "codemagic.yaml", "codemagic.yml", "azure-pipelines.yml",
            ".travis.yml", "appcenter-post-build.sh")
STATUS_NAMES = {"A": "added", "M": "modified", "D": "deleted", "R": "renamed",
                "C": "copied", "T": "type_changed"}


class InvalidReference(Exception):
    """A commit reference was unsafe or doesn't exist in the downloaded history."""


def is_sensitive(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return (
        name in SENSITIVE_NAMES
        or name == ".env" or name.startswith(".env.")
        or Path(name).suffix.lower() in SENSITIVE_EXTENSIONS
    )


def categorize(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    ext = Path(name).suffix.lower()
    if path.startswith(CI_PATHS) or name in CI_PATHS:
        return "ci"
    if is_test_path(path):
        return "test"
    if (name in BUILD_FILE_NAMES or name.endswith((".gradle", ".gradle.kts"))
            or path.startswith("gradle/") or ".xcodeproj/" in path
            or "/dependencies/" in f"/{path}"                     # dependency lock/baseline files
            or (name.endswith(".properties") and "gradle" in name.lower())):
        return "build"
    if name in ("AndroidManifest.xml", "Info.plist"):
        return "manifest"
    if "/res/" in f"/{path}" or "/assets/" in f"/{path}" or ".xcassets/" in path:
        return "resource"
    if ext in (".md", ".txt", ".rst"):
        return "docs"
    if ext in LANGUAGES:
        return "source"
    return "other"


def _check_ref(ref: str) -> str:
    if not _SAFE_REF.match(ref) or ".." in ref:
        raise InvalidReference(f"Unsafe or invalid commit reference: {ref!r}")
    return ref


def _resolve(repo: Path, ref: str) -> str:
    try:
        return run_git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], cwd=repo).strip()
    except GitError:
        raise InvalidReference(
            f"{ref!r} is not in the downloaded history (only recent commits are downloaded)."
        )


def list_commits(repo: Path, limit: int = 20) -> List[dict]:
    limit = max(1, min(limit, 100))
    out = run_git(["log", f"--max-count={limit}", "--format=%H%x1f%an%x1f%aI%x1f%s"], cwd=repo)
    commits = []
    for line in out.splitlines():
        sha, author, date, message = line.split("\x1f", 3)
        commits.append({"sha": sha, "author": author, "date": date, "message": message})
    return commits


def _parse_name_status(out: str) -> Dict[str, Tuple[str, Optional[str]]]:
    tokens, i, result = out.split("\0"), 0, {}
    while i < len(tokens) and tokens[i]:
        code = tokens[i][0]
        if code in "RC":
            old, new = tokens[i + 1], tokens[i + 2]
            i += 3
        else:
            old, new = None, tokens[i + 1]
            i += 2
        result[new] = (code, old)
    return result


def _parse_numstat(out: str) -> Dict[str, Tuple[int, int, bool]]:
    tokens, i, result = out.split("\0"), 0, {}
    while i < len(tokens) and tokens[i]:
        added, deleted, path = tokens[i].split("\t", 2)
        if path == "":                      # rename/copy: old and new path follow
            path = tokens[i + 2]
            i += 3
        else:
            i += 1
        binary = added == "-"
        result[path] = (0 if binary else int(added), 0 if binary else int(deleted), binary)
    return result


def get_changes(repo: Path, base: str = "HEAD~1", head: str = "HEAD") -> dict:
    base_sha = _resolve(repo, _check_ref(base))
    head_sha = _resolve(repo, _check_ref(head))

    statuses = _parse_name_status(run_git(["diff", "--name-status", "-z", "-M", base_sha, head_sha], cwd=repo))
    counts = _parse_numstat(run_git(["diff", "--numstat", "-z", "-M", base_sha, head_sha], cwd=repo))

    files = []
    for path, (code, old_path) in sorted(statuses.items()):
        added, deleted, binary = counts.get(path, (0, 0, False))
        files.append({
            "path": path,
            "old_path": old_path,
            "status": STATUS_NAMES.get(code, "unknown"),
            "category": categorize(path),
            "lines_added": added,
            "lines_deleted": deleted,
            "binary": binary,
            "sensitive": is_sensitive(path),
        })

    by_category: Dict[str, int] = {}
    for f in files:
        by_category[f["category"]] = by_category.get(f["category"], 0) + 1

    return {
        "base": base,
        "head": head,
        "base_commit": base_sha,
        "head_commit": head_sha,
        "files_changed": len(files),
        "lines_added": sum(f["lines_added"] for f in files),
        "lines_deleted": sum(f["lines_deleted"] for f in files),
        "by_category": by_category,
        "sensitive_files": [f["path"] for f in files if f["sensitive"]],
        "files": files,
    }
