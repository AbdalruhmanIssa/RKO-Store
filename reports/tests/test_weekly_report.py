'''Phase 5.5 step 4: every Monday, Celery Beat emails the admins last week's sales report,
with the PDF and the Word file attached.

Nothing new is computed here: the service reuses sales_report() (the numbers) and
sales_report_pdf() / sales_report_docx() (the files), and only adds "which week" and "to whom".
mailoutbox = pytest-django fixture: in tests, Django keeps "sent" emails in a list.'''
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from io import BytesIO
from smtplib import SMTPException

import pytest
from celery.schedules import crontab
from django.conf import settings
from django.utils import timezone
from docx import Document
from pypdf import PdfReader

from accounts.models import User
from config import celery_app
from orders.models import Order
from reports import services
from reports.tasks import send_weekly_sales_report as send_weekly_sales_report_task

MONDAY = date(2026, 12, 14)               # the run day; the report covers Mon 7th .. Sun 13th
DOCX_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def pdf_text(content):
    return '\n'.join(page.extract_text() for page in PdfReader(BytesIO(content)).pages)


def docx_tables(content):
    document = Document(BytesIO(content))
    return [[[cell.text for cell in row.cells] for row in table.rows] for table in document.tables]


def attachment(message, extension):
    # Django 5.2+: each attachment is a named tuple (filename, content, mimetype)
    return next(a for a in message.attachments if a.filename.endswith(extension))


@pytest.fixture
def superadmin_user(db, django_user_model):
    return django_user_model.objects.create_user(
        username='boss', email='boss@example.com', password='pass12345', role=User.Role.SUPERADMIN
    )


# created_at is auto_now_add: create() ignores a value, so move it with .update() (as in step 3).
@pytest.fixture
def make_order_at(make_order):
    def _make_order_at(when, **overrides):
        order = make_order(**overrides)
        Order.objects.filter(pk=order.pk).update(created_at=when)
        return order
    return _make_order_at


def utc(*args):
    return datetime(*args, tzinfo=dt_timezone.utc)


# ---------- who gets it ----------

@pytest.mark.django_db
def test_admins_and_superadmins_get_one_email_together(admin_role_user, superadmin_user, mailoutbox):
    services.send_weekly_sales_report(today=MONDAY)

    assert len(mailoutbox) == 1
    assert sorted(mailoutbox[0].to) == ['admin@example.com', 'boss@example.com']


@pytest.mark.django_db
def test_customers_blocked_admins_and_admins_without_email_are_left_out(
        admin_role_user, customer_user, django_user_model, mailoutbox):
    django_user_model.objects.create_user(username='blocked', email='blocked@example.com', password='pass12345',
                                          role=User.Role.ADMIN, is_active=False)
    django_user_model.objects.create_user(username='no-email', email='', password='pass12345',
                                          role=User.Role.ADMIN)

    services.send_weekly_sales_report(today=MONDAY)

    assert mailoutbox[0].to == ['admin@example.com']


@pytest.mark.django_db
def test_it_returns_how_many_admins_it_emailed(admin_role_user, superadmin_user, mailoutbox):
    assert services.send_weekly_sales_report(today=MONDAY) == 2


@pytest.mark.django_db
def test_no_admins_means_no_email(customer_user, mailoutbox):
    assert services.send_weekly_sales_report(today=MONDAY) == 0
    assert mailoutbox == []


# ---------- which week ----------

@pytest.mark.django_db
def test_the_subject_names_the_last_seven_full_days(admin_role_user, mailoutbox):
    services.send_weekly_sales_report(today=MONDAY)

    assert '2026-12-07' in mailoutbox[0].subject
    assert '2026-12-13' in mailoutbox[0].subject


# The edges: Sun 6th 23:59 is last week, Mon 7th 00:00 is in, Sun 13th 23:59 is in,
# and today (Mon 14th) is not over yet, so it waits for next week's report.
@pytest.mark.django_db
def test_only_orders_from_that_week_are_counted(admin_role_user, make_order_at, mailoutbox):
    make_order_at(utc(2026, 12, 6, 23, 59))
    make_order_at(utc(2026, 12, 7, 0, 0))
    make_order_at(utc(2026, 12, 13, 23, 59))
    make_order_at(utc(2026, 12, 14, 0, 30))

    services.send_weekly_sales_report(today=MONDAY)

    assert 'Orders: 2' in mailoutbox[0].body


@pytest.mark.django_db
def test_today_is_the_default(admin_role_user, mailoutbox):
    today = timezone.localdate()

    services.send_weekly_sales_report()

    assert str(today - timedelta(days=7)) in mailoutbox[0].subject
    assert str(today - timedelta(days=1)) in mailoutbox[0].subject


# ---------- what is in it ----------

# The body is the summary table as "Label: value" lines (reports.documents.summary_rows).
@pytest.mark.django_db
def test_the_body_sums_up_the_week(admin_role_user, make_order_at, make_product, mailoutbox):
    product = make_product(price=Decimal('100.00'))
    make_order_at(utc(2026, 12, 9, 12, 0), lines=[(product, 3)])

    services.send_weekly_sales_report(today=MONDAY)

    body = mailoutbox[0].body
    assert 'Orders: 1' in body
    assert 'Revenue: 300.00' in body
    assert 'Units sold: 3' in body


@pytest.mark.django_db
def test_the_pdf_and_the_word_file_are_attached(admin_role_user, mailoutbox):
    services.send_weekly_sales_report(today=MONDAY)

    attachments = {a.filename: a.mimetype for a in mailoutbox[0].attachments}
    assert attachments == {
        'sales-report-2026-12-07-to-2026-12-13.pdf': 'application/pdf',
        'sales-report-2026-12-07-to-2026-12-13.docx': DOCX_TYPE,
    }


@pytest.mark.django_db
def test_the_attachments_are_that_week_s_report(admin_role_user, make_order_at, make_product, mailoutbox):
    product = make_product(name='Galaxy Buds', price=Decimal('50.00'))
    make_order_at(utc(2026, 12, 9, 12, 0), lines=[(product, 2)])

    services.send_weekly_sales_report(today=MONDAY)

    pdf = pdf_text(attachment(mailoutbox[0], '.pdf').content)
    assert 'From 2026-12-07 to 2026-12-13' in pdf
    assert 'Galaxy Buds' in pdf
    summary, products = docx_tables(attachment(mailoutbox[0], '.docx').content)
    assert ['Orders', '1'] in summary
    assert products[1] == ['Galaxy Buds', '1', '2', '100.00']


# A quiet week is still worth an email: "0 orders" is news, and it shows the job ran.
@pytest.mark.django_db
def test_an_empty_week_is_still_sent(admin_role_user, mailoutbox):
    services.send_weekly_sales_report(today=MONDAY)

    assert len(mailoutbox) == 1
    assert 'Orders: 0' in mailoutbox[0].body
    assert 'No sales in this period.' in pdf_text(attachment(mailoutbox[0], '.pdf').content)


# sales_report() needs 3 queries; the admins' emails are 1 more (values_list, not a loop).
@pytest.mark.django_db
def test_it_needs_at_most_four_queries(admin_role_user, superadmin_user, make_order_at,
                                       django_assert_max_num_queries, mailoutbox):
    make_order_at(utc(2026, 12, 9, 12, 0))
    make_order_at(utc(2026, 12, 10, 12, 0))

    with django_assert_max_num_queries(4):
        services.send_weekly_sales_report(today=MONDAY)


# ---------- the task ----------

@pytest.mark.django_db
def test_the_task_sends_the_report_and_returns_the_count(admin_role_user, mailoutbox):
    assert send_weekly_sales_report_task() == 1
    assert len(mailoutbox) == 1


def test_the_task_is_registered_under_its_module_name():
    assert send_weekly_sales_report_task.name == 'reports.tasks.send_weekly_sales_report'
    assert send_weekly_sales_report_task.name in celery_app.tasks


def test_mail_server_errors_are_retried_with_backoff():
    task = send_weekly_sales_report_task

    assert any(issubclass(SMTPException, error) for error in task.autoretry_for)
    assert any(issubclass(ConnectionRefusedError, error) for error in task.autoretry_for)
    assert task.retry_backoff
    assert task.max_retries == 5


@pytest.mark.django_db
def test_a_down_mail_server_is_tried_six_times_then_fails(admin_role_user, monkeypatch):
    calls = []

    def smtp_down(*args, **kwargs):
        calls.append(1)
        raise SMTPException('Gmail is down')
    monkeypatch.setattr('django.core.mail.message.EmailMessage.send', smtp_down)
    celery_app.conf.task_eager_propagates = False      # the celery_eager fixture resets it

    result = send_weekly_sales_report_task.apply()

    assert len(calls) == 6                             # the first try + 5 retries
    assert result.failed()


# ---------- the schedule ----------

# crontab hours are in CELERY_TIMEZONE (UTC): 06:00 UTC = 09:00 in Amman.
def test_beat_sends_it_every_monday_at_six_utc():
    entry = settings.CELERY_BEAT_SCHEDULE['weekly-sales-report']

    assert entry['task'] == send_weekly_sales_report_task.name
    assert entry['schedule'] == crontab(minute=0, hour=6, day_of_week='monday')
    assert 'weekly-sales-report' in celery_app.conf.beat_schedule
