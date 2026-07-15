from __future__ import annotations

import os

from celery import Celery


redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
eager_mode = os.getenv("CELERY_TASK_ALWAYS_EAGER", "false").lower() == "true"
broker_url = "memory://" if eager_mode else redis_url
result_backend = "cache+memory://" if eager_mode else redis_url
celery_app = Celery("circuitnorth_jobs", broker=broker_url, backend=result_backend)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    task_always_eager=eager_mode,
    task_store_eager_result=True,
)

celery_app.autodiscover_tasks(["jobqueue"])
