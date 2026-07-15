import os

import pytest

os.environ["JOBQUEUE_TESTING"] = "true"
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"

from jobqueue.store import MemoryJobStore, set_store  # noqa: E402


@pytest.fixture(autouse=True)
def clean_store() -> None:
    set_store(MemoryJobStore())
