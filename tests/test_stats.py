import math

import pytest

from echolint.stats import surprise


def exact(count: int, expected: float) -> float:
    below = sum(math.exp(-expected) * expected**k / math.factorial(k) for k in range(count))
    return -math.log10(1 - below)


@pytest.mark.parametrize(("count", "expected"), [(3, 1.0), (5, 0.5), (8, 2.5), (12, 4.0)])
def test_matches_the_poisson_tail(count, expected):
    assert surprise(count, expected) == pytest.approx(exact(count, expected), rel=1e-6)


def test_no_surprise_at_or_below_the_allowance():
    assert surprise(3, 3.0) == 0
    assert surprise(0, 1.0) == 0


def test_large_counts_do_not_overflow():
    assert 500 < surprise(5000, 1000.0) < 5000


def test_the_same_count_is_less_surprising_in_a_larger_set():
    assert surprise(10, 0.5) > surprise(10, 5.0)
