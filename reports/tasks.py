# Celery tasks for reports. Thin on purpose: the rule lives in reports/services.py.
from smtplib import SMTPException

from celery import shared_task

# At the top, unlike orders/tasks.py: reports/services.py doesn't import this module,
# so there is no circular import. Function-level imports are only for real cycles.
from reports import services


# Beat sends 'reports.tasks.send_weekly_sales_report' every Monday (CELERY_BEAT_SCHEDULE).
# Same retries as the order email: a mail server that is down is worth retrying, a bug isn't.
# A retry builds the report again; that's a few queries, and nobody got a half-sent email.
@shared_task(autoretry_for=(SMTPException, ConnectionError, TimeoutError), retry_backoff=True, max_retries=5)
def send_weekly_sales_report():
    return services.send_weekly_sales_report()
