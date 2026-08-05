"""PPF interest and maturity-value calculation engine.

Rules implemented (per Indian PPF scheme):
  - Interest for a month is earned on the lowest balance standing to the
    account's credit between the close of the 5th day and the last day of
    that month. A deposit made on/before the 5th counts for that month; a
    deposit made after the 5th only starts earning interest the next month.
  - Interest for a financial year (1 Apr - 31 Mar) is the sum of the 12
    monthly amounts (monthly rate = annual rate / 12), rounded to the
    nearest rupee, and is credited to the account at the FY close.
  - Statutory annual deposit cap is Rs 1,50,000 per financial year; any
    amount beyond that earns no interest and is flagged as excess.
  - The account matures 15 years after the end of the FY it was opened in,
    and can then be extended in blocks (with or without further deposits).
"""

from dataclasses import dataclass, field
from datetime import date

from .models import Transaction, month_end, add_months, fy_start_year, fy_bounds, ppf_maturity_date

ANNUAL_DEPOSIT_CAP = 150_000


def _round_rupee(x: float) -> int:
    # Standard "round half up" rounding to the nearest rupee.
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


def _balance_on(events: list[tuple[date, float]], as_of: date) -> float:
    bal = 0.0
    for d, delta in events:
        if d <= as_of:
            bal += delta
        else:
            break
    return bal


def _min_balance_in_window(events: list[tuple[date, float]], start: date, end: date) -> float:
    bal = _balance_on(events, start)
    min_bal = bal
    for d, delta in events:
        if start < d <= end:
            bal += delta
            min_bal = min(min_bal, bal)
    return min_bal


def fy_interest(events: list[tuple[date, float]], fy_start_y: int, annual_rate_percent: float) -> int:
    """Interest credited for the FY starting 1-Apr-fy_start_y, given all
    deposit/withdrawal events sorted by date (interest events excluded)."""
    fy_from, _fy_to = fy_bounds(fy_start_y)
    monthly_rate = annual_rate_percent / 12 / 100
    total = 0.0
    for m in range(12):
        month_date = add_months(fy_from, m)
        window_start = date(month_date.year, month_date.month, 5)
        window_end = month_end(month_date)
        total += _min_balance_in_window(events, window_start, window_end) * monthly_rate
    return _round_rupee(total)


@dataclass
class YearSummary:
    fy_label: str
    deposits: float
    interest: int
    closing_balance: float
    excess_deposit_flag: bool = False


@dataclass
class ProjectionResult:
    account_open_date: date
    maturity_date: date
    final_date: date
    final_balance: float
    years: list[YearSummary] = field(default_factory=list)
    ledger: list[Transaction] = field(default_factory=list)


def project(
    account_open_date: date,
    historical_transactions: list[Transaction],
    projection_end_date: date,
    future_monthly_deposit: float = 0.0,
    future_annual_rate_percent: float = 7.1,
    future_deposit_day: int = 1,
    extension_mode: str = "none",  # "none" | "contribute" | "no_contribute"
    step_up_type: str = "none",  # "none" | "flat" | "percent"
    step_up_value: float = 0.0,
) -> ProjectionResult:
    """Reconstruct the historical ledger (trusting the statement's own
    interest credits) and then simulate forward month-by-month using an
    assumed future deposit and interest rate, honouring the 15-year
    maturity rule and any chosen extension mode.

    `step_up_type`/`step_up_value` optionally raise the monthly deposit at
    each future FY boundary: "flat" adds `step_up_value` rupees per year,
    "percent" multiplies by (1 + step_up_value/100) per year, compounding
    over successive future FYs (FY0 uses the base amount unchanged)."""

    maturity = ppf_maturity_date(account_open_date)

    historical_transactions = sorted(historical_transactions, key=lambda t: t.date)
    last_hist_date = historical_transactions[-1].date if historical_transactions else account_open_date

    # principal events (deposits/withdrawals) drive the min-balance rule;
    # interest events are added on top once known/credited.
    principal_events: list[tuple[date, float]] = []
    interest_events: list[tuple[date, float]] = []
    for t in historical_transactions:
        if t.kind == "deposit":
            principal_events.append((t.date, t.amount))
        elif t.kind == "withdrawal":
            principal_events.append((t.date, -t.amount))
        elif t.kind == "interest":
            interest_events.append((t.date, t.amount))

    years: list[YearSummary] = []

    start_fy = fy_start_year(account_open_date)
    end_fy = fy_start_year(projection_end_date)

    fy = start_fy
    future_fy_index = 0
    while fy <= end_fy:
        fy_from, fy_to = fy_bounds(fy)
        # True if this FY has at least one month still ahead of the last
        # known transaction (covers both fully-future FYs and the single
        # "transition" FY in which the statement/manual data ends).
        is_future_fy = fy_to > last_hist_date

        # Only add assumed future deposits for months that are actually
        # in the future (past the last statement transaction) and while
        # deposits are still permitted (before maturity, or during an
        # extension-with-contribution).
        past_maturity = fy_from > maturity
        deposits_allowed = (not past_maturity) or extension_mode == "contribute"

        if is_future_fy:
            if step_up_type == "flat":
                monthly_deposit_this_fy = future_monthly_deposit + step_up_value * future_fy_index
            elif step_up_type == "percent":
                monthly_deposit_this_fy = future_monthly_deposit * ((1 + step_up_value / 100) ** future_fy_index)
            else:
                monthly_deposit_this_fy = future_monthly_deposit
            monthly_deposit_this_fy = _round_rupee(monthly_deposit_this_fy)
            future_fy_index += 1

        if is_future_fy and deposits_allowed and monthly_deposit_this_fy > 0:
            fy_deposit_total = sum(
                amt for d, amt in principal_events
                if fy_start_year(d) == fy and amt > 0 and d <= last_hist_date
            )
            for m in range(12):
                month_date = add_months(fy_from, m)
                if month_date > projection_end_date:
                    break
                if month_date <= last_hist_date:
                    continue
                dep_date = date(month_date.year, month_date.month,
                                 min(future_deposit_day, month_end(month_date).day))
                remaining_cap = ANNUAL_DEPOSIT_CAP - fy_deposit_total
                amount = min(monthly_deposit_this_fy, max(remaining_cap, 0))
                if amount > 0:
                    principal_events.append((dep_date, amount))
                    fy_deposit_total += amount
            principal_events.sort(key=lambda e: e[0])

        # Interest for this FY: use the actual credited amount if we have
        # it (historical), otherwise compute it with the assumed future rate.
        existing_interest = next((amt for d, amt in interest_events if fy_start_year(d) == fy), None)
        if existing_interest is not None:
            interest_amt = existing_interest
        else:
            if fy_to > projection_end_date and projection_end_date < fy_to:
                # Partial year still in progress at the projection end date;
                # interest is only credited at FY close, so nothing yet.
                if projection_end_date < fy_to:
                    fy += 1
                    continue
            interest_amt = fy_interest(principal_events, fy, future_annual_rate_percent)
            interest_events.append((fy_to, interest_amt))

        deposits_this_fy = sum(
            amt for d, amt in principal_events if fy_start_year(d) == fy and amt > 0
        )
        closing_balance = _balance_on(principal_events, fy_to) + sum(
            amt for d, amt in interest_events if d <= fy_to
        )
        years.append(YearSummary(
            fy_label=f"{fy}-{str(fy + 1)[-2:]}",
            deposits=deposits_this_fy,
            interest=int(interest_amt),
            closing_balance=closing_balance,
            excess_deposit_flag=deposits_this_fy > ANNUAL_DEPOSIT_CAP + 0.01,
        ))
        fy += 1

    final_balance = _balance_on(principal_events, projection_end_date) + sum(
        amt for d, amt in interest_events if d <= projection_end_date
    )

    ledger = sorted(
        [Transaction(d, "deposit" if amt > 0 else "withdrawal", abs(amt)) for d, amt in principal_events]
        + [Transaction(d, "interest", amt) for d, amt in interest_events],
        key=lambda t: t.date,
    )

    return ProjectionResult(
        account_open_date=account_open_date,
        maturity_date=maturity,
        final_date=projection_end_date,
        final_balance=final_balance,
        years=years,
        ledger=ledger,
    )
