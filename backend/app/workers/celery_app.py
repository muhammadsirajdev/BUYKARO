import sys

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "buykaro",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.email_tasks", "app.workers.chat_tasks", "app.workers.order_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    task_routes={
        "app.workers.email_tasks.*": {"queue": "email"},
        "app.workers.chat_tasks.*": {"queue": "email"},
        "app.workers.order_tasks.*": {"queue": "email"},
    },
    beat_schedule={
        "chat-recalculate-unread": {
            "task": "app.workers.chat_tasks.recalculate_unread_counts",
            "schedule": 3600.0,
        },
    },
)

# billiard's prefork pool crashes on Windows with PermissionError;
# default to the solo pool on win32.
if sys.platform == "win32":
    celery_app.conf.update(worker_pool="solo")