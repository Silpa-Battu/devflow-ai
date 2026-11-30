"""Look at a repository's files and work out what kind of project it is.

Only reads file names and a few small build files. Never runs anything.
"""
from __future__ import annotations

import os
from collections import Counter
from pathlib import Path
from typing import List

SKIP_DIRS = {".git", "build", ".gradle", ".idea", ".cxx", "node_modules", "Pods",
             ".dart_tool", "DerivedData", "vendor", ".venv", "venv", "__pycache__"}

LANGUAGES = {
    ".kt": "Kotlin", ".kts": "Kotlin", ".java": "Java",
    ".swift": "Swift", ".m": "Objective-C", ".mm": "Objective-C",
    ".dart": "Dart",
    ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".py": "Python", ".c": "C/C++", ".cpp": "C/C++", ".h": "C/C++",
    ".gradle": "Groovy",
}

BUILD_FILE_NAMES = {
    "settings.gradle", "settings.gradle.kts", "build.gradle", "build.gradle.kts",
    "gradle.properties", "libs.versions.toml", "gradle-wrapper.properties",
    "Podfile", "Package.swift", "Cartfile", "pubspec.yaml", "package.json",
}

TEST_DIRS = {"test", "tests", "androidtest", "testdebug", "uitests", "__tests__", "integration_test"}

MAX_FILES = 50_000
MAX_BUILD_FILE_BYTES = 200_000


def is_test_path(rel_path: str) -> bool:
    parts = rel_path.split("/")
    if any(p.lower() in TEST_DIRS for p in parts[:-1]):
        return True
    name = parts[-1]
    stem = name.rsplit(".", 1)[0]
    lower = name.lower()
    return (
        stem.endswith(("Test", "Tests", "Spec"))        # LoginTest.kt, LoginTests.swift
        or lower.startswith("test_")                     # test_login.py
        or stem.lower().endswith("_test")                # login_test.dart
        or ".test." in lower or ".spec." in lower        # login.test.ts
    )


def _read_small(path: Path) -> str:
    try:
        if path.stat().st_size > MAX_BUILD_FILE_BYTES:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def detect_project(root: Path) -> dict:
    root = Path(root)
    languages: Counter = Counter()
    build_files: List[str] = []
    manifests: List[str] = []
    workflows: List[str] = []
    has_xcodeproj = False
    file_count = 0
    test_file_count = 0
    truncated = False

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        if any(d.endswith(".xcodeproj") for d in dirnames):
            has_xcodeproj = True
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        rel_dir = Path(dirpath).relative_to(root)
        for filename in sorted(filenames):
            file_count += 1
            if file_count > MAX_FILES:
                truncated = True
                break
            rel = (rel_dir / filename).as_posix()
            ext = Path(filename).suffix.lower()
            if ext in LANGUAGES:
                languages[LANGUAGES[ext]] += 1
            if filename in BUILD_FILE_NAMES:
                build_files.append(rel)
            if filename == "AndroidManifest.xml":
                manifests.append(rel)
            if rel.startswith(".github/workflows/") and ext in (".yml", ".yaml"):
                workflows.append(rel)
            if is_test_path(rel):
                test_file_count += 1
        if truncated:
            break

    def contents(name_endings) -> str:
        return "\n".join(_read_small(root / f) for f in build_files if f.endswith(name_endings))

    gradle = contents((".gradle", ".gradle.kts", "libs.versions.toml"))
    pubspec = contents(("pubspec.yaml",))
    package_json = contents(("package.json",))

    platforms: List[str] = []
    if pubspec and "flutter" in pubspec:
        platforms.append("Flutter")
    if '"react-native"' in package_json:
        platforms.append("React Native")
    if manifests or "com.android" in gradle:
        platforms.append("Android")
    if has_xcodeproj or any(f.endswith("Podfile") for f in build_files):
        platforms.append("iOS")

    return {
        "platforms": platforms,
        "is_mobile": bool(platforms),
        "languages": dict(languages.most_common()),
        "build_files": build_files,
        "android_manifests": manifests,
        "ci_workflows": workflows,
        "file_count": min(file_count, MAX_FILES),
        "test_file_count": test_file_count,
        "truncated": truncated,
    }
