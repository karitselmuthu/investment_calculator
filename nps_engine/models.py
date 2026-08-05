"""Data types for the NPS (Tier I) scheme advisor.

Only financial/scheme data is modelled here — PRAN, subscriber name,
address, employer/CBO-CHO details, nominee names etc. are intentionally
never captured anywhere in this module.
"""

from dataclasses import dataclass, field
from datetime import date

SCHEME_TYPES = ("E", "C", "G", "A")  # Equity, Corporate bonds, Govt securities, Alternative


@dataclass
class Holding:
    pfm: str  # Pension Fund Manager, canonical name
    scheme: str  # one of SCHEME_TYPES
    percentage: float
    value: float
    units: float
    nav: float


@dataclass
class ChangeEvent:
    txn_date: date
    description: str

    @property
    def is_regulatory_rebalancing(self) -> bool:
        return "rebalanc" in self.description.lower() or "regulatory" in self.description.lower()

    @property
    def is_subscriber_initiated(self) -> bool:
        return not self.is_regulatory_rebalancing


@dataclass
class NPSStatement:
    scheme_choice_label: str  # e.g. "Life Cycle 50 - Moderate (10E/ 55 Y)" or "Active Choice"
    holdings: list[Holding]
    total_value: float
    total_contribution: float
    total_withdrawal: float
    notional_gain_loss: float
    xirr_percent: float | None
    change_events: list[ChangeEvent] = field(default_factory=list)

    @property
    def is_auto_choice(self) -> bool:
        return "life cycle" in self.scheme_choice_label.lower()

    @property
    def current_pfms(self) -> list[str]:
        seen = []
        for h in self.holdings:
            if h.pfm not in seen:
                seen.append(h.pfm)
        return seen

    def changes_this_fy(self, as_of: date) -> list[ChangeEvent]:
        fy_start_year = as_of.year if as_of.month >= 4 else as_of.year - 1
        from datetime import date as _date
        fy_from = _date(fy_start_year, 4, 1)
        fy_to = _date(fy_start_year + 1, 3, 31)
        return [c for c in self.change_events if fy_from <= c.txn_date <= fy_to]
