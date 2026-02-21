import os

from celery import Celery

celery_app = Celery("keda", include=["tasks"])

celery_app.conf.broker_url = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
celery_app.conf.result_backend = os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")
celery_app.conf.timezone = "UTC"
celery_app.conf.result_expires = None
celery_app.conf.task_track_started = True
celery_app.conf.broker_connection_retry_on_startup = True
celery_app.conf.broker_transport_options = {"visibility_timeout": 3600}  # 1h
celery_app.conf.task_acks_late = True
celery_app.conf.task_reject_on_worker_lost = True
