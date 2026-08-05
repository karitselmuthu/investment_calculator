"""Shared data types and date helpers for the PPF engine."""

from dataclasses import dataclass
from datetime import date
import calendar


@dataclass
class Transaction:
    date: date
    kind: str  # "deposit" | "withdrawal" | "interest"
    amount: float


def month_end(d: date) -> date:
    last_day = calendar.monthrange(d.year, d.month)[1]
    return date(d.year, d.month, last_day)


def add_months(d: date, months: int) -> date:
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def fy_start_year(d: date) -> int:
    """Return the calendar year in which the Indian financial year (Apr-Mar)
    containing `d` begins."""
    return d.year if d.month >= 4 else d.year - 1


def fy_bounds(start_year: int) -> tuple[date, date]:
    """1-Apr-start_year to 31-Mar-(start_year+1)."""
    return date(start_year, 4, 1), date(start_year + 1, 3, 31)


def ppf_maturity_date(account_open_date: date) -> date:
    """Standard rule: matures 15 years after the end of the FY in which the
    account was opened (i.e. 31 March of that 15th-year-later FY)."""
    opened_fy_start = fy_start_year(account_open_date)
    fy_end_year = opened_fy_start + 1
    return date(fy_end_year + 15, 3, 31)
