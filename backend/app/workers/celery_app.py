from app.core.config import get_settings

settings = get_settings()

celery_app = None
if settings.CELERY_BROKER_URL:
    try:
        from celery import Celery
        celery_app = Celery(
            "privacyguard",
            broker=settings.CELERY_BROKER_URL,
            backend=settings.CELERY_RESULT_BACKEND or settings.CELERY_BROKER_URL,
        )
        celery_app.conf.task_acks_late = True
    except Exception:
        celery_app = None
