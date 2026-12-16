"""Repository routes: import a GitHub repo, inspect it, see what changed."""
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import get_settings
from app.core.rate_limit import rate_limited
from app.schemas.repository import (
    ChangeSet, Commit, ImportRequest, RepositoryInfo, RepositorySummary,
)
from app.services.repositories import changes, importer
from app.services.repositories.detector import detect_project
from app.services.repositories.git import GitError, run_git

router = APIRouter(prefix="/repositories", tags=["repositories"])


def _data_dir() -> Path:
    from app.core.config import BACKEND_DIR
    return (BACKEND_DIR / get_settings().data_dir).resolve()   # absolute DATA_DIR is kept as is


def _repo_folder(repo_id: str) -> Path:
    try:
        importer.load_metadata(_data_dir(), repo_id)
        return importer.repo_path(_data_dir(), repo_id)
    except importer.RepositoryNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))


def _build_info(metadata: dict, already_imported: bool) -> RepositoryInfo:
    folder = importer.repo_path(_data_dir(), metadata["id"])
    head = run_git(["rev-parse", "HEAD"], cwd=folder).strip()
    return RepositoryInfo(
        **metadata,
        head_commit=head,
        detection=detect_project(folder),
        already_imported=already_imported,
    )


@router.post("/import", response_model=RepositoryInfo, dependencies=[Depends(rate_limited)])
def import_repository(request: ImportRequest) -> RepositoryInfo:
    """Download a public GitHub repo (recent history only) and detect what kind of project it is."""
    settings = get_settings()
    try:
        metadata, existed = importer.import_repository(
            request.url,
            _data_dir(),
            depth=settings.clone_depth,
            timeout=settings.clone_timeout_seconds,
            max_size_mb=settings.max_repo_size_mb,
            api_base=settings.github_api_base,
        )
    except importer.RepositoryImportError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except GitError as exc:
        raise HTTPException(status_code=502, detail=f"Download failed: {exc}")
    return _build_info(metadata, existed)


@router.get("", response_model=List[RepositorySummary])
def list_repositories() -> List[dict]:
    return importer.list_repositories(_data_dir())


@router.get("/{repo_id}", response_model=RepositoryInfo)
def get_repository(repo_id: str) -> RepositoryInfo:
    _repo_folder(repo_id)
    return _build_info(importer.load_metadata(_data_dir(), repo_id), True)


@router.get("/{repo_id}/commits", response_model=List[Commit])
def get_commits(repo_id: str, limit: int = Query(20, ge=1, le=100)) -> List[dict]:
    return changes.list_commits(_repo_folder(repo_id), limit)


@router.get("/{repo_id}/changes", response_model=ChangeSet)
def get_changes(repo_id: str, base: str = "HEAD~1", head: str = "HEAD") -> dict:
    """Files changed between two commits. Default: the latest commit vs. the one before it."""
    folder = _repo_folder(repo_id)
    try:
        return changes.get_changes(folder, base, head)
    except changes.InvalidReference as exc:
        raise HTTPException(status_code=400, detail=str(exc))
