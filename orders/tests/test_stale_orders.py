'''Phase 5.5 step 3: cancel orders left Pending for 24 hours or more, every hour (Celery Beat).

The rule lives in a service (orders/services.py cancel_stale_orders), so it is tested here
like any other service: no Redis, no worker, no Beat. The task (orders/tasks.py) only calls
the service, and the schedule (settings.CELERY_BEAT_SCHEDULE) only names the task.'''
from datetime import timedelta

import pytest
from celery.schedules import crontab
from django.conf import settings
from django.utils import timezone

from config import celery_app
from orders import services
from orders.models import Order
from orders.tasks import cancel_stale_orders as cancel_stale_orders_task


# created_at is auto_now_add: Django ignores a value passed to create() and stamps "now".
# A queryset .update() goes straight to SQL, so it can move the order back in time.
@pytest.fixture
def make_aged_order(make_order):
    def _make_aged_order(hours, status=Order.Status.PENDING, **overrides):
        order = make_order(status=status, **overrides)
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(hours=hours))
        order.refresh_from_db()
        return order
    return _make_aged_order


@pytest.mark.django_db
def test_a_pending_order_older_than_24_hours_is_canceled(make_aged_order):
    order = make_aged_order(hours=25)

    services.cancel_stale_orders()

    order.refresh_from_db()
    assert order.status == Order.Status.CANCELED


@pytest.mark.django_db
def test_a_pending_order_younger_than_24_hours_is_left_alone(make_aged_order):
    order = make_aged_order(hours=23)

    services.cancel_stale_orders()

    order.refresh_from_db()
    assert order.status == Order.Status.PENDING


# Only Pending is "waiting for the shop". An old Approved order is being handled; an old
# Shipped/Delivered/Canceled one is finished. None of them may be touched.
@pytest.mark.django_db
@pytest.mark.parametrize('status', [Order.Status.APPROVED, Order.Status.SHIPPED,
                                    Order.Status.DELIVERED, Order.Status.CANCELED])
def test_old_orders_that_are_not_pending_are_left_alone(make_aged_order, status):
    order = make_aged_order(hours=48, status=status)

    assert services.cancel_stale_orders() == 0

    order.refresh_from_db()
    assert order.status == status


@pytest.mark.django_db
def test_canceling_gives_the_stock_back(make_aged_order, make_product):
    product = make_product(quantity=5)
    make_aged_order(hours=25, lines=[(product, 3)])

    services.cancel_stale_orders()

    product.refresh_from_db()
    assert product.quantity == 8


@pytest.mark.django_db
def test_it_returns_how_many_orders_it_canceled(make_aged_order):
    make_aged_order(hours=25)
    make_aged_order(hours=72)
    make_aged_order(hours=1)

    assert services.cancel_stale_orders() == 2


# Running it twice (two Beat ticks, or a retry) must not cancel twice or return stock twice.
@pytest.mark.django_db
def test_running_it_again_changes_nothing(make_aged_order, make_product):
    product = make_product(quantity=5)
    make_aged_order(hours=25, lines=[(product, 3)])

    services.cancel_stale_orders()
    assert services.cancel_stale_orders() == 0

    product.refresh_from_db()
    assert product.quantity == 8


# The race: the job read "Pending" for order A, then an admin approved A before the job
# locked it. The job must use cancel_order (Pending only, re-checked under the row lock),
# skip A without crashing, and still cancel B. Here the fake "admin" approves A at that
# exact moment: just before the real cancel_order runs.
@pytest.mark.django_db
def test_an_order_approved_meanwhile_is_skipped_and_the_rest_still_run(make_aged_order, monkeypatch):
    approved_meanwhile = make_aged_order(hours=25)
    still_pending = make_aged_order(hours=25)
    real_cancel_order = services.cancel_order

    def admin_approves_first(order):
        if order.pk == approved_meanwhile.pk:
            Order.objects.filter(pk=order.pk).update(status=Order.Status.APPROVED)
        return real_cancel_order(order)

    monkeypatch.setattr(services, 'cancel_order', admin_approves_first)

    assert services.cancel_stale_orders() == 1

    approved_meanwhile.refresh_from_db()
    still_pending.refresh_from_db()
    assert approved_meanwhile.status == Order.Status.APPROVED
    assert still_pending.status == Order.Status.CANCELED


# ---- the task and the schedule ----

@pytest.mark.django_db
def test_the_task_runs_the_service_and_returns_the_count(make_aged_order):
    order = make_aged_order(hours=25)

    assert cancel_stale_orders_task() == 1

    order.refresh_from_db()
    assert order.status == Order.Status.CANCELED


def test_the_task_has_its_default_name():
    # Beat sends this string to Redis; the worker looks the task up by it.
    assert cancel_stale_orders_task.name == 'orders.tasks.cancel_stale_orders'


def test_beat_runs_the_task_every_hour_on_the_hour():
    entry = settings.CELERY_BEAT_SCHEDULE['cancel-stale-orders']

    assert entry['task'] == cancel_stale_orders_task.name
    assert entry['schedule'] == crontab(minute=0)


def test_the_celery_app_reads_the_schedule_from_settings():
    # config_from_object(namespace='CELERY'): CELERY_BEAT_SCHEDULE becomes beat_schedule.
    assert 'cancel-stale-orders' in celery_app.conf.beat_schedule
