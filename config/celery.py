import os

from celery import Celery

# The worker is its own process: it doesn't start through manage.py,
# so it must be told which settings to load (like a separate Worker Service project).
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('config')

# Read every setting that starts with CELERY_ from settings.py:
# CELERY_BROKER_URL becomes broker_url. (C#: Configuration.GetSection("Celery"))
app.config_from_object('django.conf:settings', namespace='CELERY')

# Find tasks.py in every installed app (orders/tasks.py in step 2).
app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f'Request: {self.request!r}')