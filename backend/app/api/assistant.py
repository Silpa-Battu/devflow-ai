"""Explainable AI assistant: paste an error or ask about a finding, get facts now and an AI explanation soon."""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.repositories import _data_dir, _repo_folder
from app.api.reviews import get_provider
from app.core.config import get_settings
from app.core.rate_limit import rate_limited
from app.services.assistant.explainer import MAX_INPUT_CHARS, explain, gather_facts, quick_explanation
from app.services.review.jobs import JobNotFound, ReviewJobStore

router = APIRouter(prefix="/assistant", tags=["assistant"])
jobs = ReviewJobStore(folder_name="assistant")


class ExplainRequest(BaseModel):
    error_text: str = ""                     # an error message, stack trace or CI log
    question: str = ""                       # what the developer wants to know
    repo_id: Optional[str] = None            # imported repository to read code from
    finding: Optional[Dict[str, Any]] = None  # a DevFlow finding to explain
    use_ai: bool = True


@router.post("/explain", dependencies=[Depends(rate_limited)])
def start_explanation(request: ExplainRequest) -> dict:
    """Returns verified facts and an instant explanation right away, plus a job id for the AI explanation."""
    if not (request.error_text.strip() or request.question.strip() or request.finding):
        raise HTTPException(status_code=400, detail="Paste an error, ask a question, or pick a finding.")
    if len(request.error_text) > MAX_INPUT_CHARS:
        raise HTTPException(status_code=413, detail="Error text is too long; paste the last part of the log.")
    repo = _repo_folder(request.repo_id) if request.repo_id else None
    facts = gather_facts(request.error_text, request.question, repo, request.finding)

    job_id = None
    if request.use_ai and get_settings().ai_enabled:
        provider = get_provider()
        job = jobs.create(_data_dir(), request.repo_id or "", "", "")
        jobs.submit(_data_dir(), job["id"], lambda progress: explain(facts, provider))
        job_id = job["id"]
    return {"facts": facts, "quick": quick_explanation(facts), "job_id": job_id}


@router.get("/jobs/{job_id}")
def get_explanation(job_id: str) -> dict:
    try:
        return jobs.get(_data_dir(), job_id)
    except JobNotFound:
        raise HTTPException(status_code=404, detail="Explanation not found.")
