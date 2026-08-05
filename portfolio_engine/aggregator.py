"""Single portfolio view across PPF + PF (EPF) + NPS + APY.

Given the current state of each scheme, this projects the value of every
holding at a series of milestone dates and sums them, so the subscriber sees
one combined retirement corpus growing over time. Each scheme is optional —
whatever specs are supplied are included in the total.

Milestones run every year from 2026 through 2043 (the year the subscriber turns
60 / retires), taken at the Indian financial-year end (31 March) so PPF/EPF
interest — which is only credited at FY close — is fully reflected at each
checkpoint.
"""

from dataclasses import dataclass, field
from datetime import date

from ppf_engine.models import Transaction
from ppf_engine.calculator import project as project_ppf
from pf_engine.models import PFAccount
from pf_engine.calculator import project_pf
from nps_engine.projection import project_nps_value
from apy_engine.models import APYAccount
from apy_engine.calculator import project_apy
from lic_engine.holdings import LICPortfolioPolicy, total_value_at as lic_total_value_at

# Every financial year from the most recent completed one (2026) up to and
# including the age-60 / retirement year (2043).
RETIREMENT_YEAR = 2043
MILESTONE_YEARS = tuple(range(2026, RETIREMENT_YEAR + 1))


def milestone_dates(years=MILESTONE_YEARS, month: int = 3, day: int = 31) -> list[date]:
    return [date(y, month, day) for y in years]


@dataclass
class PPFSpec:
    account_open_date: date
    historical_transactions: list[Transaction]
    future_monthly_deposit: float = 0.0
    future_annual_rate_percent: float = 7.1
    future_deposit_day: int = 1
    extension_mode: str = "contribute"  # keep the account alive past maturity
    step_up_type: str = "none"
    step_up_value: float = 0.0


@dataclass
class PFSpec:
    account: PFAccount
    base_date: date


@dataclass
class NPSSpec:
    current_value: float
    base_date: date
    monthly_contribution: float = 0.0
    annual_return_percent: float = 10.0
    stop_contribution_date: date | None = None  # e.g. 60th-birthday date


@dataclass
class APYSpec:
    account: APYAccount
    base_date: date
    assumed_return_percent: float = 8.0
    keep_contributing: bool = True


@dataclass
class LICSpec:
    """One or more traditional LIC policies, each crediting its guaranteed
    maturity value (Sum Assured, or an illustration figure) at its maturity
    date. Policy numbers, if any, are local labels only — never networked."""
    policies: list[LICPortfolioPolicy] = field(default_factory=list)


@dataclass
class MilestoneRow:
    as_of: date
    ppf: float = 0.0
    pf: float = 0.0
    nps: float = 0.0
    apy: float = 0.0
    lic: float = 0.0

    @property
    def total(self) -> float:
        return self.ppf + self.pf + self.nps + self.apy + self.lic


@dataclass
class PortfolioResult:
    rows: list[MilestoneRow] = field(default_factory=list)
    included: list[str] = field(default_factory=list)


def _ppf_value_at(spec: PPFSpec, as_of: date) -> float:
    # project() needs an end date at/after the last known transaction.
    last_hist = max((t.date for t in spec.historical_transactions),
                    default=spec.account_open_date)
    if as_of < last_hist:
        as_of = last_hist
    result = project_ppf(
        account_open_date=spec.account_open_date,
        historical_transactions=spec.historical_transactions,
        projection_end_date=as_of,
        future_monthly_deposit=spec.future_monthly_deposit,
        future_annual_rate_percent=spec.future_annual_rate_percent,
        future_deposit_day=spec.future_deposit_day,
        extension_mode=spec.extension_mode,
        step_up_type=spec.step_up_type,
        step_up_value=spec.step_up_value,
    )
    return result.final_balance


def build_portfolio(
    dates: list[date],
    ppf_spec: PPFSpec | None = None,
    pf_spec: PFSpec | None = None,
    nps_spec: NPSSpec | None = None,
    apy_spec: APYSpec | None = None,
    lic_spec: LICSpec | None = None,
) -> PortfolioResult:
    rows: list[MilestoneRow] = []
    included: list[str] = []
    if ppf_spec:
        included.append("PPF")
    if pf_spec:
        included.append("PF")
    if nps_spec:
        included.append("NPS")
    if apy_spec:
        included.append("APY")
    if lic_spec and lic_spec.policies:
        included.append("LIC")

    for as_of in dates:
        row = MilestoneRow(as_of=as_of)
        if ppf_spec:
            row.ppf = _ppf_value_at(ppf_spec, as_of)
        if pf_spec:
            row.pf = project_pf(
                account=pf_spec.account,
                base_date=pf_spec.base_date,
                projection_end_date=as_of,
            ).value
        if nps_spec:
            row.nps = project_nps_value(
                current_value=nps_spec.current_value,
                base_date=nps_spec.base_date,
                projection_end_date=as_of,
                monthly_contribution=nps_spec.monthly_contribution,
                annual_return_percent=nps_spec.annual_return_percent,
                stop_contribution_date=nps_spec.stop_contribution_date,
            ).value
        if apy_spec:
            row.apy = project_apy(
                account=apy_spec.account,
                projection_end_date=as_of,
                base_date=apy_spec.base_date,
                assumed_return_percent=apy_spec.assumed_return_percent,
                keep_contributing=apy_spec.keep_contributing,
            ).value
        if lic_spec and lic_spec.policies:
            row.lic = lic_total_value_at(lic_spec.policies, as_of)
        rows.append(row)

    return PortfolioResult(rows=rows, included=included)
