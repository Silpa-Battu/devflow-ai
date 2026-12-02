"""Read a CI/CD log and explain why it failed.

Two kinds of output, kept separate on purpose:
- errors: exact lines found in the log (confirmed facts, with line numbers)
- hypotheses: likely root causes and next steps (suggestions, not facts)
"""
from __future__ import annotations

import re
from typing import Dict, List

from app.services.review.redact import redact

MAX_LOG_CHARS = 2_000_000
_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s?")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_FAILED_TASK = re.compile(r"> Task (:[\w:.-]+) FAILED")
_FAILED_TEST = re.compile(r"^\s*([\w.$]+(?:Test|Tests|Spec)\w*)\s*>\s*(.+?)\s+FAILED\s*$")

# category, title, patterns, likely cause, troubleshooting steps
PATTERNS = [
    ("dependency_resolution", "Dependency could not be resolved",
     [r"Could not resolve (?:all )?(?:dependencies|files|artifacts)?", r"Could not find [\w.-]+:[\w.-]+:",
      r"Failed to resolve:", r"npm ERR! (?:404|code E404)", r"No matching distribution found",
      r"pod install.*(?:error|failed)|CocoaPods could not find compatible versions"],
     "A dependency version does not exist, a repository is missing from the build config, or "
     "the repository was unreachable.",
     ["Check the exact dependency coordinates and version in the error line.",
      "Make sure the repository (google(), mavenCentral(), private repo) is declared.",
      "If it is a private repository, check that its credentials are configured in CI."]),
    ("compilation", "Code does not compile",
     [r"^e: (?:file://)?\S+\.kts?:\d+", r"error: cannot find symbol", r"Compilation error",
      r"Execution failed for task ':[\w:-]*:compile\w*(?:Kotlin|JavaWithJavac)'", r"Unresolved reference",
      r"\berror: (?:expected|incompatible types|unreachable)", r"\.swift:\d+:\d+: error:"],
     "The code has a compile error, often from a renamed or removed function, a missing import, "
     "or a merge that combined incompatible changes.",
     ["Open the file and line from the first compile error; later errors are often caused by it.",
      "Build locally with the same command CI uses.",
      "Check recent API changes in libraries that were upgraded."]),
    ("test_failure", "Tests failed",
     [r"\d+ tests? completed, \d+ failed", r"There were failing tests", r"Execution failed for task ':[\w:-]*:test\w*'",
      r"AssertionError|AssertionFailedError|expected:<.*> but was:<", r"FAILURES!!!",
      r"Test Suites: \d+ failed"],
     "A change broke existing behaviour, or a test is flaky (passes and fails on the same code).",
     ["Run the failing test locally.",
      "If it passes locally, re-run CI once; if it then passes, mark it as a flaky-test candidate.",
      "Read the assertion message to see expected vs. actual values."]),
    ("lint", "Lint / static analysis failed",
     [r"Lint found \d+ errors?", r"Execution failed for task ':[\w:-]*:lint\w*'", r"ktlint.*(?:error|violations)",
      r"detekt.*(?:failed|issues)", r"Spotless.*violations"],
     "New code breaks a lint or formatting rule configured to fail the build.",
     ["Run the same lint task locally and open its HTML/XML report.",
      "Fix the issue, or update the baseline only if the rule does not apply."]),
    ("out_of_memory", "Build ran out of memory",
     [r"OutOfMemoryError", r"Java heap space", r"GC overhead limit exceeded", r"Gradle build daemon disappeared",
      r"Metaspace", r"exit code 137", r"Killed\s*$"],
     "The CI machine ran out of memory, common for large Android builds.",
     ["Raise org.gradle.jvmargs (e.g. -Xmx4g) in gradle.properties.",
      "Reduce parallel workers (org.gradle.workers.max) or use a larger runner."]),
    ("timeout", "Job timed out",
     [r"has exceeded the maximum execution time", r"The operation was canceled", r"timed out after \d+",
      r"Timeout waiting for"],
     "A step hung or the job is too slow for its time limit.",
     ["Find the last step that printed output before the timeout.",
      "Add caching, split slow jobs, or raise timeout-minutes if the job is legitimately long."]),
    ("signing", "App signing failed",
     [r"Keystore was tampered with", r"keystore password was incorrect", r"Failed to read key .* from store",
      r"jarsigner: (?:error|unable)", r"No signing certificate", r"Code Signing Error",
      r"provisioning profile"],
     "Signing credentials (keystore, password, certificate or profile) are missing or wrong in CI.",
     ["Check that signing secrets are set in the CI secrets store and decoded correctly.",
      "Never commit the keystore or passwords to the repository."]),
    ("sdk_setup", "Android SDK / toolchain setup problem",
     [r"You have not accepted the license agreements", r"Failed to find target with hash string",
      r"SDK location not found", r"Failed to install the following Android SDK packages",
      r"requires Java \d+", r"Unsupported class file major version", r"Minimum supported Gradle version",
      r"Android Gradle plugin requires Java"],
     "The CI machine is missing an SDK component, or uses an incompatible Java / Gradle version.",
     ["Check the Java version set up in the workflow (actions/setup-java).",
      "Install or accept the required Android SDK packages in the workflow.",
      "Compare with the versions required by the Android Gradle Plugin."]),
    ("network", "Network problem during the build",
     [r"Connection reset", r"Read timed out", r"Could not GET '", r"502 Bad Gateway|503 Service Unavailable",
      r"Temporary failure in name resolution", r"Could not HEAD '"],
     "A download failed temporarily (registry or network outage).",
     ["Re-run the job; if it passes, this was a temporary network issue.",
      "Enable dependency caching so fewer downloads are needed."]),
    ("ci_permissions", "CI permission or secret problem",
     [r"Resource not accessible by integration", r"Bad credentials", r"HttpError: Not Found",
      r"secret .* not (?:set|found)", r"Permission denied \(publickey\)"],
     "The workflow token or a secret lacks the permission it needs, or is not set.",
     ["Check the workflow's permissions: block and the repository secrets.",
      "Secrets are not available to pull requests from forks."]),
]
_COMPILED = [(c, t, [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in ps], cause, steps)
             for c, t, ps, cause, steps in PATTERNS]


def clean_lines(log: str) -> List[str]:
    log = log[-MAX_LOG_CHARS:]
    return [_ANSI.sub("", _TIMESTAMP.sub("", line)).rstrip() for line in log.splitlines()]


def analyze_log(log: str, max_errors: int = 15) -> dict:
    lines = clean_lines(log)
    errors: List[dict] = []
    seen_categories: Dict[str, int] = {}
    failed_tasks: List[str] = []
    failed_tests: List[str] = []

    for number, line in enumerate(lines, start=1):
        task = _FAILED_TASK.search(line)
        if task and task.group(1) not in failed_tasks:
            failed_tasks.append(task.group(1))
        test = _FAILED_TEST.match(line)
        if test:
            failed_tests.append(f"{test.group(1)} > {test.group(2)}")
        for category, title, patterns, _, _ in _COMPILED:
            if any(p.search(line) for p in patterns):
                seen_categories[category] = seen_categories.get(category, 0) + 1
                if len(errors) < max_errors:
                    errors.append({"category": category, "title": title, "line_number": number,
                                   "line": redact(line.strip())[:300]})
                break

    # Primary cause: the first category seen (later errors are often consequences).
    ordered = []
    for e in errors:
        if e["category"] not in ordered:
            ordered.append(e["category"])
    hypotheses = []
    for category in ordered[:3]:
        _, title, _, cause, steps = next(p for p in _COMPILED if p[0] == category)
        first = next(e for e in errors if e["category"] == category)
        hypotheses.append({"category": category, "title": title, "likely_cause": cause,
                           "based_on": f"log line {first['line_number']}: {first['line'][:160]}",
                           "next_steps": steps})

    screenshot_tests = [t for t in failed_tests if "screenshot" in t.lower()]
    if screenshot_tests:
        hypotheses.insert(0, {
            "category": "test_failure",
            "title": "Screenshot tests differ from their reference images",
            "likely_cause": "The UI changed (on purpose or by accident), so the rendered screens no longer "
                            "match the stored reference screenshots.",
            "based_on": f"{len(screenshot_tests)} failing screenshot test(s), e.g. {screenshot_tests[0]}",
            "next_steps": [
                "Open the screenshot diff images in the test report to see what changed.",
                "If the UI change is intended, re-record the reference screenshots and commit them "
                "(e.g. the project's record task, such as Roborazzi's recordRoborazzi...).",
                "If it is not intended, fix the UI regression before releasing.",
            ],
        })

    if errors:
        summary = f"{hypotheses[0]['title']} (first seen at line {errors[0]['line_number']})."
    elif failed_tasks:
        summary = f"Task {failed_tasks[0]} failed, but no known error pattern matched."
    else:
        summary = "No known failure pattern found in this log."

    return {
        "summary": summary,
        "primary_category": ordered[0] if ordered else None,
        "failed_tasks": failed_tasks[:10],
        "failed_tests": failed_tests[:20],
        "errors": errors,
        "category_counts": seen_categories,
        "hypotheses": hypotheses,
        "lines_analyzed": len(lines),
        "note": "Errors are exact log lines (confirmed). Hypotheses are suggestions, not facts.",
    }
