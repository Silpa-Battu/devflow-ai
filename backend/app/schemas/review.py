"""Shapes of the data the code review API sends and receives."""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class ReviewRequest(BaseModel):
    base: str = "HEAD~1"
    head: str = "HEAD"
    max_files: Optional[int] = None     # default comes from settings


class Finding(BaseModel):
    id: str
    category: str
    severity: str
    title: str
    description: str
    file_path: str
    line_start: int
    line_end: int
    evidence: str
    recommendation: str
    confidence: str
    limitations: str
    source: str                 # "rule" = confirmed check, "llm" = AI hypothesis
    rule_id: Optional[str] = None


class ReviewedFile(BaseModel):
    path: str
    status: str
    findings: int
    rejected: List[str]
    truncated: bool
    summary: str
    error: Optional[str]
    seconds: float


class SkippedFile(BaseModel):
    path: str
    reason: str


class ReviewResult(BaseModel):
    model: str
    base: str
    head: str
    base_commit: str
    head_commit: str
    files_changed: int
    files_reviewed: List[ReviewedFile]
    skipped_files: List[SkippedFile]
    findings: List[Finding]
    rule_findings: int = 0
    ai_findings: int = 0
    severity_counts: Dict[str, int]
    overall_risk: str
    missing_context: List[str]
    limitations: List[str]


class ReviewProgress(BaseModel):
    done: int
    total: int
    current_file: Optional[str]


class ReviewJob(BaseModel):
    id: str
    repo_id: str
    base: str
    head: str
    status: str          # queued | running | completed | failed | interrupted
    created_at: str
    started_at: Optional[str]
    finished_at: Optional[str]
    progress: ReviewProgress
    error: Optional[str]
    result: Optional[ReviewResult]


class RuleCheckResult(BaseModel):
    base_commit: str
    head_commit: str
    files_scanned: List[str]
    findings: List[Finding]
    severity_counts: Dict[str, int]
    config: Optional[Dict[str, Any]] = None
