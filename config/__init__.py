# Load the Celery app whenever Django starts, so @shared_task in each app binds to it.
from .celery import app as celery_app

__all__ = ('celery_app',)