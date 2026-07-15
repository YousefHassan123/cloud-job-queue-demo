# CircuitNorth Cloud Job Queue

[![Job queue CI](https://github.com/YousefHassan123/cloud-job-queue-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/YousefHassan123/cloud-job-queue-demo/actions/workflows/ci.yml)

A working background-processing service for retail report jobs. FastAPI accepts versioned API requests, Celery executes work outside the request cycle, and Redis shares state between the API and workers.

## Features

- Idempotent job submission that safely replays matching requests and rejects conflicting key reuse
- Queued, running, completed, failed, and dead-letter lifecycle states
- Automatic retries for transient failures with bounded attempts
- Explicit dead-letter recovery workflow through the API and dashboard
- Redis-backed shared job store with a local in-memory fallback
- Responsive queue console, OpenAPI documentation, health endpoint, and aggregate metrics
- Tests for validation, not-found responses, conflict handling, retries, idempotency, recovery, and metrics

## Run With Containers

```bash
docker compose up --build
```

Open `http://localhost:8000` for the queue console or `http://localhost:8000/docs` for OpenAPI documentation.

## Run Directly

Start Redis, then run the API and worker in separate terminals:

```bash
pip install -e ".[test]"
uvicorn jobqueue.main:app --reload
celery -A jobqueue.celery_app.celery_app worker --loglevel=info
```

Submit a job:

```bash
curl -X POST http://localhost:8000/api/v1/jobs \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: sales-report-2026-q1" \
  -d '{"report_type":"sales_summary","start_date":"2026-01-01","end_date":"2026-03-31","failure_mode":"none"}'
```

## Test

```bash
pytest --cov=jobqueue --cov-report=term-missing
```

All report data and outputs are fictional. The failure modes exist only to demonstrate retry and dead-letter behavior.

## License

MIT
