"""Turn `git diff` output for one file into numbered lines the AI model can cite."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from app.services.repositories.git import run_git
from app.services.review.redact import redact

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass
class DiffLine:
    number: Optional[int]   # line number in the NEW file (None for removed lines and hunk headers)
    kind: str               # "+", "-", " " or "@@"
    text: str


@dataclass
class FileContext:
    path: str
    lines: List[DiffLine]
    rendered: str
    truncated: bool
    valid_lines: Set[int] = field(default_factory=set)
    added_lines: Set[int] = field(default_factory=set)

    def evidence(self, start: int, end: int, max_lines: int = 15) -> str:
        """The real code for a line range, including removed lines just before/inside it."""
        index_of: Dict[int, int] = {l.number: i for i, l in enumerate(self.lines) if l.number is not None}
        if start not in index_of:
            return ""
        first = index_of[start]
        while first > 0 and self.lines[first - 1].kind == "-":
            first -= 1
        picked: List[str] = []
        i = first
        while i < len(self.lines) and len(picked) < max_lines:
            line = self.lines[i]
            if line.kind == "@@" or (line.number is not None and line.number > end):
                break
            picked.append(f"{'-' if line.kind == '-' else ' '} {line.text}")
            i += 1
        return "\n".join(picked)


def parse_diff(diff_text: str) -> List[DiffLine]:
    lines: List[DiffLine] = []
    new_number: Optional[int] = None
    for raw in diff_text.splitlines():
        match = _HUNK.match(raw)
        if match:
            new_number = int(match.group(1))
            lines.append(DiffLine(None, "@@", raw))
            continue
        if new_number is None or raw.startswith("\\"):   # file header or "\ No newline at end of file"
            continue
        if raw.startswith("+"):
            lines.append(DiffLine(new_number, "+", redact(raw[1:])))
            new_number += 1
        elif raw.startswith("-"):
            lines.append(DiffLine(None, "-", redact(raw[1:])))
        else:
            lines.append(DiffLine(new_number, " ", redact(raw[1:])))
            new_number += 1
    return lines


def render(lines: List[DiffLine], max_chars: int):
    out: List[str] = []
    total = 0
    shown: List[DiffLine] = []
    for line in lines:
        if line.kind == "@@":
            text = "..."
        else:
            number = f"{line.number:>5}" if line.number is not None else "     "
            text = f"{number} {line.kind} {line.text}"
        if total + len(text) + 1 > max_chars:
            return "\n".join(out), shown, True
        out.append(text)
        shown.append(line)
        total += len(text) + 1
    return "\n".join(out), shown, False


def split_diff_by_file(diff_text: str) -> Dict[str, str]:
    """Split the output of one `git diff` over many files into {new_path: that file's diff}."""
    files: Dict[str, str] = {}
    current: Optional[str] = None
    chunk: List[str] = []

    def flush() -> None:
        if current is not None:
            files[current] = "\n".join(chunk) + "\n"

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            flush()
            chunk, current = [line], None
            continue
        chunk.append(line)
        if line.startswith("+++ ") and current is None:
            target = line[4:].strip().strip('"')
            if target != "/dev/null":
                current = target[2:] if target.startswith("b/") else target
        elif line.startswith("--- ") and current is None:
            source = line[4:].strip().strip('"')     # remembered in case the file was deleted
            if source != "/dev/null":
                current = source[2:] if source.startswith("a/") else source
    flush()
    return files


def context_from_diff(path: str, diff_text: str, max_chars: int) -> FileContext:
    rendered, shown, truncated = render(parse_diff(diff_text), max_chars)
    context = FileContext(path=path, lines=shown, rendered=rendered, truncated=truncated)
    context.valid_lines = {l.number for l in shown if l.number is not None}
    context.added_lines = {l.number for l in shown if l.kind == "+"}
    return context


def build_file_context(repo: Path, base_sha: str, head_sha: str, path: str, max_chars: int) -> FileContext:
    diff_text = run_git(["diff", "--unified=3", "--no-color", base_sha, head_sha, "--", path], cwd=repo)
    rendered, shown, truncated = render(parse_diff(diff_text), max_chars)
    context = FileContext(path=path, lines=shown, rendered=rendered, truncated=truncated)
    context.valid_lines = {l.number for l in shown if l.number is not None}
    context.added_lines = {l.number for l in shown if l.kind == "+"}
    return context
