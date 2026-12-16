"""DevFlow AI command line: analyse the changes in a local Git repository.

Examples (from the backend folder):
    python -m app.cli check --repo C:\\code\\my-android-app
    python -m app.cli check --repo . --base origin/main --ai
    python -m app.cli check --repo . --ci-log build.log --format json

Exit codes: 0 = OK, 1 = failed the --fail-on threshold, 2 = usage or Git error.
Nothing in the analysed repository is ever executed; only `git` reads it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from app.services.cicd.log_analyzer import analyze_log
from app.services.release.policy import decide
from app.services.release.report import pr_comment_markdown
from app.services.repositories.changes import InvalidReference, _check_ref, get_changes
from app.services.repositories.git import GitError, run_git
from app.services.risk.analyzer import analyze_risk
from app.services.rules.mobile_rules import run_rules

SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"]


def _say(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def resolve_base(repo: Path, base: Optional[str], head: str) -> str:
    """Pick the commit to compare against: what GitHub's PR "Files changed" tab would use."""
    candidates: List[str] = []
    if base:
        candidates.append(base)
    else:
        target = os.environ.get("GITHUB_BASE_REF")          # set by GitHub Actions on pull requests
        if target:
            candidates.append(f"origin/{target}")
        candidates += ["origin/main", "origin/master", "main", "master"]
    for ref in candidates:
        try:
            _check_ref(ref)
            merge_base = run_git(["merge-base", ref, head], cwd=repo).strip()
            if merge_base and merge_base != run_git(["rev-parse", head], cwd=repo).strip():
                return merge_base
        except (GitError, InvalidReference):
            continue
    return "HEAD~1"                                          # fallback: the latest commit only


def run_check(repo: Path, base: Optional[str], head: str, ai: bool, max_files: int,
              ci_logs: List[Path]) -> dict:
    repo = repo.resolve()
    try:
        run_git(["rev-parse", "--git-dir"], cwd=repo)
    except GitError:
        raise GitError(f"{repo} is not a Git repository")

    base_ref = resolve_base(repo, base, head)
    changeset = get_changes(repo, base_ref, head)
    _say(f"DevFlow AI: {changeset['files_changed']} files changed "
         f"({changeset['base_commit'][:7]}..{changeset['head_commit'][:7]})")

    rules_result = run_rules(repo, base_ref, head)
    findings = rules_result["findings"]
    cfg = rules_result["config"]
    if cfg["found"]:
        _say(f"  using .devflow.yml ({cfg['rules_configured']} rule settings, "
             f"{cfg['ignored_by_path'] + cfg['disabled_by_rule']} findings suppressed)")
    for w in cfg["warnings"]:
        _say(f"  warning: {w}")
    for s in cfg.get("inline_suppressions", []):
        _say(f"  accepted in code: {s['rule_id']} at {s['file_path']}:{s['line']} ({s['reason']})")
    _say(f"  mobile rules: {len(findings)} finding(s)")

    review_info = None
    if ai:
        from app.core.config import get_settings
        from app.llm.ollama_provider import OllamaProvider
        from app.services.review.reviewer import run_review

        s = get_settings()
        provider = OllamaProvider(s.ollama_base_url, s.ollama_model, s.llm_timeout_seconds,
                                  s.llm_temperature, s.llm_num_ctx, s.llm_max_output_tokens)
        _say(f"  AI review with {provider.name} (this can take minutes on a CPU)...")
        review = run_review(repo, base_ref, head, provider, max_files=max_files,
                            max_chars=s.llm_max_context_chars,
                            progress=lambda d, t, f: f and _say(f"    reviewing {f} ({d + 1}/{t})"))
        from app.services.config import path_matches
        llm = [f for f in review["findings"] if f["source"] == "llm"
               and not path_matches(f["file_path"], cfg["ignore_paths"])]
        findings += llm
        review_info = {"model": review["model"], "files_reviewed": review["files_reviewed"],
                       "missing_context": review["missing_context"]}
        _say(f"  AI review: {len(llm)} finding(s)")

    ci_analyses = []
    for log in ci_logs:
        result = analyze_log(log.read_text(encoding="utf-8", errors="replace"))
        ci_analyses.append({"file": log.name, **result})

    rank = {s: i for i, s in enumerate(SEVERITY_ORDER)}
    findings.sort(key=lambda f: (rank[f["severity"]], f["file_path"], f["line_start"]))
    for n, f in enumerate(findings, start=1):
        f["id"] = f"D{n:03d}"

    risk = analyze_risk(changeset, findings, ai_review_included=ai,
                        critical_paths=rules_result["critical_paths"])
    decision = decide(findings, risk, None, review_included=ai,
                      policy={"evaluate_ci": False, "require_ci_results": False,
                              "warn_without_ai_review": False})
    return {
        "tool": "DevFlow AI",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo": repo.name,
        "base_commit": changeset["base_commit"],
        "head_commit": changeset["head_commit"],
        "files_changed": changeset["files_changed"],
        "lines_added": changeset["lines_added"],
        "lines_deleted": changeset["lines_deleted"],
        **decision,
        "findings": findings,
        "risk": risk,
        "ai_review": review_info,
        "config": cfg,
        "ci_logs": ci_analyses,
    }


def to_text(r: dict) -> str:
    lines = [f"\n{r['recommendation']}", ""]
    for c in r["checks"]:
        lines.append(f"  [{c['result']:^8}] {c['check']}: {c['detail']}")
    lines.append(f"\n  Risk: {r['risk']['level']} (score {r['risk']['score']}). {r['risk']['impact']['summary']}")
    for f in r["findings"]:
        tag = "rule" if f["source"] == "rule" else "AI"
        lines.append(f"  {f['severity']:>8} [{tag}] {f['title']}  ({f['file_path']}:{f['line_start']})")
    for log in r["ci_logs"]:
        lines.append(f"\n  CI log {log['file']}: {log['summary']}")
    return "\n".join(lines) + "\n"


def _user_path(p: Path) -> Path:
    """Relative paths are relative to where the user ran `devflow` (set by devflow.bat)."""
    return p if p.is_absolute() else Path(os.environ.get("DEVFLOW_CWD", ".")) / p


def run_explain(args) -> int:
    from app.services.assistant.explainer import explain, gather_facts

    text = ""
    if args.log:
        text = _user_path(args.log).read_text(encoding="utf-8", errors="replace")
    elif not sys.stdin.isatty() and not args.question:
        text = sys.stdin.read()                       # e.g.  gradlew build 2>&1 | devflow explain
    question = " ".join(args.question)
    repo = _user_path(Path(args.repo))
    facts = gather_facts(text, question, repo if (repo / ".git").exists() else None)

    provider = None
    if not args.no_ai:
        from app.core.config import get_settings
        from app.llm.ollama_provider import OllamaProvider
        s = get_settings()
        provider = OllamaProvider(s.ollama_base_url, s.ollama_model, s.llm_timeout_seconds,
                                  s.llm_temperature, s.llm_num_ctx, s.llm_max_output_tokens)
        _say(f"Asking {provider.name} (this can take a few minutes on a CPU)...")
    result = explain(facts, provider)

    out = ["", "FACTS (verified by DevFlow)"]
    if facts["log"]:
        out.append(f"  {facts['log']['summary']}")
        out += [f"  log line {e['line_number']}: {e['line']}" for e in facts["log"]["errors"][:5]]
    for c in facts["code"]:
        out += [f"  {c['path']}:{c['line']}", c["code"]]
    if not facts["has_facts"]:
        out.append("  none found; the explanation below is general advice.")
    label = "AI EXPLANATION (hypotheses: check against the facts)" if result["source"] == "ai" else "EXPLANATION"
    out += ["", label, f"  {result['summary']}", f"  {result['what_happened']}"]
    if result.get("ai_error"):
        out.append(f"  (AI unavailable: {result['ai_error']})")
    for c in result["root_causes"]:
        mark = "" if c["grounded"] else "  [not backed by a fact]"
        out.append(f"  - cause ({c['confidence']}): {c['cause']}  <- {c['based_on']}{mark}")
    for i, s_ in enumerate(result["fix_steps"], start=1):
        out.append(f"  {i}. {s_['step']}" + (f": {s_['detail']}" if s_["detail"] else ""))
        if s_.get("code"):
            out += ["       " + line for line in s_["code"].splitlines()]
    for key, title in (("verify", "Verify"), ("prevent", "Prevent"), ("missing_information", "Missing")):
        if result.get(key):
            out.append(f"  {title}: {result[key]}")
    print("\n".join(out))
    return 0


def should_fail(status: str, fail_on: str) -> bool:
    if fail_on == "never":
        return False
    if fail_on == "warnings":
        return status != "ready"
    return status == "blocked"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="devflow", description="DevFlow AI: release risk for mobile code changes")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="analyse the changes in a local Git repository")
    check.add_argument("--repo", default=".", help="path to the Git repository (default: current folder)")
    check.add_argument("--base", help="compare against this ref (default: merge base with origin/main)")
    check.add_argument("--head", default="HEAD", help="ref to analyse (default: HEAD)")
    check.add_argument("--ai", action="store_true", help="also run the AI code review with Ollama")
    check.add_argument("--max-files", type=int, default=3, help="files for the AI to review (default 3)")
    check.add_argument("--ci-log", action="append", default=[], type=Path, help="CI log file to analyse")
    check.add_argument("--format", choices=["text", "markdown", "json"], default="text")
    check.add_argument("--output", type=Path, help="write the report to this file")
    check.add_argument("--json", dest="json_path", type=Path, help="also write the JSON report here")
    check.add_argument("--fail-on", choices=["blocked", "warnings", "never"], default=None,
                       help="when to exit with code 1 (default: fail_on in .devflow.yml, else blocked)")
    explain_p = sub.add_parser("explain", help="explain an error and how to fix it")
    explain_p.add_argument("question", nargs="*", help="what you want to know (optional)")
    explain_p.add_argument("--log", type=Path, help="file with the error output or CI log")
    explain_p.add_argument("--repo", default=".", help="repository to read code from (default: current folder)")
    explain_p.add_argument("--no-ai", action="store_true", help="only DevFlow's instant explanation")
    args = parser.parse_args(argv)

    if args.command == "explain":
        return run_explain(args)

    try:
        _check_ref(args.head)
        report = run_check(_user_path(Path(args.repo)), args.base, args.head, args.ai, max(1, args.max_files),
                           [_user_path(p) for p in args.ci_log])
    except (GitError, InvalidReference) as exc:
        _say(f"error: {exc}")
        return 2

    fail_on = args.fail_on or report["config"].get("fail_on") or "blocked"
    report["fail_on"] = fail_on
    report["should_fail"] = should_fail(report["status"], fail_on)
    rendered = {"json": lambda: json.dumps(report, indent=2), "markdown": lambda: pr_comment_markdown(report),
                "text": lambda: to_text(report)}[args.format]()
    if args.output:
        args.output = _user_path(args.output)
        args.output.write_text(rendered, encoding="utf-8")
        _say(f"  report written to {args.output}")
    else:
        sys.stdout.write(rendered if rendered.endswith("\n") else rendered + "\n")
    if args.json_path:
        _user_path(args.json_path).write_text(json.dumps(report, indent=2), encoding="utf-8")

    failed = report["should_fail"]
    _say(f"DevFlow AI: {report['status']}" + (f" (failing because fail_on={fail_on})" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
