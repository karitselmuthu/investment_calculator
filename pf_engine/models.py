"""Data types for the EPF (Employees' Provident Fund) engine.

EPF is administered by EPFO (Ministry of Labour & Employment). The employee
and the employer each contribute 12% of basic + DA. Of the employer's 12%,
8.33% (capped at a Rs 15,000 wage, i.e. Rs 1,250/month) is diverted to the
Employees' Pension Scheme (EPS) and does NOT sit in the PF corpus; the
remaining ~3.67% goes into EPF. This module lets you enter the employer amount
either as the full 12% (and split off EPS automatically) or as the PF portion
you already know from your payslip.

Only financial figures are modelled — no UAN, name, employer or bank details.
"""

from dataclasses import dataclass
from datetime import date

# Statutory EPS diversion out of the employer share.
EPS_RATE = 0.0833          # 8.33% of wages goes to pension, not PF
EPF_EMPLOYER_RATE = 0.0367  # remaining 3.67% of wages goes to PF
EPS_WAGE_CEILING = 15_000   # EPS is computed on wages capped at Rs 15,000
EPS_MONTHLY_CAP = round(EPS_WAGE_CEILING * EPS_RATE)  # Rs 1,250 / month


@dataclass
class PFContribution:
    """One month's EPF passbook contribution row. The employer share here is the
    part that lands in EPF (the 8.33% EPS/pension diversion is a separate column,
    kept in ``pension`` for reference and excluded from the PF corpus)."""
    wage_month: str
    employee: float
    employer: float
    pension: float = 0.0


@dataclass
class PFAccount:
    current_balance: float           # accumulated EPF corpus today (from passbook)
    monthly_employee: float          # your monthly EPF contribution
    monthly_employer_to_pf: float    # employer's share that actually enters EPF
    annual_rate_percent: float       # EPFO-declared rate (see common.rates)
    annual_step_up_percent: float = 0.0   # yearly salary/contribution increase
    stop_contribution_date: date | None = None  # e.g. 58th-birthday / retirement

    @property
    def monthly_total_contribution(self) -> float:
        return self.monthly_employee + self.monthly_employer_to_pf


def employer_pf_portion(full_employer_12pct: float) -> float:
    """Given the employer's full statutory contribution (12% of wages), return
    only the part that lands in EPF after the 8.33% EPS diversion is removed.

    The EPS diversion is capped at Rs 1,250/month, so above that wage the excess
    of the employer share also flows into EPF rather than pension.
    """
    eps_diverted = min(full_employer_12pct * (EPS_RATE / 0.12), EPS_MONTHLY_CAP)
    return round(full_employer_12pct - eps_diverted, 2)
