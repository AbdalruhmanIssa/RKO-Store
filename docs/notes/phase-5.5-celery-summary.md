# Phase 5.5 summary: Background jobs with Celery (worker, Beat, retries, scheduled reports)

Finished 2026-12-10. 52 new tests (591 in total): 8 for the setup, 13 for the order email task and checkout, 14 for the stale-order job and 17 for the weekly report. Every Phase 5.5 box in `PLAN.md` is ticked except the **Stripe webhook** (Stripe was dropped) and **asking the team which broker they use**, which is a question for the team, not code.

Phase 5.5 moves work **out of the request**. Before it, a slow mail server made checkout slow. Now the API only puts a message in Redis, and a separate worker process does the job. The second half adds a **clock**: Celery Beat sends jobs on a schedule, like Hangfire's `RecurringJob` or a Quartz trigger.

## Commits

| Commit | Step |
| --- | --- |
| `63adbb2` | 1: Celery app (`config/celery.py`), Redis broker, `debug_task` |
| `d981a85` | 2: the order confirmation email is a task, queued with `transaction.on_commit`, retried when SMTP is down |
| `2cf96ec` | 3: Beat cancels orders left Pending for 24 hours, every hour, and returns their stock |
| `bbd899e` | 4 (bonus): Beat emails the admins last week's sales report every Monday, with the PDF and Word files attached |

## The .NET picture

| Hangfire / Quartz / ASP.NET | Celery |
| --- | --- |
| `BackgroundJob.Enqueue(() => SendEmail(id))` | `send_order_confirmation_email.delay(order.pk)` |
| Hangfire storage (SQL Server tables) | The **broker**: Redis. It holds messages, not results. |
| Hangfire server / `IHostedService` worker | `celery -A config worker`: a **separate process** with its own copy of Django |
| `RecurringJob.AddOrUpdate("id", job, Cron.Hourly())` | `CELERY_BEAT_SCHEDULE['id'] = {'task': 'app.tasks.name', 'schedule': crontab(minute=0)}` |
| Hangfire schedules **and** runs, in one server | **Two processes**: Beat only *sends* at the right time; the worker *runs* |
| `[AutomaticRetry(Attempts = 5)]` | `@shared_task(autoretry_for=(...), retry_backoff=True, max_retries=5)` |
| "Trigger now" in the Hangfire dashboard | `celery -A config call orders.tasks.cancel_stale_orders` |
| `TransactionScope` completed → then enqueue | `transaction.on_commit(lambda: task.delay(id))` |
| Hangfire's distributed lock: one server fires each recurring job | **No lock**: run exactly **one** Beat process |

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Broker | Redis 7 in Docker (`rko-redis`, `127.0.0.1:6379`), `CELERY_BROKER_URL` in `.env` | The usual choice for Celery; one container. Ask the team what they run |
| Result backend | None | Nothing reads task results. Return values still show up in the worker log (`succeeded in 0.02s: 2`) |
| Where the schedule lives | `CELERY_BEAT_SCHEDULE` in `settings.py`, in git | Reviewed like code. `django-celery-beat` (schedule in the DB, editable in the admin) is the alternative |
| Settings prefix | `config_from_object('django.conf:settings', namespace='CELERY')` | `CELERY_BROKER_URL` → `broker_url`, `CELERY_BEAT_SCHEDULE` → `beat_schedule` |
| Time zone | `CELERY_TIMEZONE = TIME_ZONE` (UTC) | Crontab hours are UTC: Monday 06:00 UTC = 09:00 in Amman |
| What a task receives | The **id**, never the object | Messages are JSON. The worker reads the row fresh, so it never sends stale data |
| When the email is queued | `transaction.on_commit`, **inside** the `atomic()` block | On rollback nothing is queued; the worker can't look for an order that isn't saved yet |
| Retries | `SMTPException`, `ConnectionError`, `TimeoutError`; backoff 1, 2, 4, 8, 16 s; 5 retries | A mail server that is down is worth retrying. A bug (`ValueError`) fails at once |
| Order deleted before the worker runs | Log a warning and stop, no retry | The row will never appear; retrying can't help |
| Tests and Redis | Tests **never** touch Redis or a worker: autouse `celery_eager` fixture (`task_always_eager`, `task_eager_propagates`) | Fast and offline. Queue behaviour is checked by hand with a real worker |
| Stale order | Pending **and** `created_at` 24 hours ago or earlier | Approved/Shipped/Delivered are being handled or finished; Canceled is already done |
| How it cancels | `cancel_order(order)` per order, never a bulk `.update()` | Returns the stock and re-checks Pending under the row lock. A bulk update skips both (like EF Core's `ExecuteUpdate` skipping domain logic) |
| An order approved meanwhile | `cancel_order` raises `ValidationError` → skip it, keep going | One admin click must not stop the whole job |
| Transactions | One per order (inside `cancel_order`), not one for the loop | Short locks; one failure doesn't roll back the others |
| How often | `crontab(minute=0)`: every hour, on the clock | `timedelta(hours=1)` would count from when Beat started (10:37, 11:37) |
| Weekly report period | The 7 full days before the run day (Mon → Mon–Sun of last week) | Today isn't over, so it waits for next week's report |
| Who gets the report | Active Admin + SuperAdmin with an email, **one** email for all | Staff only: for customers, never put everyone in `To` |
| Empty week | Still sent, "Orders: 0" | It's news, and it shows the job ran |
| "Today" in the report | `send_weekly_sales_report(today=None)`, `today or timezone.localdate()` | Tests pick the day (= `TimeProvider`). A default of `timezone.localdate()` would be evaluated once, at import |
| Windows | Worker with `--pool=solo`; Beat in its own terminal | The default pool and `-B` (Beat inside the worker) don't work on Windows |

## What runs where

| Process | Command | Does |
| --- | --- | --- |
| Redis | `docker start rko-redis` | Holds the queued messages |
| API | `python manage.py runserver` | `.delay()` = puts a message in Redis and returns at once |
| Worker | `celery -A config worker -l info --pool=solo` | Takes messages from Redis and runs the task. **No autoreload**: restart it after a code change |
| Beat | `celery -A config beat -l info` | Sends `cancel-stale-orders` every hour and `weekly-sales-report` on Mondays. Remembers the last runs in `celerybeat-schedule` (gitignored). **No autoreload** either |

## The tasks

| Task (the name Beat and Redis use) | Sent by | Does | Returns |
| --- | --- | --- | --- |
| `orders.tasks.send_order_confirmation_email(order_id)` | Checkout, after commit | Emails the customer the lines, total, payment and address | `None` |
| `orders.tasks.cancel_stale_orders()` | Beat, every hour on the hour | `services.cancel_stale_orders()` | How many orders it canceled |
| `reports.tasks.send_weekly_sales_report()` | Beat, Monday 06:00 UTC | `services.send_weekly_sales_report()`: last week's report, PDF + Word attached | How many admins it emailed |
| `config.celery.debug_task()` | By hand | Prints the request: checks the worker is alive | `None` |

## Where everything lives

```text
.env.example              CELERY_BROKER_URL=redis://127.0.0.1:6379/0
.gitignore                celerybeat-schedule*  (Beat's file; on Python 3.15 also -shm / -wal)
requirements.txt          celery 5.7.0, redis 8.2.0 (+ their dependencies)
conftest.py               celery_eager (autouse): tasks run in the test's own process
config/
    celery.py             app = Celery('config'), config_from_object(namespace='CELERY'),
                          autodiscover_tasks(), debug_task
    __init__.py           from .celery import app as celery_app  (loads the app with Django)
    settings.py           CELERY_BROKER_URL, CELERY_TIMEZONE, CELERY_BEAT_SCHEDULE
orders/
    services.py           checkout: transaction.on_commit(lambda: send_order_confirmation_email.delay(order.pk))
                          cancel_stale_orders(): Pending + 24h → cancel_order() each, skip ValidationError
    tasks.py              send_order_confirmation_email (retries), cancel_stale_orders (imports services inside)
    tests/
        test_tasks.py             8: email content, missing order, ≤ 2 queries, name, retries, 6 tries, bug not retried
        test_checkout_service.py  + no email inside checkout, .delay(order.pk) only after commit,
                                    end to end with execute=True, nothing queued on refusal or rollback
        test_stale_orders.py     14: 24h edge, other statuses, stock back, count, run twice, the race,
                                    task, name, schedule
reports/
    services.py           send_weekly_sales_report(today=None)
    tasks.py              send_weekly_sales_report (retries; services imported at the top: no cycle)
    tests/
        test_weekly_report.py    17: who, which week (edges), body, attachments and their content,
                                    empty week, ≤ 4 queries, task, retries, schedule
common/tests/
    test_celery_setup.py  8: app in config, name, Redis URL, CELERY_ prefix, time zone, .env.example, debug_task
```

---

## Step 1: The Celery app and the broker

- **Redis in Docker:** `docker run -d --name rko-redis -p 6379:6379 --restart unless-stopped redis:7`.
- **`config/celery.py`:**
  - The worker doesn't start through `manage.py`, so it sets `DJANGO_SETTINGS_MODULE` itself. It's like a separate Worker Service project that needs its own configuration.
  - `config_from_object(..., namespace='CELERY')` reads every `CELERY_*` setting.
  - `autodiscover_tasks()` imports `tasks.py` from every installed app.
- **`config/__init__.py`** imports the app, so it's loaded whenever Django is, and `@shared_task` attaches to it.
- **Check:** start the worker, then call `debug_task.delay()` from the shell, and the worker prints the request.

## Step 2: The order email as a task

- **Before:** checkout called `send_mail` after the `atomic()` block, inside the request. A slow mail server meant a slow checkout. A down one meant an error response for an order that was already saved, and no email.
- **After:** `transaction.on_commit(lambda: send_order_confirmation_email.delay(order.pk))` **inside** the block. Django keeps the callback until the outermost transaction commits, and throws it away on rollback.
- **The task** reads `Order.objects.select_related('user').prefetch_related('items').filter(pk=order_id).first()`: 2 queries. `None` → log and stop.
- **Retries:** `autoretry_for` + `retry_backoff=True` + `max_retries=5`. In tests, `.apply()` runs the task the way a worker would (retries included, no waiting), so "SMTP down → 6 tries" is a real test.
- **Testing `on_commit`:** pytest-django's `django_capture_on_commit_callbacks` shows the callbacks. `execute=True` runs them, end to end.

## Step 3: Beat cancels stale orders

- **The rule is a service**, so it is tested like any service: no Redis, no worker, no Beat. The task only calls it; the schedule only names the task.
- **`created_at` can't be faked with `create()`** (`auto_now_add` ignores the value). The tests move it back with `Order.objects.filter(pk=...).update(created_at=...)`, which goes straight to SQL.
- **The race test** replaces `services.cancel_order` with a fake "admin approves first" version. That only works because the loop calls `cancel_order` by name: Python looks module-level names up **when the call runs**.
- **Running it twice changes nothing**: canceled orders aren't Pending any more. Every scheduled job should be safe to run again (retries, a missed run caught up, two Beats by mistake).
- **The circular import:** `orders/services.py` imports `orders/tasks.py` (for the email task), so `tasks.py` imports `services` **inside** the function. At the top, the worker would crash on startup (`ImportError: ... partially initialized module`). C# never hits this because the compiler resolves all types first; Python runs each file top to bottom. Two .NET services injecting each other is the same problem, and `Lazy<T>` is the same fix.
- **Seen live:** `celery call` → `succeeded: 1`, then `: 0`. With `crontab()` (every minute), Beat logged `Sending due task cancel-stale-orders` on the minute, and caught up **one** missed run when it started.

## Step 4 (bonus): The weekly sales report by email

- **Nothing computed twice:** `sales_report()` gives the numbers, `sales_report_pdf()` / `sales_report_docx()` the files, `summary_rows()` the body. One dict, four views: JSON, PDF download, Word download, email.
- **`EmailMessage`, not `send_mail`:** only `EmailMessage` can attach. `attach(name, bytes, mimetype)` = `new Attachment(new MemoryStream(bytes), name, type)`. The files never touch the disk.
- **Recipients in one query:** `values_list('email', flat=True)` = LINQ `.Select(u => u.Email)`.
- **`reports/tasks.py` imports `services` at the top**: no cycle there. Function-level imports are only for real cycles.

---

## Mistakes made along the way, and the lessons

| Mistake | Lesson |
| --- | --- |
| Worker started before the Redis container existed → `ConnectionRefusedError` | The broker is a server like Postgres: `docker ps` first |
| `rko-redis` created without `--restart` | `docker update --restart unless-stopped rko-redis`, or it's gone after a reboot |
| Email task read an unfiltered queryset, no `None` check | The worker gets an id; the row may be gone. `filter(pk=...).first()` and decide what "missing" means |
| `on_commit` placed **after** the `atomic()` block | Outside a transaction `on_commit` runs at once: the safety is lost. Put it inside |
| `from orders import services` at the top of `orders/tasks.py` | Tests passed (they import `services` first), but the worker imports `tasks` first and crashed. Check what the **worker** imports, not just pytest |
| Example leftovers: `hold`, `bookings/services.py`, "Someone paid for it" | Ctrl+F every example word after pasting; comments lie longer than code |
| Beat showed nothing after `crontab(minute=0)` → `crontab()` | Beat read the settings at startup; the file was saved 6 minutes later. Worker and Beat have **no autoreload** |
| `crontab(\n =0)` left half-edited | A syntax error in `settings.py` stops Django, pytest, the worker and Beat. Run `pytest -q` before committing |

## Commands

```powershell
docker start rko-redis
celery -A config worker -l info --pool=solo
celery -A config beat -l info
celery -A config call orders.tasks.cancel_stale_orders
celery -A config call reports.tasks.send_weekly_sales_report
python manage.py shell -c "from orders.tasks import cancel_stale_orders; print(cancel_stale_orders.delay())"
pytest -q orders/tests/test_stale_orders.py reports/tests/test_weekly_report.py
pytest -q
```

## Coming later (things to remember)

- **Questions for the team:**
  - Which broker (Redis, RabbitMQ, a cloud queue)? This is the open `PLAN.md` box.
  - Where does Beat run? It should be exactly one process, usually its own single-replica container.
  - Schedule in settings or `django-celery-beat` (in the DB, editable in the admin)?
  - Do they run a result backend, and Flower (Celery's dashboard) for monitoring?
- **The password reset email is still sent inside the request** (`accounts/services.py`). Moving it to a task with `on_commit` also fixes the timing leak noted in Phase 3: a known email answers slower than an unknown one.
- **An automatic cancel tells nobody.** A "your order was canceled because it wasn't confirmed" email would be one more task queued with `on_commit` from `cancel_stale_orders`.
- **Missed runs:** if Beat is down for 5 hours, it catches up **once**, not five times. That's fine for idempotent jobs; keep them that way.
- **Restarting by hand** after every code change is easy to forget. In development a file-watcher can restart the worker; in production a deploy restarts it.
- **Small tidy-up:**
  - In `orders/tasks.py`: two blank lines above `@shared_task`, no space in `services.cancel_stale_orders ()`, the reason in the `# Imported here, not at the top` comment (`services.py` imports this module), and a newline at the end of the file.
  - In `orders/services.py`: a blank line between `from datetime import timedelta` and the Django imports.
- **README:** the status line still says "Celery: order emails in a background task (in progress)", and "About 560 tests".
