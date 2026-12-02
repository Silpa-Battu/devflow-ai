from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class LogAnalysisRequest(BaseModel):
    log: str


class LogError(BaseModel):
    category: str
    title: str
    line_number: int
    line: str


class Hypothesis(BaseModel):
    category: str
    title: str
    likely_cause: str
    based_on: str
    next_steps: List[str]


class LogAnalysis(BaseModel):
    summary: str
    primary_category: Optional[str]
    failed_tasks: List[str]
    failed_tests: List[str]
    errors: List[LogError]
    category_counts: Dict[str, int]
    hypotheses: List[Hypothesis]
    lines_analyzed: int
    note: str


class FailedJob(BaseModel):
    name: str
    conclusion: Optional[str]
    failed_step: Optional[str]
    url: str
    analysis: Optional[LogAnalysis]
    log_error: Optional[str]


class WorkflowRun(BaseModel):
    name: str
    event: str
    status: str
    conclusion: Optional[str]
    attempt: int
    url: str
    duration_seconds: Optional[int]
    jobs_total: int
    failed_jobs: List[FailedJob]


class Suggestion(BaseModel):
    kind: str
    title: str
    detail: str
    evidence: str
    impact: str


class CIReport(BaseModel):
    repo_id: str
    head_commit: str
    status: str                    # passed | failed | running | no_runs | unavailable
    runs: List[WorkflowRun]
    optimizations: List[Suggestion]
    history: Optional[Dict[str, Any]]
    missing_information: List[str]
