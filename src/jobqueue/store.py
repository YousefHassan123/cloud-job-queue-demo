from __future__ import annotations

import json
import os
from threading import RLock
from typing import Protocol

from redis import Redis
from redis.exceptions import RedisError

from .models import JobRecord, JobStatus, QueueMetrics, utc_now


class JobStore(Protocol):
    def create(self, job: JobRecord) -> JobRecord: ...
    def get(self, job_id: str) -> JobRecord | None: ...
    def find_by_key(self, key: str) -> JobRecord | None: ...
    def save(self, job: JobRecord) -> JobRecord: ...
    def list(self) -> list[JobRecord]: ...
    def clear(self) -> None: ...


class MemoryJobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, JobRecord] = {}
        self._keys: dict[str, str] = {}
        self._lock = RLock()

    def create(self, job: JobRecord) -> JobRecord:
        with self._lock:
            self._jobs[job.id] = job.model_copy(deep=True)
            self._keys[job.idempotency_key] = job.id
            return job.model_copy(deep=True)

    def get(self, job_id: str) -> JobRecord | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy(deep=True) if job else None

    def find_by_key(self, key: str) -> JobRecord | None:
        with self._lock:
            job_id = self._keys.get(key)
            return self.get(job_id) if job_id else None

    def save(self, job: JobRecord) -> JobRecord:
        with self._lock:
            job.updated_at = utc_now()
            self._jobs[job.id] = job.model_copy(deep=True)
            return job.model_copy(deep=True)

    def list(self) -> list[JobRecord]:
        with self._lock:
            return sorted(
                (job.model_copy(deep=True) for job in self._jobs.values()),
                key=lambda job: job.created_at,
                reverse=True,
            )

    def clear(self) -> None:
        with self._lock:
            self._jobs.clear()
            self._keys.clear()


class RedisJobStore:
    def __init__(self, url: str) -> None:
        self.client = Redis.from_url(url, decode_responses=True)
        self.client.ping()

    @staticmethod
    def _job_key(job_id: str) -> str:
        return f"circuitnorth:job:{job_id}"

    @staticmethod
    def _idempotency_key(key: str) -> str:
        return f"circuitnorth:idempotency:{key}"

    def create(self, job: JobRecord) -> JobRecord:
        with self.client.pipeline(transaction=True) as pipe:
            pipe.set(self._job_key(job.id), job.model_dump_json())
            pipe.set(self._idempotency_key(job.idempotency_key), job.id)
            pipe.zadd("circuitnorth:jobs", {job.id: job.created_at.timestamp()})
            pipe.execute()
        return job

    def get(self, job_id: str) -> JobRecord | None:
        raw = self.client.get(self._job_key(job_id))
        return JobRecord.model_validate_json(raw) if raw else None

    def find_by_key(self, key: str) -> JobRecord | None:
        job_id = self.client.get(self._idempotency_key(key))
        return self.get(job_id) if job_id else None

    def save(self, job: JobRecord) -> JobRecord:
        job.updated_at = utc_now()
        self.client.set(self._job_key(job.id), job.model_dump_json())
        return job

    def list(self) -> list[JobRecord]:
        ids = self.client.zrevrange("circuitnorth:jobs", 0, 99)
        return [job for job_id in ids if (job := self.get(job_id)) is not None]

    def clear(self) -> None:
        keys = self.client.scan_iter(match="circuitnorth:*")
        if collected := list(keys):
            self.client.delete(*collected)


_store: JobStore | None = None


def get_store() -> JobStore:
    global _store
    if _store is not None:
        return _store

    if os.getenv("JOBQUEUE_TESTING", "false").lower() == "true":
        _store = MemoryJobStore()
        return _store

    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    try:
        _store = RedisJobStore(redis_url)
    except (RedisError, OSError):
        _store = MemoryJobStore()
    return _store


def set_store(store: JobStore) -> None:
    global _store
    _store = store


def metrics(store: JobStore) -> QueueMetrics:
    counts = {status.value: 0 for status in JobStatus}
    jobs = store.list()
    for job in jobs:
        counts[job.status.value] += 1
    return QueueMetrics(total=len(jobs), **counts)
