"""Value of the non-scheme holdings in the Wealth Analyser: FDs, Sovereign Gold
Bonds, and the pension an NPS corpus buys. Pure functions, no I/O.

All figures are pre-tax projections on stated assumptions.
"""

SGB_COUPON = 0.025  # fixed 2.5% p.a. on the issue price, paid out (not compounded)


def fd_value(amount: float, rate_pct: float, years: float) -> float:
    """FD compounded quarterly, assumed rolled over at the same rate at maturity.
    # ponytail: no per-FD tenure/renewal rate; add if rates on renewal matter."""
    return amount * (1 + rate_pct / 100 / 4) ** (4 * max(years, 0.0))


def sgb_value(grams: float, issue_price: float, gold_today: float, growth_pct: float,
              years_to_maturity: float, years_to_end: float) -> float:
    """Gold value plus coupons received from today until the earlier of maturity
    and the end date. Redemption at maturity is at the gold price then; after
    that the proceeds are held flat.
    # ponytail: coupons not reinvested, no tax; capital gains on SGB are tax-free at maturity."""
    held = min(max(years_to_maturity, 0.0), max(years_to_end, 0.0))
    price = gold_today * (1 + growth_pct / 100) ** held
    return grams * price + grams * issue_price * SGB_COUPON * held


def nps_pension(corpus: float, annuity_pct: float, annuity_rate_pct: float) -> tuple[float, float]:
    """(lump sum, monthly pension) from an NPS corpus at retirement."""
    annuity = corpus * annuity_pct / 100
    return corpus - annuity, annuity * annuity_rate_pct / 100 / 12


def _selfcheck() -> None:
    assert abs(fd_value(100_000, 8, 1) - 108_243.2) < 1  # 8% quarterly -> 8.243%
    assert fd_value(100_000, 8, -1) == 100_000
    # 10 g, gold flat, 2 yrs to maturity, end after maturity: gold + 2 yrs coupon
    assert abs(sgb_value(10, 5000, 6000, 0, 2, 10) - (60_000 + 10 * 5000 * 0.025 * 2)) < 1e-6
    assert sgb_value(10, 5000, 6000, 0, -1, 10) == 60_000  # already matured -> redeemed value
    lump, pension = nps_pension(1_000_000, 40, 6)
    assert lump == 600_000 and abs(pension - 2000) < 1e-9


if __name__ == "__main__":
    _selfcheck()
    print("ok")
