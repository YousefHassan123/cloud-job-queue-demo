from fastapi.testclient import TestClient

from jobqueue.main import app


client = TestClient(app)
payload = {
    "report_type": "sales_summary",
    "start_date": "2026-01-01",
    "end_date": "2026-01-31",
    "failure_mode": "none",
}


def test_health() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_job_completes_in_eager_worker() -> None:
    response = client.post("/api/v1/jobs", json=payload, headers={"Idempotency-Key": "job-key-0001"})
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "completed"
    assert job["attempts"] == 1
    assert job["result"]["rows_processed"] == 1457


def test_idempotent_replay_returns_original_job() -> None:
    first = client.post("/api/v1/jobs", json=payload, headers={"Idempotency-Key": "job-key-0002"})
    second = client.post("/api/v1/jobs", json=payload, headers={"Idempotency-Key": "job-key-0002"})
    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


def test_key_reuse_with_different_request_conflicts() -> None:
    client.post("/api/v1/jobs", json=payload, headers={"Idempotency-Key": "job-key-0003"})
    changed = payload | {"report_type": "inventory_risk"}
    response = client.post("/api/v1/jobs", json=changed, headers={"Idempotency-Key": "job-key-0003"})
    assert response.status_code == 409


def test_transient_failure_retries_then_completes() -> None:
    response = client.post(
        "/api/v1/jobs",
        json=payload | {"failure_mode": "transient"},
        headers={"Idempotency-Key": "job-key-0004"},
    )
    assert response.status_code == 202
    assert response.json()["status"] == "completed"
    assert response.json()["attempts"] == 2


def test_permanent_failure_moves_to_dead_letter_and_can_retry() -> None:
    failed = client.post(
        "/api/v1/jobs",
        json=payload | {"failure_mode": "permanent"},
        headers={"Idempotency-Key": "job-key-0005"},
    )
    assert failed.status_code == 202
    assert failed.json()["status"] == "dead_letter"
    assert failed.json()["attempts"] == 3

    retried = client.post(f"/api/v1/jobs/{failed.json()['id']}/retry")
    assert retried.status_code == 202
    assert retried.json()["status"] == "completed"


def test_validation_and_missing_job_responses() -> None:
    invalid = client.post(
        "/api/v1/jobs",
        json=payload | {"end_date": "2025-01-01"},
        headers={"Idempotency-Key": "job-key-0006"},
    )
    assert invalid.status_code == 422
    assert client.get("/api/v1/jobs/missing").status_code == 404


def test_metrics_count_job_states() -> None:
    client.post("/api/v1/jobs", json=payload, headers={"Idempotency-Key": "job-key-0007"})
    client.post(
        "/api/v1/jobs",
        json=payload | {"failure_mode": "permanent"},
        headers={"Idempotency-Key": "job-key-0008"},
    )
    data = client.get("/api/v1/metrics").json()
    assert data["total"] == 2
    assert data["completed"] == 1
    assert data["dead_letter"] == 1
