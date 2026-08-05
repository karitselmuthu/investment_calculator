"""APY corpus projection.

APY contributions are fixed by the entry-age/pension chart and are paid until
the subscriber turns 60, at which point PFRDA guarantees the indicative
corpus (and the corresponding monthly pension). This module projects the
accumulated corpus month-by-month at an assumed rate of return, adds the
prescribed monthly contribution until age 60, and treats the guaranteed
indicative corpus as a floor at/after 60.
"""

from dataclasses import dataclass
from datetime import date
import calendar

from .models import APYAccount


def _add_months(d: date, months: int) -> date:
    idx = d.month - 1 + months
    year = d.year + idx // 12
    month = idx % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


@dataclass
class APYProjection:
    as_of: date
    value: float
    maturity_date: date | None
    guaranteed_corpus_at_60: int
    contributions_paid: float


def project_apy(
    account: APYAccount,
    projection_end_date: date,
    base_date: date | None = None,
    assumed_return_percent: float = 8.0,
    keep_contributing: bool = True,
) -> APYProjection:
    """Project the APY corpus to `projection_end_date`.

    Starts from `account.current_corpus` as of `base_date` (defaults to the
    statement's closing date, else today) and compounds monthly at
    `assumed_return_percent`, adding the prescribed monthly contribution on
    each month up to age 60 while `keep_contributing` is True. At/after age 60
    the value is floored at the guaranteed indicative corpus.
    """
    base = base_date or account.statement_to or date.today()
    maturity = account.maturity_date()

    monthly_rate = assumed_return_percent / 12 / 100
    prescribed = account.prescribed_monthly if keep_contributing else 0

    value = float(account.current_corpus)
    contributions_paid = 0.0

    cursor = base
    # Walk forward one month at a time; stop once we pass the target date.
    while cursor < projection_end_date:
        step_end = _add_months(cursor, 1)
        if step_end > projection_end_date:
            step_end = projection_end_date

        # Fraction of a month actually covered by this step (handles the final
        # partial month up to the exact projection date).
        span_days = (step_end - cursor).days
        full_month_days = (_add_months(cursor, 1) - cursor).days
        frac = span_days / full_month_days if full_month_days else 1.0

        value *= (1 + monthly_rate * frac)

        # Contribution is added while still before age 60.
        if prescribed and (maturity is None or step_end <= maturity) and frac >= 0.999:
            value += prescribed
            contributions_paid += prescribed

        cursor = step_end

    # Guarantee floor once at/after maturity (age 60).
    if maturity is not None and projection_end_date >= maturity:
        value = max(value, account.indicative_corpus_at_60)

    return APYProjection(
        as_of=projection_end_date,
        value=value,
        maturity_date=maturity,
        guaranteed_corpus_at_60=account.indicative_corpus_at_60,
        contributions_paid=contributions_paid,
    )
