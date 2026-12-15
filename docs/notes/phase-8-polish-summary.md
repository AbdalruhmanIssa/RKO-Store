# Phase 8 summary: Polish (CI, README, Swagger screenshot)

Finished 2026-12-15. The two remaining Phase 8 boxes are ticked in `PLAN.md` (reports, Swagger docs and coverage were already done), so **Phase 8 is done**. Claude wrote this phase at my request.

## What was added

| File | What |
| --- | --- |
| `.github/workflows/tests.yml` | GitHub Actions: runs the whole test suite on every push and pull request |
| `docs/images/swagger.png` | Screenshot of Swagger UI at `/api/docs/` |
| `README.md` | Tests badge, the screenshot, reviews + user management in Features / Endpoints / Status, CI in "worth a look", setup now says to make yourself **Super Admin** |
| `.gitignore` | `.coverage` (written by `pytest --cov`) |

## The CI workflow, step by step

1. `ubuntu-latest` machine, plus a **PostgreSQL 16 service container** (the same image as `rko-db`). Its health check makes the job wait until Postgres accepts connections.
2. `env:` stands in for `.env`: a throwaway `SECRET_KEY` and a `DATABASE_URL` for that container. Nothing secret, so no GitHub secrets are needed. Everything else falls back to the defaults in `settings.py`: console emails, local `media/`, and no `S3_ENDPOINT_URL`, so the `garage` tests skip.
3. Python **3.15** (the same as the laptop's `.venv`), with pip's download cache.
4. `apt-get install tesseract-ocr`, so the real-OCR test (marker `ocr`) runs instead of skipping.
5. `pip install -r requirements.txt`.
6. `python manage.py makemigrations --check --dry-run`: fails if a model changed without its migration. This is the "migrations are committed" line of the definition of done, checked by a machine.
7. `pytest -q --cov --cov-report=term`. No Redis needed: the root `conftest.py` runs Celery tasks eagerly.

Before it went in, the same steps were run locally in a Linux `python:3.15-slim` container against a fresh `postgres:16`, with no `.env`, to make sure the suite doesn't depend on Windows or on the laptop's `.env`.

(= an Azure DevOps or GitHub Actions pipeline that runs `dotnet restore`, `dotnet ef migrations has-pending-model-changes` and `dotnet test` with a SQL Server service container.)

### After you push

- The first run starts by itself: open the repo's **Actions** tab.
- A red ✗ on a commit links straight to the failing step's log. Read it from the bottom up, like a local pytest failure.
- The badge at the top of the README shows the status of the latest run.
- Optional: in **Settings → Branches**, protect `main` and require the `pytest` check, so a red pull request can't be merged. This is how most teams use it.

## The screenshot

It was taken with headless Edge against `runserver`:

```powershell
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless=new --hide-scrollbars --window-size=1280,1242 --virtual-time-budget=15000 --screenshot=C:\dev\RKO-Store\docs\images\swagger.png http://127.0.0.1:8000/api/docs/
```

Run it again whenever the endpoint list changes a lot.

## What is still open in PLAN.md

| Item | Status |
| --- | --- |
| Stripe Checkout + webhook task | Dropped (cash only) |
| Bonus: audit log | Not started. The natural next step, now that orders, roles and blocking all go through services |
| Ask the team: test tool, auth, libraries, Celery broker, object store | For you to ask at work |
| Official DRF tutorial, parts 1–6 | For you |
| Definition of done boxes | A checklist per step, not tasks |
