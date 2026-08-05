"""EPF balance projection.

EPF interest is computed on the monthly running balance and credited at the
financial-year close. This module walks forward month-by-month: it adds the
combined employee + employer(PF) contribution each month, applies an optional
annual step-up (salary revision) each completed year, and accrues interest at
the EPFO-declared rate. Contributions stop at `stop_contribution_date`
(retirement), after which the corpus keeps earning interest.
"""

from dataclasses import dataclass
from datetime import date
import calendar

from .models import PFAccount


def _add_months(d: date, months: int) -> date:
    idx = d.month - 1 + months
    year = d.year + idx // 12
    month = idx % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


@dataclass
class PFProjection:
    as_of: date
    value: float
    employee_contributed: float
    employer_contributed: float
    interest_earned: float


def project_pf(
    account: PFAccount,
    base_date: date,
    projection_end_date: date,
) -> PFProjection:
    monthly_rate = account.annual_rate_percent / 12 / 100
    step = account.annual_step_up_percent / 100

    value = float(account.current_balance)
    employee_contributed = 0.0
    employer_contributed = 0.0
    interest_earned = 0.0

    cursor = base_date
    months_elapsed = 0
    while cursor < projection_end_date:
        step_end = _add_months(cursor, 1)
        if step_end > projection_end_date:
            step_end = projection_end_date

        span_days = (step_end - cursor).days
        full_month_days = (_add_months(cursor, 1) - cursor).days
        frac = span_days / full_month_days if full_month_days else 1.0

        gain = value * monthly_rate * frac
        value += gain
        interest_earned += gain

        contributing = (account.stop_contribution_date is None
                        or step_end <= account.stop_contribution_date)
        if contributing and frac >= 0.999:
            factor = (1 + step) ** (months_elapsed // 12)
            emp = account.monthly_employee * factor
            empr = account.monthly_employer_to_pf * factor
            value += emp + empr
            employee_contributed += emp
            employer_contributed += empr

        cursor = step_end
        months_elapsed += 1

    return PFProjection(
        as_of=projection_end_date,
        value=value,
        employee_contributed=employee_contributed,
        employer_contributed=employer_contributed,
        interest_earned=interest_earned,
    )
