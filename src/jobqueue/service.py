from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from .models import FailureMode, JobRecord, JobStatus, ReportRequest
from .store import JobStore


class IdempotencyConflict(ValueError):
    pass


def request_fingerprint(payload: ReportRequest) -> str:
    canonical = json.dumps(payload.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def submit_job(store: JobStore, payload: ReportRequest, idempotency_key: str) -> tuple[JobRecord, bool]:
    fingerprint = request_fingerprint(payload)
    existing = store.find_by_key(idempotency_key)
    if existing:
        if existing.request_fingerprint != fingerprint:
            raise IdempotencyConflict("idempotency key was already used for a different request")
        return existing, False

    job = JobRecord(
        id=str(uuid4()),
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        payload=payload,
    )
    return store.create(job), True


def prepare_retry(store: JobStore, job: JobRecord) -> JobRecord:
    if job.status not in {JobStatus.FAILED, JobStatus.DEAD_LETTER}:
        raise ValueError("only failed or dead-letter jobs can be retried")
    job.status = JobStatus.QUEUED
    job.attempts = 0
    job.progress = 0
    job.error = None
    job.payload.failure_mode = FailureMode.NONE
    return store.save(job)
