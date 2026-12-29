"""How surprising is a count?

The scanner compares a count with an *allowance*: how often ordinary writing of the same size could be expected to
repeat something of that kind. The score is minus log10 of the chance of seeing a count that high if the allowance were
the true rate (a Poisson tail), so 3 means about one in a thousand and 6 about one in a million.
"""

from __future__ import annotations

import math


def surprise(count: int, expected: float) -> float:
    """Minus log10 of P(X >= count) for X ~ Poisson(expected). Zero when the count is no higher than expected."""
    if count <= 0 or count <= expected:
        return 0.0
    if expected <= 0:
        raise ValueError("expected must be above zero")
    log_first = count * math.log(expected) - expected - math.lgamma(count + 1)
    total = term = 1.0
    k = count
    while term > 1e-12:
        k += 1
        term *= expected / k
        total += term
    return max(0.0, -(log_first + math.log(total)) / math.log(10))
