"""Per-repository settings from a `.devflow.yml` file in the analysed repository.

    fail_on: blocked            # blocked | warnings | never
    ignore_paths:               # findings in these files are dropped (glob patterns)
      - "docs/**"
      - "**/test-fixtures/**"
    rules:                      # turn a rule off, or change its severity
      DEP-001: off
      TST-001: info
      MAN-007: high
    critical_paths:             # your team's sensitive code: raises the risk score
      - "app/src/main/java/com/acme/payments/**"

The file is read from the commit being analysed, so a pull request is judged by its own settings.
Invalid entries are ignored and reported as warnings; a broken file never breaks the analysis.
"""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.services.repositories.git import GitError, run_git

CONFIG_FILE = ".devflow.yml"
SEVERITIES = ("critical", "high", "medium", "low", "info")
FAIL_ON = ("blocked", "warnings", "never")
_RULE_ID = re.compile(r"^[A-Z]{3}-\d{3}$")
MAX_BYTES = 50_000


def empty_config() -> dict:
    return {"found": False, "fail_on": None, "ignore_paths": [], "rules": {}, "critical_paths": [], "warnings": []}


def parse_config(text: str) -> dict:
    import yaml

    cfg = empty_config()
    cfg["found"] = True
    warn = cfg["warnings"]
    try:
        raw = yaml.safe_load(text) if text.strip() else {}
    except yaml.YAMLError as exc:
        warn.append(f"{CONFIG_FILE} is not valid YAML and was ignored: {str(exc).splitlines()[0]}")
        return cfg
    if raw is None:
        return cfg
    if not isinstance(raw, dict):
        warn.append(f"{CONFIG_FILE} must be a mapping of settings; it was ignored.")
        return cfg

    for key in raw:
        if key not in ("fail_on", "ignore_paths", "rules", "critical_paths"):
            warn.append(f"Unknown setting '{key}' was ignored.")

    fail_on = raw.get("fail_on")
    if fail_on is not None:
        if str(fail_on) in FAIL_ON:
            cfg["fail_on"] = str(fail_on)
        else:
            warn.append(f"fail_on must be one of {', '.join(FAIL_ON)}; got '{fail_on}'.")

    for key in ("ignore_paths", "critical_paths"):
        value = raw.get(key) or []
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            warn.append(f"{key} must be a list of path patterns; it was ignored.")
            continue
        cfg[key] = [v.strip().lstrip("./") for v in value if v.strip()][:100]

    rules = raw.get("rules") or {}
    if not isinstance(rules, dict):
        warn.append("rules must map rule ids to off or a severity; it was ignored.")
        rules = {}
    for rule_id, setting in rules.items():
        rule_id = str(rule_id).strip().upper()
        # YAML reads a bare `off` as the boolean False.
        setting = "off" if setting is False else str(setting).strip().lower()
        if not _RULE_ID.match(rule_id):
            warn.append(f"'{rule_id}' is not a rule id (expected e.g. MAN-001).")
        elif setting != "off" and setting not in SEVERITIES:
            warn.append(f"{rule_id}: '{setting}' is not off or a severity ({', '.join(SEVERITIES)}).")
        else:
            cfg["rules"][rule_id] = setting
    return cfg


def load_config(repo: Path, ref: str) -> dict:
    """Read .devflow.yml as it is at `ref`. Missing file = defaults."""
    try:
        text = run_git(["show", f"{ref}:{CONFIG_FILE}"], cwd=repo)
    except GitError:
        return empty_config()
    if len(text) > MAX_BYTES:
        cfg = empty_config()
        cfg["found"] = True
        cfg["warnings"].append(f"{CONFIG_FILE} is larger than {MAX_BYTES // 1000} KB and was ignored.")
        return cfg
    return parse_config(text)


def path_matches(path: str, patterns: List[str]) -> bool:
    for pattern in patterns:
        if fnmatch.fnmatch(path, pattern):
            return True
        if pattern.endswith("/**") and (path == pattern[:-3] or path.startswith(pattern[:-2])):
            return True
        if pattern.startswith("**/") and fnmatch.fnmatch(path, pattern[3:]):
            return True
    return False


def apply_config(findings: List[dict], cfg: dict) -> Tuple[List[dict], Dict[str, int]]:
    """Drop ignored or disabled findings and apply severity overrides."""
    kept: List[dict] = []
    stats = {"ignored_by_path": 0, "disabled_by_rule": 0, "severity_changed": 0}
    for f in findings:
        if cfg["ignore_paths"] and path_matches(f["file_path"], cfg["ignore_paths"]):
            stats["ignored_by_path"] += 1
            continue
        setting = cfg["rules"].get(f.get("rule_id") or "")
        if setting == "off":
            stats["disabled_by_rule"] += 1
            continue
        if setting and setting != f["severity"]:
            f = {**f, "severity": setting, "limitations": f"{f['limitations']} Severity set by {CONFIG_FILE}."}
            stats["severity_changed"] += 1
        kept.append(f)
    return kept, stats


def summary(cfg: dict, stats: Optional[Dict[str, int]] = None) -> dict:
    return {
        "found": cfg["found"],
        "file": CONFIG_FILE,
        "fail_on": cfg["fail_on"],
        "rules_configured": len(cfg["rules"]),
        "ignore_paths": cfg["ignore_paths"],
        "critical_paths": cfg["critical_paths"],
        "warnings": cfg["warnings"],
        **(stats or {"ignored_by_path": 0, "disabled_by_rule": 0, "severity_changed": 0}),
    }


# ---------------------------------------------------------------- inline suppressions
# A developer can accept one specific finding in the code itself, like eslint-disable or noqa:
#     const val DEMO_KEY = "AIza..."   // devflow-ignore: SEC-001 public demo key, restricted to localhost
# The comment applies to the same line or the line directly below it. A reason is encouraged.
_IGNORE = re.compile(r"devflow-ignore\s*:\s*([A-Z]{3}-\d{3}(?:\s*,\s*[A-Z]{3}-\d{3})*)(.*)", re.IGNORECASE)


def _ignored_rules(line: str):
    m = _IGNORE.search(line)
    if not m:
        return set(), ""
    ids = {x.strip().upper() for x in m.group(1).split(",")}
    reason = m.group(2).strip(" -:#/*>") or ""
    return ids, reason


def apply_inline_suppressions(repo: Path, ref: str, findings: List[dict]) -> Tuple[List[dict], List[dict]]:
    """Returns (kept findings, suppressed list with file, line, rule and reason)."""
    cache: Dict[str, List[str]] = {}
    kept: List[dict] = []
    suppressed: List[dict] = []
    for f in findings:
        rule, path, line = f.get("rule_id"), f["file_path"], f.get("line_start") or 0
        if not rule or line < 1:
            kept.append(f)
            continue
        if path not in cache:
            try:
                cache[path] = run_git(["show", f"{ref}:{path}"], cwd=repo).splitlines()
            except GitError:
                cache[path] = []
        lines = cache[path]
        candidates = [lines[i] for i in (line - 1, line - 2) if 0 <= i < len(lines)]
        hit = None
        for text in candidates:
            ids, reason = _ignored_rules(text)
            if rule in ids:
                hit = reason
                break
        if hit is None:
            kept.append(f)
        else:
            suppressed.append({"rule_id": rule, "file_path": path, "line": line, "reason": hit or "(no reason given)"})
    return kept, suppressed
