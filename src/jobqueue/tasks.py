from __future__ import annotations

from datetime import datetime, timezone

from .celery_app import celery_app
from .models import FailureMode, JobStatus
from .store import get_store


@celery_app.task(bind=True, max_retries=2, name="jobqueue.generate_report")
def generate_report(self, job_id: str) -> dict[str, object]:
    store = get_store()
    job = store.get(job_id)
    if job is None:
        return {"job_id": job_id, "status": "missing"}

    job.attempts += 1
    job.status = JobStatus.RUNNING
    job.progress = 25
    job.error = None
    store.save(job)

    should_fail = (
        job.payload.failure_mode == FailureMode.PERMANENT
        or (job.payload.failure_mode == FailureMode.TRANSIENT and job.attempts == 1)
    )

    if should_fail:
        message = f"simulated {job.payload.failure_mode.value} report failure"
        if self.request.retries < self.max_retries:
            job.status = JobStatus.QUEUED
            job.progress = 0
            job.error = message
            store.save(job)
            raise self.retry(exc=RuntimeError(message), countdown=0)

        job.status = JobStatus.DEAD_LETTER
        job.error = message
        job.progress = 0
        store.save(job)
        return {"job_id": job_id, "status": JobStatus.DEAD_LETTER.value}

    span = (job.payload.end_date - job.payload.start_date).days + 1
    job.status = JobStatus.COMPLETED
    job.progress = 100
    job.result = {
        "report_type": job.payload.report_type,
        "rows_processed": span * 47,
        "output_file": f"reports/{job.id}.csv",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    job.error = None
    store.save(job)
    return {"job_id": job_id, "status": JobStatus.COMPLETED.value}
