"""Shapes of the data our repository API sends and receives."""
from typing import Dict, List, Optional

from pydantic import BaseModel


class ImportRequest(BaseModel):
    url: str


class ProjectDetection(BaseModel):
    platforms: List[str]
    is_mobile: bool
    languages: Dict[str, int]
    build_files: List[str]
    android_manifests: List[str]
    ci_workflows: List[str]
    file_count: int
    test_file_count: int
    truncated: bool


class RepositorySummary(BaseModel):
    id: str
    owner: str
    name: str
    url: str
    default_branch: str
    imported_at: str
    history_depth: int


class RepositoryInfo(RepositorySummary):
    head_commit: str
    detection: ProjectDetection
    already_imported: bool = False


class Commit(BaseModel):
    sha: str
    author: str
    date: str
    message: str


class ChangedFile(BaseModel):
    path: str
    old_path: Optional[str]
    status: str
    category: str
    lines_added: int
    lines_deleted: int
    binary: bool
    sensitive: bool


class ChangeSet(BaseModel):
    base: str
    head: str
    base_commit: str
    head_commit: str
    files_changed: int
    lines_added: int
    lines_deleted: int
    by_category: Dict[str, int]
    sensitive_files: List[str]
    files: List[ChangedFile]
