from typing import Dict, List

from pydantic import BaseModel


class RiskFactor(BaseModel):
    factor: str
    points: int
    detail: str
    evidence: List[str]


class ImpactArea(BaseModel):
    area: str
    users_affected: str
    why: str
    advice: str
    files: List[str]


class Impact(BaseModel):
    summary: str
    areas: List[ImpactArea]


class RiskAssessment(BaseModel):
    repo_id: str
    base_commit: str
    head_commit: str
    review_id: str = ""
    level: str                      # low | medium | high | critical
    score: int
    factors: List[RiskFactor]
    impact: Impact
    rollout: List[str]
    finding_counts: Dict[str, int]
    confidence: str
    missing_information: List[str]
    method: str
