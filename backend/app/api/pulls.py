"""Pull-request mode. Import a PR by link, then use its merge_base_sha / head_sha as
`base` / `head` for /changes, /rules and /reviews."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from app.api.repositories import _data_dir, _repo_folder
from app.api.reviews import check_rules, start_review
from app.core.config import get_settings
from app.core.rate_limit import rate_limited
from app.schemas.pull import PullImportRequest, PullImportResult, PullRequestInfo
from app.schemas.review import ReviewJob, ReviewRequest, RuleCheckResult
from app.services.github.client import GitHubClient, GitHubError
from app.services.repositories import changes, importer, pulls
from app.services.repositories.git import GitError

router = APIRouter(tags=["pull requests"])


def get_github_client() -> GitHubClient:
    s = get_settings()
    return GitHubClient(s.github_api_base, s.github_token)


@router.post("/pulls/import", response_model=PullImportResult, dependencies=[Depends(rate_limited)])
def import_pull_request(request: PullImportRequest) -> dict:
    """Paste a PR link. DevFlow imports the repo if needed, downloads the PR's commits and
    returns exactly the files the PR changes."""
    settings = get_settings()
    try:
        owner, name, number = pulls.parse_pr_url(request.url)
        metadata, _ = importer.import_repository(
            f"https://github.com/{owner}/{name}", _data_dir(),
            depth=settings.clone_depth, timeout=settings.clone_timeout_seconds,
            max_size_mb=settings.max_repo_size_mb, api_base=settings.github_api_base,
        )
        info = get_github_client().get_pull_request(owner, name, number)
        folder = importer.repo_path(_data_dir(), metadata["id"])
        pulls.fetch_pull_commits(folder, number, info["head_sha"], info["merge_base_sha"],
                                 depth=settings.clone_depth, timeout=settings.clone_timeout_seconds)
        changeset = changes.get_changes(folder, info["merge_base_sha"], info["head_sha"])
    except (pulls.PullRequestError, importer.RepositoryImportError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except GitHubError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except GitError as exc:
        raise HTTPException(status_code=502, detail=f"Download failed: {exc}")
    return {"pull": pulls.save_pull(_data_dir(), metadata["id"], info), "changes": changeset}


@router.get("/repositories/{repo_id}/pulls/{number}", response_model=PullRequestInfo)
def get_pull_request(repo_id: str, number: int) -> dict:
    return _pull(repo_id, number)


def _pull(repo_id: str, number: int) -> dict:
    _repo_folder(repo_id)
    try:
        return pulls.load_pull(_data_dir(), repo_id, number)
    except pulls.PullRequestError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/repositories/{repo_id}/pulls/{number}/rules", response_model=RuleCheckResult)
def pull_request_rules(repo_id: str, number: int) -> dict:
    """Instant mobile rule checks on exactly this PR's changes."""
    pr = _pull(repo_id, number)
    return check_rules(repo_id, base=pr["merge_base_sha"], head=pr["head_sha"])


@router.post("/repositories/{repo_id}/pulls/{number}/reviews", response_model=ReviewJob, status_code=202)
def pull_request_review(repo_id: str, number: int, max_files: Optional[int] = None) -> dict:
    """Start a background review (rules + AI) of exactly this PR's changes."""
    pr = _pull(repo_id, number)
    return start_review(repo_id, ReviewRequest(base=pr["merge_base_sha"], head=pr["head_sha"],
                                               max_files=max_files))
