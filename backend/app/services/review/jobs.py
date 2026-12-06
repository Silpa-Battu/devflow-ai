"""Reviews take minutes on a CPU, so they run in the background as "jobs".

- One review runs at a time (the model uses all the CPU anyway).
- Each job is saved to data/reviews/<job_id>.json so results survive a server restart.
"""
from __future__ import annotations

import json
import re
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

_JOB_ID = re.compile(r"^[a-f0-9]{12}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JobNotFound(Exception):
    pass


class ReviewJobStore:
    def __init__(self, executor=None, folder_name: str = "reviews"):
        self._folder_name = folder_name
        self._executor = executor or ThreadPoolExecutor(max_workers=1, thread_name_prefix="review")
        self._jobs: Dict[str, dict] = {}
        self._lock = threading.Lock()

    def _folder(self, data_dir: Path) -> Path:
        folder = Path(data_dir).resolve() / self._folder_name
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _save(self, data_dir: Path, job: dict) -> None:
        path = self._folder(data_dir) / f"{job['id']}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(job, indent=2), encoding="utf-8")
        tmp.replace(path)

    def create(self, data_dir: Path, repo_id: str, base: str, head: str) -> dict:
        job = {
            "id": uuid.uuid4().hex[:12],
            "repo_id": repo_id,
            "base": base,
            "head": head,
            "status": "queued",
            "created_at": _now(),
            "started_at": None,
            "finished_at": None,
            "progress": {"done": 0, "total": 0, "current_file": None},
            "error": None,
            "result": None,
        }
        with self._lock:
            self._jobs[job["id"]] = job
            self._save(data_dir, job)
        return job

    def submit(self, data_dir: Path, job_id: str, work: Callable[[Callable], dict]) -> None:
        """Run work(progress_callback) in the background and record the outcome."""
        def update(**changes) -> None:
            with self._lock:
                job = self._jobs[job_id]
                job.update(changes)
                self._save(data_dir, job)

        def progress(done: int, total: int, current_file: Optional[str]) -> None:
            update(progress={"done": done, "total": total, "current_file": current_file})

        def run() -> None:
            update(status="running", started_at=_now())
            try:
                result = work(progress)
                update(status="completed", result=result, finished_at=_now())
            except Exception as exc:  # report any crash on the job instead of losing it
                traceback.print_exc()
                update(status="failed", error=f"{type(exc).__name__}: {exc}", finished_at=_now())

        self._executor.submit(run)

    def get(self, data_dir: Path, job_id: str) -> dict:
        if not _JOB_ID.match(job_id):
            raise JobNotFound(job_id)
        with self._lock:
            if job_id in self._jobs:
                return dict(self._jobs[job_id])
        path = self._folder(data_dir) / f"{job_id}.json"
        if not path.exists():
            raise JobNotFound(job_id)
        job = json.loads(path.read_text(encoding="utf-8"))
        if job["status"] in ("queued", "running"):   # the server restarted while it was running
            job["status"] = "interrupted"
        return job

    def list_for_repo(self, data_dir: Path, repo_id: str) -> List[dict]:
        jobs = []
        for path in self._folder(data_dir).glob("*.json"):
            try:
                job = self.get(data_dir, path.stem)
            except (JobNotFound, ValueError):
                continue
            if job["repo_id"] == repo_id:
                jobs.append(job)
        return sorted(jobs, key=lambda j: j["created_at"], reverse=True)
