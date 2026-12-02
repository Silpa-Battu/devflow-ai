"""AI code review routes. Reviews run in the background; poll the job until it's done."""
from typing import List

from fastapi import APIRouter, HTTPException

from app.api.repositories import _data_dir, _repo_folder
from app.core.config import get_settings
from app.llm.base import LLMProvider
from app.llm.ollama_provider import OllamaProvider
from app.schemas.review import ReviewJob, ReviewRequest
from app.services.repositories import changes
from app.services.review.jobs import JobNotFound, ReviewJobStore
from app.services.review.reviewer import run_review

router = APIRouter(tags=["reviews"])
jobs = ReviewJobStore()


def get_provider() -> LLMProvider:
    s = get_settings()
    return OllamaProvider(
        base_url=s.ollama_base_url,
        model=s.ollama_model,
        timeout=s.llm_timeout_seconds,
        temperature=s.llm_temperature,
        num_ctx=s.llm_num_ctx,
        max_output_tokens=s.llm_max_output_tokens,
    )


@router.post("/repositories/{repo_id}/reviews", response_model=ReviewJob, status_code=202)
def start_review(repo_id: str, request: ReviewRequest) -> dict:
    """Start an AI review of the files changed between `base` and `head`. Returns a job to poll."""
    folder = _repo_folder(repo_id)
    try:
        changes.get_changes(folder, request.base, request.head)   # fail fast on bad refs
    except changes.InvalidReference as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    settings = get_settings()
    max_files = max(1, min(request.max_files or settings.review_max_files, 20))
    provider = get_provider()
    data_dir = _data_dir()
    job = jobs.create(data_dir, repo_id, request.base, request.head)
    jobs.submit(data_dir, job["id"], lambda progress: run_review(
        folder, request.base, request.head, provider,
        max_files=max_files, max_chars=settings.llm_max_context_chars, progress=progress,
    ))
    return jobs.get(data_dir, job["id"])


@router.get("/reviews/{job_id}", response_model=ReviewJob)
def get_review(job_id: str) -> dict:
    try:
        return jobs.get(_data_dir(), job_id)
    except JobNotFound:
        raise HTTPException(status_code=404, detail=f"Review {job_id!r} not found.")


@router.get("/repositories/{repo_id}/reviews", response_model=List[ReviewJob])
def list_reviews(repo_id: str) -> List[dict]:
    _repo_folder(repo_id)
    return jobs.list_for_repo(_data_dir(), repo_id)
