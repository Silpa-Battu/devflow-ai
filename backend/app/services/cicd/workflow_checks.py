"""Static checks on GitHub Actions workflow files: cheap, common pipeline optimizations."""
from __future__ import annotations

import re
from pathlib import Path
from typing import List

_OLD_ACTION = re.compile(r"uses:\s*(actions/(?:checkout|setup-java|setup-node|cache|upload-artifact)@v([123]))\b")


def check_workflows(repo: Path, workflow_paths: List[str], is_android: bool) -> List[dict]:
    suggestions: List[dict] = []
    for rel in workflow_paths:
        path = (repo / rel).resolve()
        if repo.resolve() not in path.parents:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")[:200_000]
        except OSError:
            continue

        def add(kind, title, detail, impact):
            suggestions.append({"kind": kind, "title": title, "detail": detail,
                                "evidence": rel, "impact": impact})

        uses_gradle = "gradlew" in text or "gradle" in text.lower()
        has_gradle_cache = ("cache: gradle" in text or "gradle/actions/setup-gradle" in text
                            or "gradle/gradle-build-action" in text or "actions/cache" in text)
        if is_android and uses_gradle and not has_gradle_cache:
            add("caching", "Gradle dependencies are not cached",
                "Every run downloads all dependencies again.",
                "Often saves several minutes per run: use gradle/actions/setup-gradle or cache: gradle in setup-java.")
        if "concurrency:" not in text:
            add("concurrency", "Outdated runs are not cancelled",
                "When you push again, the previous run for the same branch keeps running.",
                "Add a concurrency group with cancel-in-progress: true to save runner time.")
        if "timeout-minutes" not in text:
            add("timeouts", "No job timeout set",
                "A hung job can run for up to 6 hours before GitHub stops it.",
                "Add timeout-minutes to each job so failures surface quickly.")
        for match in _OLD_ACTION.finditer(text):
            add("maintenance", f"Old action version: {match.group(1)}",
                "Older major versions run on deprecated Node runtimes and may stop working.",
                "Upgrade to the current major version.")
        if re.search(r"^\s*on:\s*\[?\s*push\s*\]?\s*$", text, re.MULTILINE) and "paths" not in text:
            add("triggers", "Runs on every push to every branch",
                "Docs-only or unrelated changes still trigger the full pipeline.",
                "Limit branches or add paths / paths-ignore filters.")
    return suggestions
