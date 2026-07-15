from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .models import JobList, JobRecord, QueueMetrics, ReportRequest
from .service import IdempotencyConflict, prepare_retry, submit_job
from .store import get_store, metrics
from .tasks import generate_report


app = FastAPI(
    title="CircuitNorth Report Queue",
    version="1.0.0",
    description="Idempotent background report processing with retry and dead-letter handling.",
)
static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(static_dir / "index.html")


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "circuitnorth-job-queue"}


@app.post("/api/v1/jobs", response_model=JobRecord, status_code=status.HTTP_202_ACCEPTED)
def create_job(
    payload: ReportRequest,
    response: Response,
    idempotency_key: str = Header(min_length=8, max_length=100),
) -> JobRecord:
    try:
        job, created = submit_job(get_store(), payload, idempotency_key)
    except IdempotencyConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if created:
        generate_report.delay(job.id)
        job = get_store().get(job.id) or job
    else:
        response.status_code = status.HTTP_200_OK
    return job


@app.get("/api/v1/jobs", response_model=JobList)
def list_jobs() -> JobList:
    items = get_store().list()
    return JobList(items=items, total=len(items))


@app.get("/api/v1/jobs/{job_id}", response_model=JobRecord)
def get_job(job_id: str) -> JobRecord:
    job = get_store().get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job


@app.post("/api/v1/jobs/{job_id}/retry", response_model=JobRecord, status_code=202)
def retry_job(job_id: str) -> JobRecord:
    store = get_store()
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    try:
        job = prepare_retry(store, job)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    generate_report.delay(job.id)
    return store.get(job.id) or job


@app.get("/api/v1/metrics", response_model=QueueMetrics)
def queue_metrics() -> QueueMetrics:
    return metrics(get_store())
