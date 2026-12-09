'''Phase 5, step 1 (yours): Order.can_change_to(new_status), the status rule.

    pending ──► approved ──► shipped ──► delivered
       │            │
       └──► canceled ◄┘

Exactly 5 moves are allowed. Canceled and Delivered are final. "Same status" is not a move.
No database: the order is never saved, the rule only looks at order.status.'''
import itertools

import pytest

from orders.models import Order

S = Order.Status

ALLOWED = {
    (S.PENDING, S.APPROVED),
    (S.PENDING, S.CANCELED),
    (S.APPROVED, S.SHIPPED),
    (S.APPROVED, S.CANCELED),
    (S.SHIPPED, S.DELIVERED),
}

# every (from, to) pair of the 5 statuses = 25 pairs
EVERY_PAIR = list(itertools.product(S.values, repeat=2))


@pytest.mark.parametrize('current, new', sorted(ALLOWED))
def test_allowed_move(current, new):
    assert Order(status=current).can_change_to(new) is True


@pytest.mark.parametrize('current, new', [pair for pair in EVERY_PAIR if pair not in ALLOWED])
def test_every_other_move_is_refused(current, new):
    # `is False`, not `not ...`: a method that returns None (forgot the return) must fail
    assert Order(status=current).can_change_to(new) is False


def test_an_unknown_status_is_refused():
    assert Order(status=S.PENDING).can_change_to('lost') is False
