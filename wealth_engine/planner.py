"""Goal solver for the Wealth Analyser: how much extra must be saved each month
to reach a target corpus?

Pure math, no I/O. The caller supplies ``final_total(extra_monthly) -> float``
(typically a closure over ``portfolio_engine.build_portfolio``); the projection
is monotonic in the contribution, so bisection finds the answer.
"""

from typing import Callable


def required_monthly(final_total: Callable[[float], float], target: float,
                     hi: float) -> float | None:
    """Smallest extra monthly amount in [0, hi] with final_total(x) >= target.

    Returns 0.0 if the target is already met, or None if even ``hi`` falls short
    (e.g. a PPF cap or an unrealistic target).
    """
    if final_total(0.0) >= target:
        return 0.0
    if final_total(hi) < target:
        return None
    lo = 0.0
    for _ in range(40):  # 40 halvings: precision far below Rs 1
        mid = (lo + hi) / 2
        if final_total(mid) >= target:
            hi = mid
        else:
            lo = mid
    return round(hi, 2)


def _selfcheck() -> None:
    f = lambda x: 1_000_000 + 240 * x  # 20 yrs flat, no interest
    assert required_monthly(f, 1_000_000, 10_000) == 0.0
    assert abs(required_monthly(f, 1_240_000, 10_000) - 1000) < 0.01
    assert required_monthly(f, 99_000_000, 10_000) is None


if __name__ == "__main__":
    _selfcheck()
    print("ok")
