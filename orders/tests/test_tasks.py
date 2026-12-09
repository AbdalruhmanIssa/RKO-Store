'''Phase 5.5 step 2: orders/tasks.py send_order_confirmation_email(order_id).

A task is still a plain function: calling it directly runs it here, now, without Redis or a
worker. .apply() runs it the way a worker would (retries included), still in this process.'''
from decimal import Decimal
from smtplib import SMTPException

import pytest

from orders.tasks import send_order_confirmation_email


@pytest.mark.django_db
def test_the_task_emails_the_customer(make_order, make_product, customer_user, mailoutbox):
    order = make_order(lines=[(make_product(name='iPhone', price=Decimal('999.99')), 2)],
                       city='Amman', street='Rainbow St 5')

    send_order_confirmation_email(order.pk)

    assert len(mailoutbox) == 1
    mail = mailoutbox[0]
    assert mail.to == [customer_user.email]
    assert f'#{order.pk}' in mail.subject
    assert '2 x iPhone: 1999.98' in mail.body
    assert 'Total: 1999.98' in mail.body
    assert 'Payment: cash on delivery' in mail.body
    assert 'Rainbow St 5, Amman' in mail.body


@pytest.mark.django_db
def test_an_order_that_no_longer_exists_is_skipped(mailoutbox):
    # Not an error worth retrying: the row will never appear. Log it and stop.
    send_order_confirmation_email(999999)

    assert mailoutbox == []


@pytest.mark.django_db
def test_the_task_reads_the_order_in_two_queries(make_order, make_product, django_assert_max_num_queries):
    order = make_order(lines=[(make_product(name='A'), 1), (make_product(name='B'), 1)])

    # order + its user (JOIN), then the items: not one query per item
    with django_assert_max_num_queries(2):
        send_order_confirmation_email(order.pk)


def test_the_task_is_registered_under_its_module_name():
    from config import celery_app

    assert send_order_confirmation_email.name == 'orders.tasks.send_order_confirmation_email'
    assert send_order_confirmation_email.name in celery_app.tasks


# ---------- retries: a mail server that is down ----------

def test_mail_server_errors_are_retried():
    task = send_order_confirmation_email

    assert any(issubclass(SMTPException, error) for error in task.autoretry_for)
    assert any(issubclass(ConnectionRefusedError, error) for error in task.autoretry_for)


def test_retries_wait_longer_each_time_and_stop_after_five():
    task = send_order_confirmation_email

    assert task.retry_backoff        # 1s, 2s, 4s, 8s, 16s (+ random jitter) between tries
    assert task.max_retries == 5


@pytest.mark.django_db
def test_a_down_mail_server_is_tried_six_times_then_fails(make_order, monkeypatch):
    order = make_order()
    calls = []

    def smtp_down(*args, **kwargs):
        calls.append(1)
        raise SMTPException('Gmail is down')
    monkeypatch.setattr('django.core.mail.message.EmailMessage.send', smtp_down)
    send_order_confirmation_email.app.conf.task_eager_propagates = False   # the celery_eager fixture resets it

    # .apply() = run it like a worker would: failures become retries (no waiting in eager mode)
    result = send_order_confirmation_email.apply(args=[order.pk])

    assert len(calls) == 6           # the first try + 5 retries
    assert result.failed()
    assert isinstance(result.result, SMTPException)


@pytest.mark.django_db
def test_a_bug_is_not_retried(make_order, monkeypatch):
    order = make_order()
    calls = []

    def bug(*args, **kwargs):
        calls.append(1)
        raise ValueError('a bug in the email code')
    monkeypatch.setattr('django.core.mail.message.EmailMessage.send', bug)
    send_order_confirmation_email.app.conf.task_eager_propagates = False

    result = send_order_confirmation_email.apply(args=[order.pk])

    assert len(calls) == 1           # retrying won't fix a bug: fail at once
    assert result.failed()
