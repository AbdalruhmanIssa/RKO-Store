# Phase 3 summary: Auth (email login, JWT, register, roles, /me/, password reset)

Finished 2026-12-07. 104 new tests (254 in total). This ticks every Phase 3 box in `PLAN.md`, so **Phase 3 is done**.

Phase 3 is the first phase where most of the work is **configuring and extending Django's built-in auth** rather than writing models: the custom user's login field, simplejwt's views, Django's password validators, its token generator and its mail API. The skill is knowing what already exists and plugging into it.

## Commits

| Commit | Step |
| --- | --- |
| `32a5f5f` | 1: log in with `email` (`USERNAME_FIELD`, unique email, migration `0002_alter_user_email`) |
| `265b68e` | 2: JWT login + refresh endpoints; JWT becomes the auth class, anonymous admin requests now 401 |
| `b7f1ace` | 3: register (customer role forced, lowercase email, Django's password validators) |
| `f885bba` | 4: `IsCustomer` permission + `GET/PATCH /api/auth/me/` |
| `a498ef4` | 5: forgot password: email a reset link (always 200) |
| `7c5b53c` | 6: reset password with an expiring, one-time link |

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Login field | `email` (`USERNAME_FIELD = 'email'`, `email` unique, `REQUIRED_FIELDS = ['username']`) | Same as AY Shop; `username` stays as a display name |
| Token type | simplejwt, access 15 min / refresh 7 days, no rotation, no blacklist | Short access tokens limit the damage of a leaked one; no logout yet |
| Blocked user | `is_active = False` | `ModelBackend`, simplejwt's `CHECK_USER_IS_ACTIVE` and the refresh view all reject it: no extra code |
| Register role | always Customer (`role` read-only, the service forces it) | Admins are made by a SuperAdmin in Phase 7 |
| Register response | the profile, **no tokens** | The client logs in next; one way to get tokens |
| Email case | stored lowercase; duplicates checked with `iexact` | `Bob@x.com` and `bob@x.com` are one person |
| `IsCustomer` | role Customer only (admins → False) | Strict; used by the cart in Phase 4 |
| `/me/` | GET + PATCH only; `full_name`, `city`, `street` editable | Email, username, role and password change elsewhere (or never) |
| `/me/` service | none | No business rule yet; add one when a rule appears |
| Reset method | **Django's `PasswordResetTokenGenerator` link** (uid + token), not AY Shop's 4-digit code | Nothing stored in the database; one-time and expiring for free |
| Link lifetime | `PASSWORD_RESET_TIMEOUT = 15 * 60` | Short, like the access token |
| Forgot response | always 200 with the same body (unknown or blocked email → no email) | No user enumeration |
| Bad reset link | one code, `invalid_link`, for broken, expired, used, other user's or blocked | Same reason: don't tell an attacker which part was wrong |
| Throttling | deferred to Phase 8 | login, register and forgot all need it |

## The finished endpoints

| Request | Who | Result |
| --- | --- | --- |
| `POST /api/auth/login/` `{email, password}` | Anyone | 200 `{access, refresh}`; wrong password **or** unknown email → the same 401; blocked → 401 |
| `POST /api/auth/refresh/` `{refresh}` | Anyone | 200 `{access}`; an access token sent as refresh → 401; blocked user → 401 |
| `POST /api/auth/register/` | Anyone | 201 with `id, email, username, role, full_name, city, street` (never the password); `role` in the body is ignored |
| `GET /api/auth/me/` | Logged in | 200, the caller's own profile; anonymous → 401 |
| `PATCH /api/auth/me/` | Logged in | 200; only `full_name`, `city`, `street` change; PUT / DELETE → 405 |
| `POST /api/auth/password/forgot/` `{email}` | Anyone | Always 200 `"If this email is registered, ..."`; the email only goes to an active, known user |
| `POST /api/auth/password/reset/` `{uid, token, new_password}` | Anyone | 200; bad link → 400 `non_field_errors` (`invalid_link`); weak password → 400 under `new_password` and the link still works |
| Any admin URL | Anonymous / customer | **401** / 403 |

## Where everything lives

```text
config/settings.py        REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES'] = [JWTAuthentication]
                          SIMPLE_JWT (15 min / 7 days), PASSWORD_RESET_TIMEOUT, FRONTEND_URL (from .env)
                          MAILERS: console backend (the email is printed in the runserver terminal)
.env.example              FRONTEND_URL=http://localhost:3000
config/urls.py            path('api/auth/', include('accounts.urls'))
common/
    permissions.py        IsAdminRole, IsCustomer
accounts/
    models.py             User: USERNAME_FIELD = 'email', unique email, REQUIRED_FIELDS = ['username']
    migrations/           0002_alter_user_email
    serializers.py        RegisterSerializer, ProfileSerializer, ForgotPasswordSerializer, ResetPasswordSerializer
    services.py           register_user, request_password_reset, user_from_reset_link, reset_password
    views.py              RegisterView, MeView, ForgotPasswordView, ResetPasswordView
    urls.py               login, refresh, register, me, password/forgot, password/reset
    tests/
        conftest.py                       make_reset_link(user, minutes_ago=0)
        test_models.py                    8: email login, unique + required email, createsuperuser
        test_auth_api.py                 16: login, 401s, lifetimes, refresh, blocked users
        test_services.py                  4: register_user
        test_register_api.py             13: register, validation, password rules
        test_me_api.py                   12: GET / PATCH, read-only fields, 405s
        test_password_reset_services.py  22: the email + link, link checks, expiry, reset
        test_password_forgot_api.py       8: always 200, no enumeration
        test_password_reset_api.py       14: success, bad links, weak password, end to end
common/tests/test_permissions.py          8: IsCustomer / IsAdminRole for every role
```

---

## Step 1: Email as the login field

- `USERNAME_FIELD` is the **login field**, not "the username column". Think of it as `LOGIN_FIELD`. It's what `authenticate()`, `createsuperuser` and simplejwt ask for.
- `REQUIRED_FIELDS` is only used by `createsuperuser`, and it must **not** contain `USERNAME_FIELD` (system check `auth.E002`).
- The login field must be `unique=True` (`auth.E003`). Changing it needs a migration.
- .NET: Identity's `options.User.RequireUniqueEmail = true` + signing in with `FindByEmailAsync`.

## Step 2: JWT with simplejwt

```python
REST_FRAMEWORK = {'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework_simplejwt.authentication.JWTAuthentication']}
SIMPLE_JWT = {'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15), 'REFRESH_TOKEN_LIFETIME': timedelta(days=7)}
```

- `TokenObtainPairView` / `TokenRefreshView` are ready-made views. You only route them (= `AddJwtBearer` + a token controller you didn't have to write).
- **Authentication vs permission.** Authentication answers "who are you?"; permission answers "are you allowed?".
  - No credentials → **401**, with a `WWW-Authenticate: Bearer` header.
  - Logged in but not allowed → **403**.
  - That's why the anonymous admin tests changed from 403 to 401 once JWT became the first auth class.
- The access token holds `user_id`. Every request loads that user, so a blocked user's token stops working at once (`CHECK_USER_IS_ACTIVE`).
- A refresh token can't be used as an access token, and the reverse is rejected too (`token_type` claim).

## Step 3: Register

- **Explicit field beats `extra_kwargs`.** `email = serializers.EmailField()` is declared, so `extra_kwargs['email']` would be ignored. `extra_kwargs` only changes fields that `ModelSerializer` generates.
- `validate_email` checks `email__iexact`. The model's `unique=True` alone is case-sensitive.
- `validate()` runs Django's `AUTH_PASSWORD_VALIDATORS` with an **unsaved** `User(...)`, so "too similar to the username" works before the row exists.
- `validate_password` raises **Django's** `ValidationError`, not DRF's. `serializers.as_serializer_error(exc)` converts it, and the errors are re-raised under `'password'`.
- The service forces `role=CUSTOMER` and lowercases the email. The view's `perform_create` sets `serializer.instance` so the 201 is built from the saved user (same as `create_product`).
- `authentication_classes = []` on a public endpoint: a stale or broken Bearer token in Postman can't turn the request into a 401.

## Step 4: `IsCustomer` and `/me/`

- A permission is a class with `has_permission(request, view)` returning a bool (= an `AuthorizationHandler` / `[Authorize(Roles="Customer")]`).
- `request.user` is an `AnonymousUser` when nobody is logged in. It has `is_authenticated = False` but no `role`, so check `is_authenticated` **first**.
- Unit-testing a permission needs no database and no HTTP: `rf.get('/')` + an unsaved `User(role=...)`.
- `@pytest.mark.parametrize` = xUnit `[Theory]` + `[InlineData]`.
- **The `/me/` pattern:** `RetrieveUpdateAPIView` + `get_object()` returning `self.request.user`. There's no `<id>` in the URL, so no one can read someone else's profile.
- `http_method_names = ['get', 'patch']` turns PUT and DELETE into 405.
- No service: the default `perform_update` → `serializer.save()` → `ModelSerializer.update()` is a setattr loop + `save()`. Add a service the moment a rule appears.
- The abstraction ladder: `APIView` → `generics.*APIView` → `ModelViewSet` (= a raw controller action → a scaffolded controller).

## Step 5: Forgot password

- **A plain `serializers.Serializer` is an input DTO**: just fields and validation, no model.
- `APIView` with a `post()` method is the hand-written controller action. Use it when no generic view fits (nothing is created, listed or updated).
- The link: `{FRONTEND_URL}/reset-password/<uid>/<token>/`.
  - `uid = urlsafe_base64_encode(force_bytes(user.pk))` hides the raw id in the URL.
  - `token = default_token_generator.make_token(user)`.
- `.filter(...).first()` returns `None` when there's no match (= `FirstOrDefault`). `.get()` raises (= `Single`).
- `send_mail(subject, message, from_email, recipient_list)`. `from_email=None` uses `DEFAULT_FROM_EMAIL`.
- Email backends:
  - console in dev: the email is printed in the `runserver` terminal.
  - locmem in tests: the `mailoutbox` fixture is the list of sent emails.
- **User enumeration:** if forgot answered 404 for unknown emails, anyone could test which emails have accounts. So the response is always the same.

## Step 6: Reset password

### How Django's reset token works
`PasswordResetTokenGenerator` makes `<timestamp in base36>-<32 hex chars>`. The hex part is an HMAC (signed with `SECRET_KEY`) over:

| Input | Effect |
| --- | --- |
| `user.pk` | another user's uid fails |
| `user.password` (the hash) | the link stops working once the password changes: **one use** |
| `user.last_login` | logging in also kills old links |
| `user.email` | changing the email kills old links |
| the timestamp | older than `PASSWORD_RESET_TIMEOUT` → rejected |

Nothing is stored in the database. It's like ASP.NET Identity's `GeneratePasswordResetTokenAsync`, which also uses the security stamp.

### Decoding a link safely
```python
try:
    pk = urlsafe_base64_decode(uid).decode()
    user = User.objects.get(pk=pk, is_active=True)
except (TypeError, ValueError, OverflowError, User.DoesNotExist):
    return None
```
That's the same `except` list as Django's own `PasswordResetConfirmView.get_user`. It covers garbage base64, non-numeric ids, huge numbers and unknown users.

### Passing the user from the serializer to the view
`validate()` checks the link and the password, then sets `attrs['user'] = user`. The view reads `serializer.validated_data['user']` and calls `reset_password(user, new_password)`. The link is checked **first**, because the password validators need to know whose password it is.

### Errors in the right place
- A string `ValidationError` raised in `validate()` goes under `non_field_errors`. That's right for a bad link.
- A Django `ValidationError` from `validate_password` would also land there. Catch it and re-raise it as `{'new_password': errors}`.
- A rejected password doesn't use up the link: nothing was saved.

### Faking time in a test
`make_reset_link(user, minutes_ago=16)` patches `default_token_generator._now` inside `monkeypatch.context()` while the token is made, so the token looks 16 minutes old. Django's own tests do the same.

### `set_password`
`user.set_password(raw)` hashes; then `user.save(update_fields=['password'])` writes only that column. Assigning `user.password = raw` would store plain text, and login would fail.

---

## Mistakes made along the way, and the lessons

| What happened | Lesson |
| --- | --- |
| `REQUIRED_FIELDS = ["email"]` copied from Django's source → `auth.E002` | The login field is never in `REQUIRED_FIELDS` |
| `username = models.CharField(..., unique=True)` copied with the `...` → "Cannot serialize: Ellipsis" | `...` is a real Python value (Ellipsis); never paste it |
| `accounts/urls.py` copied the library example (`OpeningHoursView`, full `/api/auth/login/` paths, `TokenVerifyView` for refresh) | `include()` adds the prefix; read every name you paste |
| Register: `CharField(max_length=20)` for email, `write_only` on email, `{'pin': errors}`, exact `email=` | Translate the example: field type, field name, error key, lookup |
| `extra_kwargs` on a declared field did nothing | `extra_kwargs` only affects generated fields |
| Step 4 tests landed in the step 3 commit | `git status` before every commit; `git reset --soft HEAD~2` to redo unpushed commits |
| PATCH `admin/categories/` → 405 | Update and delete are on the detail URL: `admin/categories/<id>/` |
| Forgot: `/sign-in/` path, `mid`, "Click to sign in" | The **fourth** step in a row with example leftovers: after pasting, Ctrl+F for the example's words |
| `ForgotPasswordView(data=...)` inside its own `post()` | The view builds a **serializer**: `ForgotPasswordSerializer(data=request.data)` |
| `serializers.EmailField` and `ResetPasswordView.as_view` without `()` | A class is not an instance, and a method is not its result: `EmailField()`, `as_view()` |
| `reset_password` set `user.wants_newsletter = False` | The new password goes through `set_password()` |
| The view passed the user twice to `reset_password` | Match the call to the signature: `reset_password(user, new_password)` |
| `validate_password` not wrapped → errors under `non_field_errors` | Convert Django's `ValidationError` and put it under the field |
| Postman reset → `invalid_link` with a valid link | The token was copied 2 characters short (30 of 32 hex). Copy the whole link; a long line can wrap |
| Hundreds of setup errors once | Two `pytest` runs at the same time share the test database. Run one at a time |

The two patterns to watch: **untranslated example leftovers** (steps 2, 3, 5) and **a missing `()`** (steps 5, 6).

## Commands

```bash
python manage.py makemigrations accounts
python manage.py migrate
python manage.py check
python manage.py runserver          # forgot-password emails print here
pytest -q
pytest -q accounts
```

## Coming later (things to remember)

- **Tokens survive a password reset.** An access token works for up to 15 minutes. A refresh token can mint new ones for up to 7 days, because nothing checks the password change. Fix in Phase 7: simplejwt's `token_blacklist` app (also gives a real logout), or a "tokens valid after" timestamp on the user. Blocking already works at once (`is_active`).
- **No logout.** Same fix: the blacklist app + `TokenBlacklistView`.
- **Throttling (Phase 8).** login, register and forgot need DRF throttles (`AnonRateThrottle` / `ScopedRateThrottle`) against brute force and email spam.
- **Forgot can still leak by timing.** A known email sends an email, so the request is slower. Moving the send into a Celery task (Phase 5.5) makes both cases equally fast.
- **The frontend page doesn't exist.** `/reset-password/<uid>/<token>/` is where a React/Angular page would POST to `/api/auth/password/reset/`. For now, copy uid and token from the console email into Postman.
- **Real email.** Swap the console backend for SMTP (or a provider) in `MAILERS`, with the credentials in `.env`.
- **`IsCustomer` has no endpoint yet.** The cart (Phase 4) is the first user.
- **`role` vs `is_superuser`** are still separate: a `createsuperuser` account has role Customer. Decide in Phase 7.
- **Small style nit:** `PASSWORD_RESET_TIMEOUT =15*60` → `PASSWORD_RESET_TIMEOUT = 15 * 60`, next to `MAILERS`.
- **Questions for the team:** simplejwt or something else? Token lifetimes? Blacklist / logout? Reset by link or by code?
