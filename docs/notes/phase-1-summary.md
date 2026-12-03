# Phase 1 summary: project skeleton

Finished 2026-12-01. Settings, environment variables, Postgres, a custom user, a shared base model, and the first test.

## Commits

| Commit | What |
| --- | --- |
| `b0e3842` | Initial Django project setup (`django-admin startproject config .`) |
| `010d363` | Domain apps created and registered in `INSTALLED_APPS` |
| `76fb68d` | Settings read from `.env` with django-environ; database switched to Postgres |
| `9dd597f` | Custom `User` model with `role`, first migration |
| `ca3d15b` | Abstract `BaseModel` with `created_at`, `updated_at`, `status` |
| `b753576` | `pytest.ini` and the first test |
| `250fe7c` | Phase 1 ticked in `PLAN.md` |

## What exists now

### Project and apps

```text
config/      settings.py, urls.py   (= Program.cs + appsettings.json)
common/      BaseModel               (shared kernel)
accounts/    User
catalog/  cart/  orders/  reviews/  reports/
```

One app per domain. `INSTALLED_APPS` is split into `DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS`, so it's clear where each app comes from.

### Settings and secrets

- `environ.Env()` + `read_env(BASE_DIR / '.env')` loads `.env` into settings.
- `SECRET_KEY`, `DEBUG` and `DATABASE_URL` come from `.env`. Nothing secret is in `settings.py`.
- `.env` is in `.gitignore`. `.env.example` is committed, with placeholder values, so others know what to set.
- `DATABASES = {'default': env.db('DATABASE_URL')}`: a single URL instead of a dictionary of host, port, user, and so on.

### Postgres in Docker

| Fact | Why it matters |
| --- | --- |
| Container `rko-db`, volume `rko-db-data`, database `rko_store` | The volume keeps the data when the container is removed |
| `DATABASE_URL` uses **`127.0.0.1`, not `localhost`** | `localhost` tries IPv6 (`::1`) first, the container only listens on IPv4, and Django waits until it times out |
| The Windows PostgreSQL 19 service is set to **Manual/stopped** | Otherwise it takes port 5432 |
| If Django commands hang, run `docker ps` | `rko-db` may still be starting after Docker Desktop launches |

### `accounts.User`

```text
User(AbstractUser)
  + full_name, city, street   (CharField, blank=True → optional)
  + role                      (TextChoices: customer / admin / superadmin, default customer)
```

- `AUTH_USER_MODEL = 'accounts.User'` was set **before the first `migrate`**. Changing the user model after the first migration is very painful in Django, because every auth table and foreign key already points at the old one.
- `accounts/admin.py` subclasses Django's `UserAdmin` (imported as `BaseUserAdmin`) and adds a "Profile" fieldset, a role filter, and search by full name.
- `User.objects` is Django's built-in `UserManager`: `create_user()` hashes the password, the equivalent of Identity's `userManager.CreateAsync(user, password)`.
- **Still undecided:** how `is_superuser` and `role` relate. `createsuperuser` makes a user with `role = customer`. Planned for Phase 3 or 7.
- **Not the same thing:** `user.is_active` is Django's built-in "can log in" flag (it's for block/unblock in Phase 7). It's unrelated to `BaseModel.status`.

### `common.BaseModel`

```text
BaseModel (abstract = True → no table; children copy the fields)
  status       CharField + TextChoices (active / inactive), default active
  created_at   auto_now_add=True   → set once, on the first save
  updated_at   auto_now=True       → set on every save()
```

Compared with AY Shop's C# `BaseModel`:

| AY Shop | RKO-Store | Why |
| --- | --- | --- |
| `Status` int enum (`Active = 1`, `Inactive = 2`) | `TextChoices` (`'active'`, `'inactive'`) | Readable in the database, same style as `User.role` |
| No default status → new rows got `0` | `default=Status.ACTIVE` | AY Shop's new categories were hidden until toggled once |
| `CreatedAt` never set → `0001-01-01` | `auto_now_add=True` | Set automatically |
| No `UpdatedAt` | `updated_at` with `auto_now=True` | Needed for auditing later. Note that `.update()` on a queryset does **not** set it |

### Testing

```ini
# pytest.ini
[pytest]
DJANGO_SETTINGS_MODULE = config.settings
python_files = test_*.py
```

The first test is `accounts/tests/test_models.py::test_new_user_role_defaults_to_customer`. It needs `@pytest.mark.django_db` to be allowed to use the database.

## Concepts, compared with .NET

| Django | .NET |
| --- | --- |
| `config/settings.py` + `.env` | `appsettings.json` + user secrets / environment variables |
| `INSTALLED_APPS` | Registering projects/assemblies and services in `Program.cs` |
| `AbstractUser` + `AUTH_USER_MODEL` | `IdentityUser` → `ApplicationUser` + `AddIdentity<ApplicationUser>` |
| `TextChoices` | An `enum`, stored as text |
| `class Meta: abstract = True` | An abstract base entity with no `DbSet` |
| Field options (`blank`, `null`, `default`) | Data Annotations / Fluent API on a property |
| `makemigrations` / `migrate` | `dotnet ef migrations add` / `dotnet ef database update` |
| `@pytest.mark.django_db` | A test that's allowed to use the test database |

## Commands

```bash
source .venv/Scripts/activate          # Git Bash  (PowerShell: .venv\Scripts\Activate.ps1)
docker ps                              # is rko-db up?
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
pytest
```

## Still open (questions for the team)

- pytest or Django's `TestCase`?
- Libraries they always use (drf-spectacular, django-filter, factory-boy, ruff…)? `factory-boy` is in the plan but not in `requirements.txt`.
- How do they connect `is_superuser`/`is_staff` and roles? Do they use Groups?
