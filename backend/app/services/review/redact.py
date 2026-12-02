"""Hide secrets before any code is shown to the AI model or the dashboard."""
import re

REDACTED = "[REDACTED]"

_PATTERNS = [
    # -----BEGIN PRIVATE KEY----- ... -----END PRIVATE KEY-----
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.DOTALL),
     REDACTED),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), REDACTED),                    # AWS access key
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), REDACTED),              # Google / Firebase API key
    (re.compile(r"\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{36}\b"), REDACTED), # GitHub token
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), REDACTED),
    (re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}\b"), REDACTED),         # Slack token
    # password = "hunter22", apiKey: 'abc123...', SECRET_TOKEN=xyz...
    (re.compile(
        r"""(?i)\b([A-Za-z0-9_]*(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|private[_-]?key)[A-Za-z0-9_]*)"""
        r"""(\s*[:=]\s*)(["']?)([^\s"',;]{6,})(["']?)"""),
     r"\1\2\3" + REDACTED + r"\5"),
]


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
