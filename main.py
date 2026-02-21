import logging
import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from redis import Redis

from tasks import run_task

logger = logging.getLogger(__name__)

app = FastAPI()


class TaskRequest(BaseModel):
    task_name: str
    task_body: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/metrics/celery-scaling")
def get_celery_scaling_metric() -> dict:
    """Return total Celery workload for KEDA autoscaling."""
    try:
        broker_redis = Redis.from_url(os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0"))
        pending = broker_redis.llen("celery") or 0
        active = broker_redis.hlen("unacked") or 0
        total = pending + active
    except Exception:
        logger.exception("Failed to fetch celery scaling metric")
        return {"value": 0, "pending": 0, "active": 0}
    return {"value": total, "pending": pending, "active": active}


@app.post("/tasks", status_code=200)
def enqueue_task(request: TaskRequest) -> dict:
    try:
        run_task.delay(request.task_name, request.task_body)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"status": "queued", "task_name": request.task_name}
