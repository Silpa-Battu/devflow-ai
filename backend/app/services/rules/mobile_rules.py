"""Deterministic mobile release checks. No AI involved, so results are instant and confirmed.

Each rule looks at the lines added or removed in a diff and produces findings in the same
shape as AI findings, but with source="rule" and confidence="high".
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Dict, List, Optional

from app.services.repositories.changes import get_changes
from app.services.repositories.git import run_git
from app.services.review.diff_context import _HUNK, DiffLine, context_from_diff, split_diff_by_file
from app.services.review.redact import REDACTED, redact

# Android "dangerous" and high-scrutiny permissions (Play Store reviews these closely).
HIGH_RISK_PERMISSIONS = {
    "ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION", "ACCESS_BACKGROUND_LOCATION",
    "CAMERA", "RECORD_AUDIO", "READ_CONTACTS", "WRITE_CONTACTS", "GET_ACCOUNTS",
    "READ_SMS", "SEND_SMS", "RECEIVE_SMS", "READ_CALL_LOG", "WRITE_CALL_LOG", "CALL_PHONE",
    "READ_PHONE_STATE", "READ_PHONE_NUMBERS", "BODY_SENSORS", "ACTIVITY_RECOGNITION",
    "READ_EXTERNAL_STORAGE", "WRITE_EXTERNAL_STORAGE", "MANAGE_EXTERNAL_STORAGE",
    "READ_MEDIA_IMAGES", "READ_MEDIA_VIDEO", "READ_MEDIA_AUDIO", "SYSTEM_ALERT_WINDOW",
    "REQUEST_INSTALL_PACKAGES", "QUERY_ALL_PACKAGES", "READ_CALENDAR", "WRITE_CALENDAR",
}

_PERMISSION = re.compile(r'<uses-permission[^>]*android:name="(?:android\.permission\.)?([A-Za-z0-9_.]+)"')
_EXPORTED_TRUE = re.compile(r'android:exported\s*=\s*"true"')
_DEBUGGABLE_XML = re.compile(r'android:debuggable\s*=\s*"true"')
_CLEARTEXT = re.compile(r'android:usesCleartextTraffic\s*=\s*"true"')
_ALLOW_BACKUP = re.compile(r'android:allowBackup\s*=\s*"true"')
_SDK = re.compile(r'\b(minSdk|targetSdk|compileSdk)(?:Version)?\s*[=(]?\s*(\d+)')
_VERSION_CODE = re.compile(r'\bversionCode\s*[=(]?\s*(\d+)')
_VERSION_NAME = re.compile(r'\bversionName\s*[=(]?\s*"([^"]+)"')
_DEBUGGABLE_GRADLE = re.compile(r'\b(?:isDebuggable|debuggable)\s*[=(]?\s*true\b')
_MINIFY_OFF = re.compile(r'\b(?:isMinifyEnabled|minifyEnabled)\s*[=(]?\s*false\b')
_TOML_VERSION = re.compile(r'^\s*([A-Za-z0-9_.-]+)\s*=\s*"([^"]+)"\s*$')
_GRADLE_DEP = re.compile(r'["\']([A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+):([^"\'$]+)["\']')
_PRERELEASE = re.compile(r'(?i)(alpha|beta|rc\d*|snapshot|dev|preview)')

# Secret detection is stricter than redaction: a value must be a quoted literal (or a known
# token format), so normal code like `val passwordField = binding.passwordInput` is not flagged.
_SECRET_DETECTORS = [
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    re.compile(r"\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{36}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"""(?i)(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret)[A-Za-z0-9_]*["']?\s*[:=]\s*["'][^"'\s]{8,}["']"""),
]


def _finding(rule_id, category, severity, title, description, recommendation,
             path, line, evidence, limitations="Detected from the diff by a fixed rule.") -> dict:
    return {
        "rule_id": rule_id,
        "category": category,
        "severity": severity,
        "title": title,
        "description": description,
        "file_path": path,
        "line_start": line,
        "line_end": line,
        "evidence": redact(evidence),
        "recommendation": recommendation,
        "confidence": "high",
        "limitations": limitations,
        "source": "rule",
    }


def _nearest_number(lines: List[DiffLine], index: int) -> Optional[int]:
    """Removed lines have no number in the new file; use the closest line that does."""
    for i in range(index, len(lines)):
        if lines[i].number is not None:
            return lines[i].number
    for i in range(index, -1, -1):
        if lines[i].number is not None:
            return lines[i].number
    return None


def check_manifest(path: str, lines: List[DiffLine]) -> List[dict]:
    out: List[dict] = []
    for i, line in enumerate(lines):
        if line.kind not in "+-" or line.kind == "@@":
            continue
        number = line.number if line.kind == "+" else _nearest_number(lines, i)
        if number is None:
            continue
        perm = _PERMISSION.search(line.text)
        if perm:
            name = perm.group(1).split(".")[-1]
            if line.kind == "+" and name in HIGH_RISK_PERMISSIONS:
                out.append(_finding(
                    "MAN-001", "security", "high", f"Sensitive permission added: {name}",
                    f"The app now requests {name}. Users see a permission prompt, and Google Play "
                    "reviews apps that use it more strictly.",
                    "Confirm the feature needs it, request it at runtime only when used, and update "
                    "the Play Console data-safety form.", path, number, line.text))
            elif line.kind == "+":
                out.append(_finding(
                    "MAN-002", "security", "info", f"Permission added: {name}",
                    f"The app now declares {name}.", "Check that the new permission is expected.",
                    path, number, line.text))
            else:
                out.append(_finding(
                    "MAN-003", "logic", "low", f"Permission removed: {name}",
                    f"{name} was removed. Features that relied on it will stop working.",
                    "Make sure no remaining code path needs this permission.",
                    path, number, line.text))
        if line.kind != "+":
            continue
        if _DEBUGGABLE_XML.search(line.text):
            out.append(_finding(
                "MAN-004", "security", "critical", "App marked debuggable in manifest",
                "A debuggable release build lets anyone attach a debugger and inspect app data.",
                "Remove android:debuggable; let the build type control it.", path, number, line.text))
        if _CLEARTEXT.search(line.text):
            out.append(_finding(
                "MAN-005", "security", "high", "Cleartext (HTTP) traffic enabled",
                "Unencrypted network traffic can be read or changed by anyone on the same network.",
                "Use HTTPS, or allow cleartext only for specific domains via a network security config.",
                path, number, line.text))
        if _EXPORTED_TRUE.search(line.text):
            out.append(_finding(
                "MAN-006", "security", "medium", "Component exported to other apps",
                "An exported activity, service or receiver can be started by any app on the device.",
                "Export only if other apps must use it, and protect it with a permission or input checks.",
                path, number, line.text))
        if _ALLOW_BACKUP.search(line.text):
            out.append(_finding(
                "MAN-007", "security", "low", "App data backup enabled",
                "allowBackup=true lets app data be copied off the device through backups.",
                "Disable backup or exclude sensitive files with backup rules.", path, number, line.text))
    return out


def _pairs(lines: List[DiffLine], pattern: re.Pattern):
    """Values matched by `pattern` on removed lines vs. added lines, keyed by group 1."""
    old: Dict[str, str] = {}
    new: Dict[str, tuple] = {}
    for line in lines:
        m = pattern.search(line.text)
        if not m or line.kind not in "+-":
            continue
        key = m.group(1)
        value = m.group(2) if m.lastindex and m.lastindex >= 2 else m.group(1)
        if line.kind == "-":
            old[key] = value
        else:
            new[key] = (value, line)
    return old, new


def _version_tuple(v: str):
    return tuple(int(p) for p in re.findall(r"\d+", v)[:4])


def check_gradle(path: str, lines: List[DiffLine]) -> List[dict]:
    out: List[dict] = []

    old_sdk, new_sdk = _pairs(lines, _SDK)
    for key, (value, line) in new_sdk.items():
        before = old_sdk.get(key)
        if before is None or before == value:
            continue
        if key == "minSdk" and int(value) > int(before):
            out.append(_finding(
                "GRD-001", "logic", "high", f"minSdk raised from {before} to {value}",
                f"Devices below Android API {value} can no longer install or update the app.",
                "Check how many active users are on older Android versions before releasing.",
                path, line.number, line.text))
        else:
            out.append(_finding(
                "GRD-002", "logic", "medium", f"{key} changed from {before} to {value}",
                f"Changing {key} can change app behaviour (permissions, background limits, APIs).",
                "Run the full test suite and check the Android behaviour-change notes for this level.",
                path, line.number, line.text))

    for line in lines:
        if line.kind != "+":
            continue
        code = _VERSION_CODE.search(line.text)
        if code:
            out.append(_finding(
                "GRD-003", "maintainability", "info", f"versionCode set to {code.group(1)}",
                "The app's version code changed, which is required for every store release.",
                "No action needed if this is a planned release.", path, line.number, line.text))
        name = _VERSION_NAME.search(line.text)
        if name:
            out.append(_finding(
                "GRD-004", "maintainability", "info", f"versionName set to {name.group(1)}",
                "The user-visible version changed.", "Make sure release notes match this version.",
                path, line.number, line.text))
        if _DEBUGGABLE_GRADLE.search(line.text):
            out.append(_finding(
                "GRD-005", "security", "high", "Build type made debuggable",
                "If this applies to the release build, anyone can attach a debugger to the app.",
                "Keep debuggable only in the debug build type.", path, line.number, line.text))
        if _MINIFY_OFF.search(line.text):
            out.append(_finding(
                "GRD-006", "security", "medium", "Code shrinking/obfuscation turned off",
                "With minification off, release builds are larger and easier to reverse-engineer.",
                "Keep isMinifyEnabled = true for release builds.", path, line.number, line.text))

    out.extend(_dependency_changes(path, lines))
    return out


def _dependency_changes(path: str, lines: List[DiffLine]) -> List[dict]:
    out: List[dict] = []
    pattern = _TOML_VERSION if path.endswith(".toml") else _GRADLE_DEP
    old, new = _pairs(lines, pattern)
    for key, (value, line) in new.items():
        before = old.get(key)
        if before == value:
            continue
        if before is None:
            if pattern is _GRADLE_DEP:
                out.append(_finding(
                    "DEP-001", "maintainability", "info", f"New dependency: {key}:{value}",
                    "A new library was added to the app.",
                    "Check its license, size and maintenance status.", path, line.number, line.text))
            continue
        severity, title = "low", f"{key} updated {before} → {value}"
        description = "A library version changed, which can change behaviour or break the build."
        old_v, new_v = _version_tuple(before), _version_tuple(value)
        if new_v < old_v:
            severity, title = "medium", f"{key} downgraded {before} → {value}"
            description = "A library was downgraded; fixes from the newer version are lost."
        elif old_v and new_v and new_v[0] > old_v[0]:
            severity, title = "medium", f"{key} major upgrade {before} → {value}"
            description = ("A major version upgrade usually contains breaking changes "
                           "(removed APIs, new build requirements).")
        if _PRERELEASE.search(value) and not _PRERELEASE.search(before):
            severity = "medium"
            description += " The new version is a pre-release (alpha/beta/rc)."
        out.append(_finding("DEP-002", "maintainability", severity, title, description,
                            "Read the library's release notes and run the full test suite.",
                            path, line.number, line.text))
    return out


def check_secrets(path: str, raw_lines: List[str], numbers: List[int]) -> List[dict]:
    """raw_lines are the UNREDACTED added lines; we compare them with their redacted form."""
    out: List[dict] = []
    for text, number in zip(raw_lines, numbers):
        if any(d.search(text) for d in _SECRET_DETECTORS):
            out.append(_finding(
                "SEC-001", "security", "critical", "Possible hardcoded secret",
                "A key, token or password appears to be written directly in the code. Anyone with "
                "the repository or the app file can extract it.",
                "Remove it, rotate (replace) the secret, and load it from secure config instead.",
                path, number, REDACTED, "Pattern-based; may occasionally flag a non-secret value."))
    return out


def _raw_added_lines(diff: str):
    """Added lines before redaction (needed to detect secrets), with their new line numbers."""
    texts, numbers, number = [], [], None
    for raw in diff.splitlines():
        m = _HUNK.match(raw)
        if m:
            number = int(m.group(1))
            continue
        if number is None:
            continue
        if raw.startswith("+"):
            texts.append(raw[1:])
            numbers.append(number)
            number += 1
        elif raw.startswith(" "):
            number += 1
    return texts, numbers


def run_rules(repo: Path, base: str = "HEAD~1", head: str = "HEAD") -> dict:
    changeset = get_changes(repo, base, head)
    findings: List[dict] = []
    scanned: List[str] = []

    # Two git calls for the whole change (not two per file): fast even for very large PRs.
    b, h = changeset["base_commit"], changeset["head_commit"]
    with_context = split_diff_by_file(run_git(["diff", "--unified=3", "--no-color", "-M", b, h], cwd=repo, timeout=120))
    added_only = split_diff_by_file(run_git(["diff", "--unified=0", "--no-color", "-M", b, h], cwd=repo, timeout=120))

    for f in changeset["files"]:
        path, name = f["path"], f["path"].rsplit("/", 1)[-1]
        if f["sensitive"]:
            findings.append(_finding(
                "SEC-002", "security", "critical", f"Secret file committed: {name}",
                "Files like this usually contain keys or signing credentials and should never be "
                "in the repository.",
                "Remove it from the repo and its history, rotate the credentials, and add it to .gitignore.",
                path, 1, "(file content not shown)", "Detected from the file name."))
            continue
        if f["binary"] or f["status"] == "deleted":
            continue

        checker: Optional[Callable] = None
        if name == "AndroidManifest.xml":
            checker = check_manifest
        elif name.endswith((".gradle", ".gradle.kts")) or name == "libs.versions.toml":
            checker = check_gradle
        is_code = f["category"] in ("source", "build", "manifest", "ci", "other")

        if checker or is_code:
            scanned.append(path)
        if checker:
            ctx = context_from_diff(path, with_context.get(path, ""), max_chars=200_000)
            findings.extend(checker(path, ctx.lines))
        if is_code:
            texts, numbers = _raw_added_lines(added_only.get(path, ""))
            findings.extend(check_secrets(path, texts, numbers))

    code_changed = [f for f in changeset["files"] if f["category"] == "source"]
    tests_changed = [f for f in changeset["files"] if f["category"] == "test"]
    if code_changed and not tests_changed:
        findings.append(_finding(
            "TST-001", "test_coverage", "low", "Code changed without test changes",
            f"{len(code_changed)} source file(s) changed but no test files were added or updated.",
            "Add or update tests for the changed behaviour.",
            code_changed[0]["path"], 1, "(applies to the whole change)",
            "Tests elsewhere may already cover this change."))

    return {
        "base_commit": changeset["base_commit"],
        "head_commit": changeset["head_commit"],
        "files_scanned": scanned,
        "findings": findings,
    }
