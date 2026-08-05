"""Forward value projection for an NPS Tier-I corpus.

The advisor module compares scheme performance; this module answers a
different question: given a current corpus and an assumed rate of return,
what is the corpus worth on some future date? NPS is market-linked, so the
rate is an assumption (a sensible default is the statement's own XIRR).
Contributions continue until age 60, after which the corpus stays invested.
"""

from dataclasses import dataclass
from datetime import date
import calendar


def _add_months(d: date, months: int) -> date:
    idx = d.month - 1 + months
    year = d.year + idx // 12
    month = idx % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


@dataclass
class NPSProjection:
    as_of: date
    value: float
    contributions_added: float


def project_nps_value(
    current_value: float,
    base_date: date,
    projection_end_date: date,
    monthly_contribution: float = 0.0,
    annual_return_percent: float = 10.0,
    stop_contribution_date: date | None = None,
) -> NPSProjection:
    """Compound `current_value` monthly at `annual_return_percent` from
    `base_date` to `projection_end_date`, adding `monthly_contribution` each
    full month until `stop_contribution_date` (e.g. the 60th-birthday date).
    """
    monthly_rate = annual_return_percent / 12 / 100
    value = float(current_value)
    contributions_added = 0.0

    cursor = base_date
    while cursor < projection_end_date:
        step_end = _add_months(cursor, 1)
        if step_end > projection_end_date:
            step_end = projection_end_date

        span_days = (step_end - cursor).days
        full_month_days = (_add_months(cursor, 1) - cursor).days
        frac = span_days / full_month_days if full_month_days else 1.0

        value *= (1 + monthly_rate * frac)

        contributing = stop_contribution_date is None or step_end <= stop_contribution_date
        if monthly_contribution and contributing and frac >= 0.999:
            value += monthly_contribution
            contributions_added += monthly_contribution

        cursor = step_end

    return NPSProjection(
        as_of=projection_end_date,
        value=value,
        contributions_added=contributions_added,
    )
