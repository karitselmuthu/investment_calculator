"""Data types and official reference tables for the APY (Atal Pension Yojana)
engine.

APY is a PRAN-based, PFRDA-administered guaranteed-pension scheme (same PRAN
family as NPS). A subscriber joins between age 18 and 40, pays a fixed
contribution based on entry age and chosen pension slab, and from age 60
receives a guaranteed monthly pension of Rs 1,000 / 2,000 / 3,000 / 4,000 /
5,000. On death the nominee receives the accumulated corpus (indicative
amounts below).

Only scheme/financial data is modelled here. PRAN, subscriber name, address,
phone, email, bank and nominee details are intentionally never captured.
"""

from dataclasses import dataclass, field
from datetime import date
import calendar

PENSION_SLABS = (1000, 2000, 3000, 4000, 5000)

# Indicative corpus returned to the nominee at age 60, per PFRDA APY chart.
INDICATIVE_CORPUS = {
    1000: 170_000,
    2000: 340_000,
    3000: 510_000,
    4000: 680_000,
    5000: 850_000,
}

# Official APY monthly contribution chart (Rs), keyed by entry age (18-40)
# then by pension slab. Source: PFRDA "APY Contribution Chart" (monthly mode).
MONTHLY_CONTRIBUTION: dict[int, dict[int, int]] = {
    18: {1000: 42,   2000: 84,   3000: 126,  4000: 168,  5000: 210},
    19: {1000: 46,   2000: 92,   3000: 138,  4000: 183,  5000: 228},
    20: {1000: 50,   2000: 100,  3000: 150,  4000: 198,  5000: 248},
    21: {1000: 54,   2000: 108,  3000: 162,  4000: 215,  5000: 269},
    22: {1000: 59,   2000: 117,  3000: 177,  4000: 234,  5000: 292},
    23: {1000: 64,   2000: 127,  3000: 192,  4000: 254,  5000: 318},
    24: {1000: 70,   2000: 139,  3000: 208,  4000: 277,  5000: 346},
    25: {1000: 76,   2000: 151,  3000: 226,  4000: 301,  5000: 376},
    26: {1000: 82,   2000: 164,  3000: 246,  4000: 327,  5000: 409},
    27: {1000: 90,   2000: 178,  3000: 268,  4000: 356,  5000: 446},
    28: {1000: 97,   2000: 194,  3000: 292,  4000: 388,  5000: 485},
    29: {1000: 106,  2000: 212,  3000: 318,  4000: 423,  5000: 529},
    30: {1000: 116,  2000: 231,  3000: 347,  4000: 462,  5000: 577},
    31: {1000: 126,  2000: 252,  3000: 379,  4000: 504,  5000: 630},
    32: {1000: 138,  2000: 276,  3000: 414,  4000: 551,  5000: 689},
    33: {1000: 151,  2000: 302,  3000: 453,  4000: 602,  5000: 752},
    34: {1000: 165,  2000: 330,  3000: 495,  4000: 659,  5000: 824},
    35: {1000: 181,  2000: 362,  3000: 543,  4000: 722,  5000: 902},
    36: {1000: 198,  2000: 396,  3000: 594,  4000: 792,  5000: 990},
    37: {1000: 218,  2000: 436,  3000: 654,  4000: 870,  5000: 1087},
    38: {1000: 240,  2000: 480,  3000: 720,  4000: 957,  5000: 1196},
    39: {1000: 264,  2000: 528,  3000: 792,  4000: 1054, 5000: 1318},
    40: {1000: 291,  2000: 582,  3000: 873,  4000: 1164, 5000: 1454},
}


def monthly_contribution(entry_age: int, pension_slab: int) -> int:
    """Prescribed APY monthly contribution for the given entry age / slab."""
    if entry_age not in MONTHLY_CONTRIBUTION:
        raise ValueError(f"APY entry age must be 18-40, got {entry_age}.")
    if pension_slab not in INDICATIVE_CORPUS:
        raise ValueError(f"APY pension slab must be one of {PENSION_SLABS}.")
    return MONTHLY_CONTRIBUTION[entry_age][pension_slab]


def age_60_date(entry_age: int, first_contribution_date: date) -> date:
    """Approximate date the subscriber turns 60, from entry age and the date
    of the first (joining) contribution. APY contributions stop and the
    pension begins at 60."""
    years_to_60 = 60 - entry_age
    year = first_contribution_date.year + years_to_60
    month = first_contribution_date.month
    day = min(first_contribution_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


@dataclass
class APYContribution:
    date: date
    amount: float


@dataclass
class APYAccount:
    pension_slab: int            # 1000 / 2000 / 3000 / 4000 / 5000
    entry_age: int               # 18-40
    contributions: list[APYContribution] = field(default_factory=list)
    current_corpus: float = 0.0  # reported accumulated value, if known
    statement_from: date | None = None
    statement_to: date | None = None

    @property
    def indicative_corpus_at_60(self) -> int:
        return INDICATIVE_CORPUS[self.pension_slab]

    @property
    def prescribed_monthly(self) -> int:
        return monthly_contribution(self.entry_age, self.pension_slab)

    @property
    def first_contribution_date(self) -> date | None:
        if self.contributions:
            return min(c.date for c in self.contributions)
        return self.statement_from

    def maturity_date(self) -> date | None:
        first = self.first_contribution_date
        if first is None:
            return None
        return age_60_date(self.entry_age, first)
