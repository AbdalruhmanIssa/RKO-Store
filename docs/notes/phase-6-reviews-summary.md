# Phase 6 summary: Reviews (delivered-only, one per product, stored average)

Finished 2026-12-15. 52 new tests (745 in total with Phase 7), all in `reviews/tests/`. This ticks every Phase 6 box in `PLAN.md`, so **Phase 6 is done**.

Unlike the earlier phases, Claude wrote this one end to end (models, tests, service, views) at my request, so the "explain each line" part of the definition of done is mine to do from this file.

The Phase 6 lesson is **where each check lives**. The serializer checks the *shape* of the input (a whole number from 1 to 5, a comment of at most 2000 characters). It needs only the request body. The service checks the *rules* (did this user receive this product? did they already review it?). Those need the database and must hold for every caller: the API, the Django admin, or a shell.

## Not committed yet

A suggested split:

| Commit | What |
| --- | --- |
| 1 | `Product.rate` + `reviews_count` (migration `catalog/0005_product_rate`), `Review` model (`reviews/0001_initial`), `reviews/tests/test_models.py` |
| 2 | `reviews/services.py` + `test_services.py` |
| 3 | The endpoint (`serializers.py`, `views.py`, `urls.py`, `config/urls.py`), `rate` on the product serializers, `?ordering=rate`, `admin.py`, `test_review_api.py` |

Run `python manage.py migrate` first: the two migrations are new.

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| When may a customer review? | Only with a **Delivered** order that contains the product | `PLAN.md` says Delivered. AY Shop checked *Approved*, but at that point the customer hasn't received anything yet |
| Two reviews of one product | **400** `already_reviewed` from the service, plus a `UniqueConstraint(user, product)` | The service gives a clean message; the constraint is the safety net (= a unique index in EF) |
| Rate outside 1–5 | **400** from the serializer, plus a `CheckConstraint` in the DB | Shape check, before any rule runs |
| Where the average lives | Stored on `Product` (`rate`, `reviews_count`) | Product lists stay at a fixed query count, and `?ordering=-rate` is a plain `ORDER BY`. Computing it per request would need an `annotate` on every product query |
| How it's recalculated | From scratch, `aggregate(Avg('rate'), Count('id'))`, after every add or delete | "Old average + new rate" drifts, and can't handle a delete |
| Rounding | 2 decimals, `ROUND_HALF_UP` (14 / 3 → 4.67) | Same as `final_price` |
| Two reviews of one product at the same moment | `select_for_update()` on the product row inside `atomic()` | They run one after the other, so each average includes the other review, and a double click can't pass the "already reviewed" check twice |
| Writing the average | `Product.objects.filter(pk=...).update(...)`, not `save()` | One `UPDATE`, and `updated_at` isn't touched: a review isn't an edit of the product |
| URL | `/api/products/<id>/reviews/`, nested under the product | The product comes from the URL; a `product` in the body is ignored |
| Who | GET: anyone. POST: `IsCustomer` (anonymous 401, admin 403) | Reviews are public; only customers buy things |
| Hidden or unknown product | **404** for GET and POST | Same `Product.objects.visible()` as the product endpoints |
| Name shown | `user_name` = full name, or the username if there's none. **Never the email** | The list is public |
| Edit / delete through the API | None (AY Shop had none either) | Fewer rules for now. The Django admin can delete (moderation), and its delete goes through `services.delete_review`, so the average is recalculated |
| Admin site | View + delete only | Nobody edits a customer's words, and an add would skip the service |
| Error format | `ValidationError({'product': [...]}, code=...)`: `not_delivered` / `already_reviewed` | Same style as the cart and orders services |

## The finished endpoints

| Request | Result |
| --- | --- |
| `GET /api/products/<id>/reviews/` | 200, paginated `{count, next, previous, results: [{id, user_name, rate, comment, created_at}]}`, newest first; 3 queries however many reviews |
| `POST /api/products/<id>/reviews/` `{rate, comment?}` | 201 with the review; never received it → 400 `product` (`not_delivered`); second review → 400 `product` (`already_reviewed`); rate missing, 0, 6, 4.5 or `"five"` → 400 `rate` |
| Either, on a hidden or unknown product | 404 |
| POST as anonymous / admin | 401 / 403 |
| `GET /api/products/` and `/api/products/<id>/` | now include `rate` (`"4.50"`) and `reviews_count`; `?ordering=-rate` = best rated first |
| `GET/PATCH /api/admin/products/...` | shows `rate` and `reviews_count`, read-only |

## Where everything lives

```text
config/urls.py              path('api/', include('reviews.urls'))
catalog/
    models.py               Product.rate (0-5, 2 decimals) + reviews_count, CheckConstraint product_rate_0_5
    migrations/             0005_product_rate
    serializers.py          rate, reviews_count on ProductSerializer and AdminProductSerializer (read-only)
    views.py                ordering_fields += 'rate'
reviews/
    models.py               Review(user, product, rate, comment, created_at), unique (user, product), rate 1-5
    migrations/             0001_initial
    services.py             add_review, delete_review, has_received, update_product_rate
    serializers.py          ReviewSerializer (rate 1-5 in, user_name out)
    views.py                ProductReviewListView (ListCreateAPIView, permissions per method)
    urls.py                 products/<int:product_pk>/reviews/  (name 'product-reviews')
    admin.py                read + delete through the service
    tests/                  test_models.py, test_services.py, test_review_api.py, test_admin.py
```

## The .NET mapping

| Django | .NET / EF Core |
| --- | --- |
| `Order.objects.filter(user=u, status=DELIVERED, items__product=p).exists()` | `db.Orders.AnyAsync(o => o.UserId == u && o.Status == Delivered && o.Items.Any(i => i.ProductId == p))` |
| `Review.objects.filter(product=p).aggregate(average=Avg('rate'), count=Count('id'))` | `.GroupBy(...).Select(g => new { Average = g.Average(r => r.Rate), Count = g.Count() })` in one query |
| `Product.objects.filter(pk=...).update(rate=...)` | `ExecuteUpdateAsync(s => s.SetProperty(p => p.Rate, ...))` (EF 7+) |
| `select_for_update()` inside `transaction.atomic()` | `WITH (UPDLOCK, ROWLOCK)` inside a transaction |
| `get_permissions()` returning different classes per method | `[AllowAnonymous]` on the GET action, `[Authorize(Roles = "Customer")]` on the POST |
| `generics.ListCreateAPIView` | A controller with one `[HttpGet]` and one `[HttpPost]` on the same route |
| `SerializerMethodField` + `get_user_name` | A computed property on the response DTO, filled when mapping |

## Things to explain to yourself

1. Why does `add_review` lock the **product** row and not a review row? (There's no review row to lock yet.)
2. Why `Decimal(str(average))` instead of `Decimal(average)`? Try `Decimal(4.666666666666667)` in the shell.
3. `test_list_query_count_is_fixed` expects 3 queries. Which three? Remove `select_related('user')` and run it again.
4. What happens to the average if someone deletes a review from `psql` instead of the admin? (It goes stale until the next review: the stored number is only kept right by the service.)
