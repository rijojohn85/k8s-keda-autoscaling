import random
import time

from celery_app import celery_app


@celery_app.task
def run_task(task_name: str, task_body: str) -> None:
    print(f"Task: {task_name} starting")
    wait_seconds = random.randint(1 * 60, 3 * 60)
    print(f"Waiting {wait_seconds}")
    time.sleep(wait_seconds)
    print(f"finished task {task_name} with body {task_body}")
