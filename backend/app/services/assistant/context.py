"""Find the files and lines an error message points to, and read the real code around them.

Only files tracked by Git are read, secret files are never read, and code is redacted.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional, Tuple

from app.services.repositories.changes import is_sensitive
from app.services.repositories.git import GitError, run_git
from app.services.review.redact import redact

_LOCATION = re.compile(
    r"((?:[A-Za-z]:)?[\w./\\-]*?[\w-]+\.(?:kt|kts|java|swift|m|mm|dart|xml|gradle|ts|tsx|js|jsx|py|toml|yml|yaml))"
    r"(?::|\(|, line |\s+line\s+)(\d{1,6})")
MAX_LOCATIONS = 3


def extract_locations(text: str) -> List[Tuple[str, int]]:
    """'e: file:///w/app/src/main/java/Login.kt:12:5 ...' -> [('w/app/src/main/java/Login.kt', 12)]"""
    found: List[Tuple[str, int]] = []
    for path, line in _LOCATION.findall(text.replace("file://", "")):
        path = path.replace("\\", "/").lstrip("/")
        item = (path, int(line))
        if item not in found:
            found.append(item)
    return found


def tracked_files(repo: Path) -> List[str]:
    try:
        return run_git(["ls-files"], cwd=repo, timeout=60).splitlines()
    except GitError:
        return []


def locate(path: str, files: List[str]) -> Optional[str]:
    """Match an absolute CI path or a bare file name to a file tracked in the repository."""
    parts = path.split("/")
    for size in range(len(parts), 0, -1):              # longest matching suffix wins
        suffix = "/".join(parts[-size:])
        matches = [f for f in files if f == suffix or f.endswith("/" + suffix)]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1 and size == 1:
            return None                                # ambiguous bare file name
    return None


def code_snippet(repo: Path, rel: str, line: int, radius: int = 10) -> Optional[dict]:
    if is_sensitive(rel):
        return None
    path = (repo / rel).resolve()
    if repo.resolve() not in path.parents or not path.is_file() or path.stat().st_size > 2_000_000:
        return None
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if not 1 <= line <= len(lines):
        return None
    start, end = max(1, line - radius), min(len(lines), line + radius)
    numbered = [f"{n:>5}{'>' if n == line else ' '} {redact(lines[n - 1])}" for n in range(start, end + 1)]
    return {"path": rel, "line": line, "start": start, "end": end, "code": "\n".join(numbered)}


def find_code_context(repo: Path, text: str) -> List[dict]:
    files = tracked_files(repo)
    snippets: List[dict] = []
    for path, line in extract_locations(text):
        rel = locate(path, files)
        if rel:
            snip = code_snippet(repo, rel, line)
            if snip and all(s["path"] != rel or s["line"] != line for s in snippets):
                snippets.append(snip)
        if len(snippets) >= MAX_LOCATIONS:
            break
    return snippets
