"""Print GitHub workflow annotations, so findings appear on the exact lines in the PR's "Files changed" tab.

    python -m app.github_annotations report.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

LEVEL = {"critical": "error", "high": "error", "medium": "warning", "low": "notice", "info": "notice"}
MAX_ANNOTATIONS = 30


def _data(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _prop(text: str) -> str:
    return _data(text).replace(":", "%3A").replace(",", "%2C")


def annotations(report: dict) -> list:
    out = []
    for f in report.get("findings", [])[:MAX_ANNOTATIONS]:
        source = "rule" if f.get("source") == "rule" else "AI hypothesis"
        title = f"DevFlow {f.get('rule_id') or 'AI'} ({f['severity']}): {f['title']}"
        message = f"{f['description']} Recommendation: {f['recommendation']} [{source}]"
        out.append(f"::{LEVEL.get(f['severity'], 'notice')} file={_prop(f['file_path'])},"
                   f"line={int(f.get('line_start') or 1)},endLine={int(f.get('line_end') or f.get('line_start') or 1)},"
                   f"title={_prop(title)}::{_data(message)}")
    return out


if __name__ == "__main__":
    report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    for line in annotations(report):
        print(line)
