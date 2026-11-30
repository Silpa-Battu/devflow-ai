"""One safe way to run git. Every git call in DevFlow goes through run_git()."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import List, Optional, Union


class GitError(Exception):
    """A git command failed, timed out, or git is not installed."""


# Never prompt for passwords, never download large LFS files.
_SAFE_ENV = {"GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}

# quotepath=off: keep non-English file names readable
# longpaths=true: Windows path-length limit
# symlinks=false: a repo can't use symlinks to point outside its own folder
_SAFE_CONFIG = ["-c", "core.quotepath=off", "-c", "core.longpaths=true", "-c", "core.symlinks=false"]


def run_git(args: List[str], cwd: Optional[Union[str, Path]] = None, timeout: int = 30) -> str:
    """Run `git <args>` and return its output. Raises GitError on any failure."""
    command = ["git", *_SAFE_CONFIG, *args]
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            env={**os.environ, **_SAFE_ENV},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise GitError(f"git {args[0]} timed out after {timeout} seconds")
    except FileNotFoundError:
        raise GitError("git is not installed or not on PATH")
    if result.returncode != 0:
        raise GitError(result.stderr.strip() or f"git {args[0]} failed")
    return result.stdout
