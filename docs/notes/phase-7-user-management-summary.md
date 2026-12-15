# Phase 7 summary: User management (block, unblock, change role, object permissions)

Finished 2026-12-15. 64 new tests (745 in total): 50 in `accounts/tests/test_admin_user_api.py` and 14 in `accounts/tests/test_user_management_services.py`. This ticks every Phase 7 box in `PLAN.md`, so **Phase 7 is done**.

Claude wrote this phase end to end at my request, like Phase 6.

The Phase 7 lesson is **object-level permissions**. Until now every permission (`IsAdminRole`, `IsCustomer`) answered "may this user call this endpoint?" from `request.user` alone. Here the answer depends on the *target* too: an admin may block a customer but not another admin. DRF has a second hook for that, `has_object_permission`, which runs inside `get_object()` after the target is loaded.

## Not committed yet

A suggested split:

| Commit | What |
| --- | --- |
| 1 | `User.outranks()` + `IsSuperAdmin` / `CanManageUser` + the three services + `test_user_management_services.py` + the `superadmin_*` fixtures |
| 2 | `AdminUserViewSet`, the two serializers, `accounts/admin_urls.py`, `config/urls.py`, the enum names in `SPECTACULAR_SETTINGS`, `test_admin_user_api.py` |

No migration: `RANKS` and `outranks()` are plain Python, not fields.

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| What "blocked" means | `is_active = False` (Django's own flag) | Login (`ModelBackend`), refresh and every request (simplejwt's `JWTAuthentication`, `CHECK_USER_IS_ACTIVE=True`) already refuse inactive users. No new field, no token blacklist needed |
| Block for N days, like AY Shop's `LockoutEnd`? | No: blocked until unblocked | `PLAN.md` asks for block/unblock. A `blocked_until` field + a Beat job would be the next step if the team wants it |
| A blocked user's tokens | Stop working **on the next request** (401 `user_inactive`) | simplejwt loads the user from the DB on every request, so nothing waits for the 15-minute access token to expire |
| Who may manage whom | **Rank**: customer 0 < admin 1 < superadmin 2. You manage only users ranked **below** you | One rule covers "an admin can't block an admin", "nobody touches a SuperAdmin" and "you can't block or demote yourself" |
| Where that rule lives | `User.outranks(other)`, a pure model method (like `Order.can_change_to`), called by the `CanManageUser` permission | Testable without HTTP (8 parametrized cases), and the permission stays one line |
| Who may change roles | **SuperAdmin only** (`IsSuperAdmin`), and only for users below them | "Only a SuperAdmin can create Admins" |
| Which roles can be given | `customer` or `admin`. `superadmin` → **400** | SuperAdmins are made from the command line or the Django admin, never through the API |
| A demoted admin | Loses the admin endpoints **on the next request** | `IsAdminRole` reads `request.user.role`, which comes from the DB each time |
| Viewing a user | Any admin may view any user, including a SuperAdmin | Viewing isn't managing; `CanManageUser` is only on block / unblock / role |
| 403 or 404 for a user above you | **403** | Admins can list every user anyway, so hiding the id gains nothing (unlike another customer's cart line) |
| Order of checks on `PATCH role/` | Permission (`get_object()`) first, then the body | A user above you is a 403 even with a bad body |
| Create / update / delete | None (405) | Users register themselves; `Order.user` is `PROTECT`, so blocking is the "delete" |
| Block twice | 200 both times | The result is the same: blocked |
| Services | `block_user`, `unblock_user`, `change_role`, each `save(update_fields=[...])` | Writes only its own column, so a stale copy can't undo another change (tested) |
| Who checks permissions | The view (DRF permissions), not the services | The services are plain writes. If something other than the API calls them later (a Celery task), it must check `outranks()` itself |
| Swagger enum names | `UserRoleEnum` (all roles) and `AssignableRoleEnum` (customer/admin) in `ENUM_NAME_OVERRIDES` | Two different choice sets on fields named `role`; the schema test failed with a naming warning until they were named |

## The finished endpoints

| Request | Who | Result |
| --- | --- | --- |
| `GET /api/admin/users/?role=&is_active=&search=` | admin | 200, paginated, oldest first; `search` matches email, username or full name; 2 queries |
| `GET /api/admin/users/<id>/` | admin | 200 `{id, email, username, full_name, city, street, role, is_active, date_joined}` (no password, no staff flags) |
| `POST /api/admin/users/<id>/block/` | admin, target below them | 200 with the user (`is_active: false`) |
| `POST /api/admin/users/<id>/unblock/` | same | 200 with the user (`is_active: true`) |
| `PATCH /api/admin/users/<id>/role/` `{role}` | SuperAdmin, target below them | 200 with the user; `superadmin`, unknown or missing role → 400 |
| A target at or above your rank (or yourself) | | 403 |
| Unknown id | | 404 |
| `POST` list, `PUT` / `PATCH` / `DELETE` detail | | 405 |
| Any of them | anonymous / customer | 401 / 403 |

## Where everything lives

```text
config/urls.py              path('api/', include('accounts.admin_urls'))
config/settings.py          SPECTACULAR_SETTINGS['ENUM_NAME_OVERRIDES'] += UserRoleEnum, AssignableRoleEnum
common/permissions.py       + IsSuperAdmin, CanManageUser (has_object_permission -> request.user.outranks(obj))
accounts/
    models.py               User.RANKS, User.outranks(other)
    services.py             + block_user, unblock_user, change_role
    serializers.py          + AdminUserSerializer (output), ChangeRoleSerializer (input)
    views.py                + AdminUserViewSet (list, retrieve, block, unblock, change_role)
    admin_urls.py           router: admin/users  (basename 'admin-user'); urls.py is under api/auth/
    tests/conftest.py       + superadmin_user, superadmin_client (its own APIClient)
    tests/                  test_user_management_services.py, test_admin_user_api.py
```

## The .NET mapping

| Django | ASP.NET Core |
| --- | --- |
| `has_permission` | `[Authorize(Roles = "...")]` / a policy: about the caller only |
| `has_object_permission`, run by `get_object()` | Resource-based authorization: load the entity, then `IAuthorizationService.AuthorizeAsync(User, entity, "CanManage")` |
| `get_permissions()` switching on `self.action` | A different `[Authorize(Policy = ...)]` on each action |
| `is_active = False` | `LockoutEnd = DateTimeOffset.MaxValue` + `LockoutEnabled`, but checked on **every** request here, not only at sign-in |
| `filterset_fields` + `SearchFilter` | `.Where(...)` built from query-string parameters |

## Things to explain to yourself

1. Why does `CanManageUser` only need `has_object_permission`? What does `BasePermission.has_permission` return by default?
2. `list` and `retrieve` don't use `CanManageUser`. What would happen to the list if it did? (Hint: object permissions are not checked on lists in DRF.)
3. `test_a_blocked_users_access_token_stops_working` uses a real login instead of `force_authenticate`. Why would `force_authenticate` make that test pass for the wrong reason?
4. How would you stop the **Django admin site** from giving someone the SuperAdmin role? (Today any `is_staff` + `is_superuser` account can, through `/admin/`.)

## Still open around this phase

- Audit log (the bonus in `PLAN.md`): block, unblock and role changes are the obvious first things to record, from these services.
- Blocking doesn't touch the user's orders: a blocked customer's pending orders stay pending (the hourly job cancels them after 24 h).
