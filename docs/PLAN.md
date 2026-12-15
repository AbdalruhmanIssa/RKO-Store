# RKO-Store: Django Learning Plan

Nov 30, 2026 · @Abood

Build RKO-Store, a Django REST Framework rebuild of AY Shop, one feature at a time, test-first, organized by domain the way the new team works. The C# version is the spec; Django is the thing you learn.

## How we work

Every feature follows the same loop. Pace: one step every 1–2 days, about 1–2 hours a day, so the whole plan takes 5–6 weeks.

1. **Read the C# version** of the feature in AY Shop (model, service, controller). That's your spec.
2. **Write the test first** (pytest + DRF `APIClient`). Run it and watch it fail (red).
3. **Write the least code that passes**: model, then migration, serializer, view, URL (green).
4. **Clean it up** with the tests still green: move logic into `services.py`, rename, remove duplication (refactor).
5. **Commit it yourself** with a clear message.

Three rules:

- **You write first, I review.** Try it, then paste your code or the error and ask. Ask me for full code only after you've been stuck for 30+ minutes.
- **One app per domain (DDD).** `catalog`, `cart`, `orders` and so on. Code for a feature stays inside its app, and views stay thin: business rules go in `services.py`.
- **The official docs win.** If I and the Django/DRF docs disagree, trust the docs and tell me. At work, the team's style wins over both.

## Setup

Install these once on your Windows laptop. Run every command in Git Bash.

| Tool | Why | Check it works |
| --- | --- | --- |
| Python 3.12 or newer | Runs Django | `python --version` |
| PostgreSQL (Docker, or the Windows installer) | Same DB as your team | `psql --version` or `docker ps` |
| VS Code + Python extension | Editor, debugger | Open a `.py` file and pick the `.venv` interpreter |
| Git + a new GitHub repo `RKO-Store` | Daily commits | `git remote -v` |
| Postman or Bruno | Call your API by hand | Hit `/api/` and see a response |

First-day commands:

```bash
mkdir RKO-Store && cd RKO-Store
python -m venv .venv && source .venv/Scripts/activate
pip install django djangorestframework djangorestframework-simplejwt \
            "psycopg[binary]" django-environ pillow \
            pytest pytest-django pytest-cov factory-boy
pip freeze > requirements.txt
django-admin startproject config .

# Postgres in Docker (skip if you installed it locally)
docker run -d --name ayshop-db -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=ayshop -p 5432:5432 postgres:16
```

```ini
# pytest.ini
[pytest]
DJANGO_SETTINGS_MODULE = config.settings
python_files = test_*.py
```

Add a `.gitignore` with `.venv/`, `.env`, `__pycache__/` and `media/` before the first commit. Secrets go in `.env`, never in `settings.py`.

## Target structure

AY Shop's three layer projects (PL/BLL/DAL) become five domain apps. Each app owns its models, services, API and tests.

```text
RKO-Store/
    config/                 # settings.py, urls.py  (= Program.cs + appsettings)
    common/                 # BaseModel with status + created_at, shared permissions
    accounts/               # User, register/login/JWT, roles, block/unblock, password reset
    catalog/                # Category, Brand, Product, ProductImage
    cart/                   # CartItem
    orders/                 # Order, OrderItem, checkout, Stripe, status changes
    reviews/                # Review
    reports/                # admin reports (later)
    manage.py
    pytest.ini
```

Every app has the same shape:

```text
catalog/
    models.py        # entities                      (= DAL/Models)
    services.py      # business rules                (= BLL/Services)
    serializers.py   # request/response shapes       (= DTOs)
    views.py         # thin API layer                (= PL/Controllers)
    permissions.py   # IsAdminRole, IsCustomer       (= [Authorize(Roles=...)])
    urls.py
    admin.py
    tests/
        test_models.py
        test_api.py
```

| AY Shop (C#) | Django app | Notes |
| --- | --- | --- |
| `ApplicationUser` + `AccountController` | `accounts` | `AbstractUser` + `full_name`, `city`, `street`, `role` |
| `BaseModel` (Id, CreatedAt, Status) | `common` | Abstract model; `Status` becomes `TextChoices`; adds `updated_at` |
| `Category`, `Brand` + `ToggleStatus` | `catalog` | Admin CRUD + customer read-only |
| `Product`, `ProductImage` | `catalog` | Price, discount, quantity, main image + sub images |
| `Cart` | `cart` | Per-user, unique (user, product) |
| `Order`, `OrderItem`, `CheckOutService` | `orders` | Cash or Visa (Stripe) |
| `Review` | `reviews` | Rate 1–5, recalculates the product's `Rate` |
| `ReportsController` (`PdfProduct`) | `reports` | Later |

## Roadmap

Phases 0–8, plus 5.5 for background jobs, in order. Tick each task as it lands; a phase is done when all its tests pass.

### Phase 0: Warm-up (days 1–3)

Learn: just enough Django to start the project without getting stuck.

- [x] Finish the Mosh video (skip the templates chapter)
- [x] Official Django tutorial, parts 1–2
- [ ] Official DRF tutorial, parts 1–6

### Phase 1: Project skeleton (week 1)

Learn: settings, env vars, Postgres, custom user, the first test.

- [x] Create the project and apps from "Target structure"; register them in `INSTALLED_APPS`
- [x] `.env` + django-environ; `DATABASES` points at Postgres
- [x] `accounts.User(AbstractUser)` with `full_name`, `city`, `street`, `role` (Customer / Admin / SuperAdmin); set `AUTH_USER_MODEL` **before the first migrate**
- [x] `common.BaseModel`: abstract, with `created_at`, `updated_at` and `status` (Active / Inactive)
- [x] First test: create a user, assert its role defaults to Customer. Run `pytest` and get green

### Phase 2: Catalog (week 2)

Learn: ModelSerializer, ViewSets, routers, permissions, filtering, pagination.

- [x] `Category`: admin CRUD + `toggle-status` action; customers only see Active ones
- [x] `Brand`: same as Category, plus `main_image` (`ImageField`)
- [x] `Product` + `ProductImage`: price, discount, quantity, category, optional brand, sub images
- [x] Customer endpoints are read-only (`ReadOnlyModelViewSet`); admin endpoints need `IsAdminRole`
- [x] Product list: search by name, filter by category/brand, order by price, paginate
- [x] Tests: a customer can't create a product (403); an inactive category is hidden; product detail returns its images

### Phase 3: Auth (week 2–3)

Learn: simplejwt, custom serializers, sending email.

- [x] Register (customer role by default) and login returning JWT access + refresh
- [x] Role permission classes: `IsCustomer`, `IsAdminRole` (Admin or SuperAdmin)
- [x] Forgot password (email a one-time reset link, not a code) and reset password; use Django's console email backend for now
- [x] Tests: wrong password returns 401; expired reset link is rejected; a blocked user can't log in

### Phase 4: Cart (week 3)

Learn: per-user querysets, unique constraints, custom actions.

- [x] `CartItem(user, product, count)` with a unique (user, product) pair
- [x] Add to cart (adds to the count if already there), list with line totals and cart total, change count, remove, clear
- [x] Can't add more than the product's quantity in stock
- [x] Tests: two users never see each other's carts; adding the same product twice gives count 2

### Phase 5: Orders and checkout (week 4)

Learn: service layer, `transaction.atomic()`, calling an external API, mocking it in tests.

- [x] `Order` (status Pending / Canceled / Approved / Shipped / Delivered, payment method Cash / Visa, total, tracking) + `OrderItem` (price copied at checkout time). Cash only: Stripe was dropped
- [x] `orders/services.py: checkout(user, payment_method)`: one atomic transaction that turns the cart into an order, lowers stock and clears the cart. Cash only, so it is `checkout(user)`
- [x] Cash checkout end to end
- [ ] Visa: Stripe test mode Checkout Session + success endpoint (same as your `CheckOutService`)
- [x] Admin: list orders by status; change status (sets `shipped_date` when Shipped)
- [x] Order confirmation email
- [x] Tests: empty cart can't check out; stock drops after checkout; if something fails midway, nothing is saved; Stripe is mocked, never called for real (no Stripe: cash only)

### Phase 5.5: Background jobs with Celery (week 4–5)

Learn: task queues, workers, brokers, scheduled jobs. Your team uses Celery; it's the Django equivalent of Hangfire or an `IHostedService` worker.

- [x] Run Redis in Docker as the broker (`docker run -d --name rko-redis -p 6379:6379 redis:7`); `pip install celery redis`
- [x] `config/celery.py` + load it in `config/__init__.py`; start a worker with `celery -A config worker -l info` (on Windows add `--pool=solo`)
- [x] Move the order confirmation email into an `orders/tasks.py` `@shared_task`, and call it with `.delay()` after checkout commits (`transaction.on_commit`)
- [ ] Handle the Stripe webhook in a task, so the request returns fast
- [x] Celery Beat job: every hour, cancel orders left Pending/unpaid for 24h+ and return their stock
- [x] Bonus: Celery Beat emails the admins last week's sales report every Monday, with the PDF and Word files attached (`reports/tasks.py`)
- [x] Tests: call the task function directly (no worker needed); assert `.delay()` is called after checkout; the cancel job only touches old unpaid orders
- [ ] Ask the team which broker they use (Redis, RabbitMQ, or their cache tool) and match it

### Phase 6: Reviews (week 5)

Learn: validation in serializers vs services, aggregates.

- [x] Customers can review a product only after an order with it is Delivered; one review per product
- [x] Rate 1–5; recalculate the product's average `rate` after each review. `rate` and `reviews_count` are stored on the product, and `?ordering=-rate` sorts by them
- [x] Tests: a customer who never bought it gets 400; average updates correctly

### Phase 7: User management (week 5)

Learn: admin-only actions, object-level checks.

- [x] Admin: list users, view one, block/unblock, change role (only a SuperAdmin can create Admins). You manage only users below your own role; SuperAdmin can't be given through the API
- [x] Tests: an Admin can't promote someone to SuperAdmin; a blocked user's token stops working

### Phase 8: Polish (week 6)

Learn: what makes a project production-ready and team-ready.

- [x] Reports: product sales and order totals with `annotate` / `Sum` / `Count` (PDF export optional). Done with JSON, PDF and Word
- [x] Swagger docs with drf-spectacular
- [x] Test coverage at 80% or more (`pytest --cov`): 99% of the app code on 2026-12-10
- [x] GitHub Actions running pytest on every push (`.github/workflows/tests.yml`, with PostgreSQL 16, Tesseract and a missing-migration check)
- [x] README: what it is, how to run it, a screenshot of Swagger

### Bonus: audit log (useful for your job)

Your company's product is about data governance and compliance, so "who changed what, and when" matters there.

- [ ] An `AuditLog` model recording user, action, object, old/new values and time for admin changes (price, order status, user role)
- [ ] Record it from the services, not from signals, so it's explicit and testable
- [ ] Admin endpoint to read the log, filtered by user or object

### Bonus: object storage with Garage (S3-compatible, open source)

Learn: Django's storage API, S3 buckets and keys, private files with presigned URLs. Garage is a self-hosted, S3-compatible object store, so the same code works with AWS S3 (= swapping `IFileStorage` from local disk to Azure Blob / S3 in .NET).

- [x] Run Garage in Docker as a single node (`garage.toml` with the S3 API on port 3900 and `s3_region = "garage"`), then `garage layout assign` + `garage layout apply`, `garage bucket create rko-media`, `garage key create rko-app`, `garage bucket allow --read --write --owner rko-media --key rko-app`
- [x] `pip install "django-storages[s3]"` (brings boto3); point `STORAGES['default']` at `storages.backends.s3.S3Storage` with `endpoint_url`, `region_name='garage'`, path-style addressing and the key from `.env`. Keep the local `media/` folder when those env vars are missing (same switch as the SMTP mailer)
- [x] Brand and product images upload to the bucket; the existing `delete_brand` / `delete_product` services delete from the bucket with no code change (they only call the storage API)
- [x] A private bucket: files are only reachable through presigned URLs that expire (`querystring_auth`, `querystring_expire`)
- [x] Tests never call Garage: the test settings keep local / in-memory storage; one optional integration test, skipped unless Garage is running
- [ ] Ask the team which object store they use (AWS S3, MinIO, Garage, Azure Blob) and how they test file uploads

## Definition of done, and asking for help

A step is done when all of these are true:

- [ ] The tests were written first, and `pytest` is green
- [ ] Business rules live in `services.py`, not in views or serializers
- [ ] Customer vs admin permissions are tested, including the 401/403 cases
- [ ] Migrations are committed, and `python manage.py makemigrations --check` shows nothing new
- [ ] You can explain each new line, and how it maps to your C# version
- [ ] Committed and pushed (by you)

When you ask me something, send:

1. **The phase and task** ("Phase 4, add to cart")
2. **Your code**: the model, serializer, view or test involved
3. **The full error** or the failing test output
4. **The C# version** if it helps ("in AY Shop I did it like this...")
5. **What you want**: a hint, a review, or the answer

Useful questions to ask me, beyond "fix this":

- "How would a senior Django dev write this?"
- "Is this logic in the right layer?"
- "What test am I missing?"

## What I need from you

Answer these before Phase 1 and I'll adjust the plan. Ask a teammate about the work ones; they're quick questions.

- [x] **Docker:** is Docker Desktop installed, or should we use the Windows Postgres installer? (Docker Desktop; Postgres 16 runs as `rko-db`)
- [x] **Python:** what does `python --version` print? (3.15.2)
- [ ] **Team test tool:** do they use pytest or Django's built-in `TestCase`? (Use the same one here.)
- [ ] **Team auth:** simplejwt, DRF tokens, sessions, or something else?
- [ ] **Team libraries:** anything they always use (e.g. drf-spectacular, django-filter, factory-boy, ruff)?
- [x] **Stripe:** keep the Visa/Stripe step, or do cash-only checkout first? Cash only; Stripe dropped
- [x] **Time:** how many hours a day can you give this? I'll stretch or squeeze the weeks to match. (9 to 5 on Tue/Wed/Thu Dec 8–10, aiming to finish on Thursday)
