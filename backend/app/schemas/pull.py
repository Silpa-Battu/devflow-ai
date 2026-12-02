from pydantic import BaseModel

from app.schemas.repository import ChangeSet


class PullImportRequest(BaseModel):
    url: str


class PullRequestInfo(BaseModel):
    repo_id: str
    number: int
    title: str
    author: str
    state: str
    url: str
    base_ref: str
    head_ref: str
    base_sha: str
    head_sha: str
    merge_base_sha: str
    github_changed_files: int
    additions: int
    deletions: int
    fetched_at: str


class PullImportResult(BaseModel):
    pull: PullRequestInfo
    changes: ChangeSet
