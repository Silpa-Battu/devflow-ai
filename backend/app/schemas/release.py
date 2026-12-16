from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from app.schemas.review import Finding
from app.schemas.risk import RiskAssessment


class AssessmentRequest(BaseModel):
    base: str = "HEAD~1"
    head: str = "HEAD"
    pr_number: Optional[int] = None     # if set, base/head come from the imported PR
    review_id: Optional[str] = None     # completed AI review to include
    include_ci: bool = True


class DecisionRequest(BaseModel):
    decision: str                       # approve | reject
    reviewer: str
    note: str = ""
    token: str = ""                     # required only when the server sets DECISION_TOKEN


class Check(BaseModel):
    check: str
    result: str
    detail: str


class Decision(BaseModel):
    required: bool
    decision: Optional[str]
    reviewer: Optional[str]
    note: Optional[str]
    decided_at: Optional[str]
    overrode_recommendation: bool


class ReleaseAssessment(BaseModel):
    id: str
    created_at: str
    repo_id: str
    pr_number: Optional[int]
    base_commit: str
    head_commit: str
    review_id: Optional[str]
    status: str
    recommendation: str
    blockers: List[str]
    missing_evidence: List[str]
    warnings: List[str]
    checks: List[Check]
    findings: List[Finding]
    risk: RiskAssessment
    ci_status: str
    ci_summary: List[str]
    ci: Optional[Dict[str, Any]] = None     # full CI report (failed steps, log evidence, optimizations)
    duration_seconds: Optional[float] = None
    config: Optional[Dict[str, Any]] = None  # .devflow.yml summary
    policy: Dict[str, Any]
    decision: Decision
