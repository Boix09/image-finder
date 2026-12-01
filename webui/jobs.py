from __future__ import annotations

"""File d'attente des recherches et suivi de progression."""

import json
import secrets
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from imagefinder.service import run_download


class JobConflict(RuntimeError):
    """Une recherche est deja en cours."""


@dataclass
class Job:
    id: str
    request: str
    folder: str
    output_dir: str
    limit: int
    source: str
    orientation: str
    min_side: int
    inbox_mode: bool = False
    inbox_folder: str = "inbox"
    library_ref: object = None
    status: str = "queued"
    stage: str = "queued"
    message: str = "En attente..."
    progress: int = 0
    done: int = 0
    total: int = 0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    log: list[str] = field(default_factory=list)
    result: dict | None = None
    error: str | None = None
    cancelled: bool = False
    preview: list = field(default_factory=list)
    downloaded_urls: list[str] = field(default_factory=list)

    def payload(self) -> dict:
        end = self.finished_at or time.time()
        return {
            "id": self.id,
            "status": self.status,
            "stage": self.stage,
            "message": self.message,
            "progress": self.progress,
            "done": self.done,
            "total": self.total,
            "request": self.request,
            "folder": self.folder,
            "limit": self.limit,
            "source": self.source,
            "orientation": self.orientation,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "elapsed": round(max(0.0, end - self.created_at), 1),
            "log": self.log[-30:],
            "result": self.result,
            "error": self.error,
            "cancelled": self.cancelled,
            "preview": self.preview,
            "downloaded_urls": self.downloaded_urls,
        }


class JobManager:
    def __init__(self, max_jobs: int = 40, journal_dir=None) -> None:
        self._lock = threading.RLock()
        self._jobs: dict[str, Job] = {}
        self._order: list[str] = []
        self._active_id: str | None = None
        self._max_jobs = max_jobs
        # Un job annule peut continuer a ecrire sur le disque : le verrou
        # d'execution reste actif jusqu'a la fin reelle du thread.
        self._worker_alive = False
        self._journal_dir = Path(journal_dir) if journal_dir else None
        if self._journal_dir is not None:
            try:
                self._journal_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                self._journal_dir = None

    # ── journal sur disque : une recherche survit a un redemarrage ──
    def _journal_path(self, job_id: str) -> Path | None:
        if self._journal_dir is None:
            return None
        return self._journal_dir / f"{job_id}.json"

    def _journal_write(self, job: "Job") -> None:
        path = self._journal_path(job.id)
        if path is None:
            return
        payload = {
            "id": job.id,
            "request": job.request,
            "folder": job.folder,
            "output_dir": job.output_dir,
            "limit": job.limit,
            "source": job.source,
            "orientation": job.orientation,
            "min_side": job.min_side,
            "inbox_mode": job.inbox_mode,
            "inbox_folder": job.inbox_folder,
            "created_at": job.created_at,
            "downloaded_urls": list(job.downloaded_urls or []),
        }
        try:
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _journal_clear(self, job_id: str) -> None:
        path = self._journal_path(job_id)
        if path is None:
            return
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    def load_interrupted(self) -> list[dict]:
        """Recharge les recherches en cours lors d'un arret du serveur."""
        if self._journal_dir is None or not self._journal_dir.is_dir():
            return []
        loaded: list[dict] = []
        for path in sorted(self._journal_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict) or not data.get("id"):
                continue
            with self._lock:
                if data["id"] in self._jobs:
                    continue
                job = Job(
                    id=str(data["id"]),
                    request=str(data.get("request") or ""),
                    folder=str(data.get("folder") or ""),
                    output_dir=str(data.get("output_dir") or ""),
                    limit=int(data.get("limit") or 10),
                    source=data.get("source") or "all",
                    orientation=str(data.get("orientation") or "any"),
                    min_side=int(data.get("min_side") or 700),
                    inbox_mode=bool(data.get("inbox_mode")),
                    inbox_folder=str(data.get("inbox_folder") or "inbox"),
                    downloaded_urls=list(data.get("downloaded_urls") or []),
                )
                job.status = "interrupted"
                job.stage = "interrupted"
                job.message = "Recherche interrompue (serveur arrete) — vous pouvez la reprendre"
                job.created_at = float(data.get("created_at") or time.time())
                job.finished_at = time.time()
                self._jobs[job.id] = job
                self._order.append(job.id)
                loaded.append(job.payload())
        return loaded

    def interrupted(self) -> list[dict]:
        with self._lock:
            return [
                job.payload()
                for job in self._jobs.values()
                if job.status == "interrupted"
            ]
        # Un job annule peut continuer a ecrire sur le disque : on garde le verrou
        # d'execution tant que le thread n'est pas reellement termine.
        self._worker_alive = False

    def _active_locked(self) -> Job | None:
        if not self._active_id:
            return None
        job = self._jobs.get(self._active_id)
        if job is None or job.status not in {"queued", "running"}:
            self._active_id = None
            return None
        return job

    def active(self) -> dict | None:
        with self._lock:
            job = self._active_locked()
            return job.payload() if job else None

    def get(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            return job.payload()

    def submit(
        self,
        *,
        request: str,
        folder: str,
        output_dir: str,
        limit: int,
        source: str,
        orientation: str,
        min_side: int,
        inbox_mode: bool = False,
        inbox_folder: str = "inbox",
        library_ref=None,
        already_downloaded: list[str] | None = None,
    ) -> dict:
        with self._lock:
            active = self._active_locked()
            if active is not None:
                raise JobConflict(
                    "une recherche est deja en cours, attendez la fin avant d'en lancer une autre"
                )
            if self._worker_alive:
                raise JobConflict(
                    "la recherche precedente est encore en cours d'arret, reessayez dans un instant"
                )

            job = Job(
                id=secrets.token_hex(8),
                request=request,
                folder=folder,
                output_dir=output_dir,
                limit=limit,
                source=source,
                orientation=orientation,
                min_side=min_side,
                inbox_mode=inbox_mode,
                inbox_folder=inbox_folder,
                library_ref=library_ref,
                downloaded_urls=list(already_downloaded or []),
            )
            self._jobs[job.id] = job
            self._order.append(job.id)
            self._active_id = job.id
            while len(self._order) > self._max_jobs:
                old = self._order.pop(0)
                if old != self._active_id:
                    self._jobs.pop(old, None)

            thread = threading.Thread(
                target=self._run,
                args=(job.id,),
                name=f"image-finder-job-{job.id[:6]}",
                daemon=True,
            )
            self._worker_alive = True
            self._journal_write(job)
            thread.start()
            return job.payload()

    def resume(self, job_id: str) -> dict | None:
        """Relance un job interrompu en ignorant les images deja telechargees."""
        with self._lock:
            old_job = self._jobs.get(job_id)
            if old_job is None:
                raise KeyError(job_id)
            if old_job.status in {"queued", "running"}:
                return old_job.payload()
            params = {
                "request": old_job.request,
                "folder": old_job.folder,
                "output_dir": old_job.output_dir,
                "limit": old_job.limit,
                "source": old_job.source,
                "orientation": old_job.orientation,
                "min_side": old_job.min_side,
                "inbox_mode": old_job.inbox_mode,
                "inbox_folder": old_job.inbox_folder,
                "library_ref": old_job.library_ref,
                "already_downloaded": list(old_job.downloaded_urls or []),
            }
        return self.submit(**params)

    def cancel(self, job_id: str) -> None:
        """Annule la recherche en cours (marque le job comme annule)."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            if job.status not in {"queued", "running"}:
                return
            job.cancelled = True
            job.status = "cancelled"
            job.stage = "cancelled"
            job.message = "Recherche annulee par l'utilisateur"
            job.finished_at = time.time()
            job.updated_at = job.finished_at
            if self._active_id == job_id:
                self._active_id = None

    def _run(self, job_id: str) -> None:
        def report(event: dict) -> None:
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None:
                    return
                job.status = "running"
                job.stage = str(event.get("stage") or job.stage)
                message = event.get("message")
                if message:
                    job.message = str(message)
                if "progress" in event:
                    try:
                        job.progress = max(0, min(100, int(event["progress"])))
                    except (TypeError, ValueError):
                        pass
                if "done" in event:
                    try:
                        job.done = max(0, int(event["done"]))
                    except (TypeError, ValueError):
                        pass
                if "total" in event:
                    try:
                        job.total = max(0, int(event["total"]))
                    except (TypeError, ValueError):
                        pass
                job.updated_at = time.time()
                if message and (not job.log or job.log[-1] != str(message)):
                    job.log.append(str(message))
                    job.log = job.log[-40:]
                if "preview" in event:
                    job.preview = event["preview"]

        try:
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None:
                    return
                library_ref = job.library_ref
            result = run_download(
                job_request := self._job_field(job_id, "request"),
                output=self._job_field(job_id, "output_dir"),
                limit=self._job_field(job_id, "limit"),
                source=self._job_field(job_id, "source"),
                orientation=self._job_field(job_id, "orientation"),
                min_side=self._job_field(job_id, "min_side"),
                workers=6,
                gallery=True,
                progress=report,
                inbox_mode=self._job_field(job_id, "inbox_mode"),
                inbox_folder=self._job_field(job_id, "inbox_folder"),
                library_ref=library_ref,
                already_downloaded=list(job.downloaded_urls or []),
            )
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None:
                    return
                job.status = "done"
                job.stage = "done"
                job.progress = 100
                count = int(result.get("count") or 0)
                job.message = f"{count} image(s) enregistree(s)"
                job.finished_at = time.time()
                job.updated_at = job.finished_at
                job.done = count
                job.total = max(job.total, count)
                job.result = {
                    "query": result.get("query", job_request),
                    "folder": self._job_field(job_id, "folder"),
                    "output_dir": result.get("output_dir", ""),
                    "count": count,
                    "requested": result.get("requested", job.limit),
                    "downloaded": result.get("downloaded", 0),
                    "rejected": result.get("rejected", 0),
                    "files": list(result.get("files") or [])[:60],
                    "source_errors": result.get("source_errors") or {},
                }
                job.downloaded_urls = [
                    url
                    for img in (result.get("images") or [])
                    for url in (img.get("original_image_url"), img.get("image_url"))
                    if url
                ]
                for line in result.get("log") or []:
                    text = str(line).strip()
                    if text and (not job.log or job.log[-1] != text):
                        job.log.append(text)
                job.log = job.log[-60:]
        except Exception as exc:
            traceback.print_exc()
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None:
                    return
                job.status = "error"
                job.stage = "error"
                job.error = str(exc)
                job.message = str(exc)
                job.finished_at = time.time()
                job.updated_at = job.finished_at
                job.log.append(str(exc))
        finally:
            self._journal_clear(job_id)
            with self._lock:
                self._worker_alive = False
                if self._active_id == job_id:
                    self._active_id = None

    def _job_field(self, job_id: str, field_name: str):
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise RuntimeError("tache introuvable")
            return getattr(job, field_name)
