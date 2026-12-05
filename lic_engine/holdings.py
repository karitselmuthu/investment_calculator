"""User-held LIC policies for the Retirement Portfolio.

LIC plans contribute to a retirement portfolio in one of two ways, and a policy
may use either (or, rarely, both):

1. **Maturity lump sum** — a traditional endowment / money-back / whole-life
   plan pays its guaranteed benefit (the **Sum Assured**, plus any bonuses) at
   **maturity**. On the timeline this is a step: nothing guaranteed is realized
   before the maturity year, and the maturity value from that year on.

2. **Guaranteed annual income** — an income/pension-style plan (e.g. **Jeevan
   Utsav**, which pays ~10% of the Sum Assured every year for life after the
   premium term) pays a recurring amount rather than a single lump sum. Its
   "maturity" may be at age 100, far beyond retirement, so within the portfolio
   horizon only the income stream is realized. We model its contribution as the
   **cumulative income received to date** — a conservative floor that assumes
   the income is kept, not reinvested for growth.

Both align to the Indian financial-year end (31 March) used by every other
portfolio scheme, so amounts are credited at the checkpoint where they're
actually payable and never invented.

**Privacy:** ``policy_ref`` is a *local label only* — a note so the user can tell
their policies apart on their own screen. It is stored in Streamlit session state
and is never sent to a search engine or any network call.
"""

from dataclasses import dataclass
from datetime import date

# LIC benefits credit at maturity, which we align to the Indian financial-year
# end used by every other portfolio scheme.
FY_END_MONTH = 3
FY_END_DAY = 31

# Canonical column order shared by the LIC page (data entry) and the Portfolio
# page (data editor), so the two stay in sync via session state.
PORTFOLIO_COLUMNS = [
    "Policy no. (label only)",
    "Plan",
    "Sum assured (Rs)",
    "Maturity year",
    "Expected maturity value (Rs, optional)",
    "Annual income (Rs, optional)",
    "Income start year",
    "Premium (Rs, optional)",
    "Premium frequency",
    "Premium paid until (year)",
]

# Premium instalments per year for each payment frequency.
FREQUENCIES = {"Monthly": 12, "Quarterly": 4, "Half-yearly": 2, "Annual": 1}
_FREQ_BY_LOWER = {k.lower(): k for k in FREQUENCIES}

# Shown in the Wealth Analyser table until the user has saved policies: the
# user's two LIC plans and how each premium is paid. Amounts are theirs to fill in.
DEFAULT_LIC_ROWS = [
    {"Plan": "Jeevan Utsav", "Premium frequency": "Half-yearly"},
    {"Plan": "New Jeevan Anand", "Premium frequency": "Annual"},
]


@dataclass
class LICPortfolioPolicy:
    sum_assured: float = 0.0                  # Basic Sum Assured (guaranteed floor)
    policy_ref: str = ""                      # LOCAL label only (e.g. a policy no.); never networked
    plan_name: str = ""                       # Optional plan name, for display
    # --- Maturity-lump-sum policies (endowment / money-back / whole-life) ---
    maturity_year: int | None = None          # Year the policy matures (None = no lump sum in horizon)
    expected_maturity_value: float | None = None  # From an official illustration (SA + bonuses), if known
    # --- Income-type policies (e.g. Jeevan Utsav) ---
    annual_income: float = 0.0                 # Guaranteed income paid each year
    income_start_year: int | None = None       # First year the income is received
    # --- Premium outflow (what you pay in), per instalment ---
    premium: float = 0.0
    frequency: str = "Annual"                  # key of FREQUENCIES
    premium_end_year: int | None = None        # last financial-year-end (31 Mar) a premium is paid

    @property
    def annual_premium(self) -> float:
        return self.premium * FREQUENCIES.get(self.frequency, 1)

    def monthly_premium_in(self, year: int) -> float:
        """Monthly-equivalent premium still being paid in calendar ``year``."""
        if self.premium_end_year is not None and year > self.premium_end_year:
            return 0.0
        return self.annual_premium / 12

    def premiums_remaining(self, from_year: int) -> float:
        """Total premiums still to pay from ``from_year`` through the paying term."""
        if self.premium_end_year is None:
            return 0.0
        return self.annual_premium * max(0, self.premium_end_year - from_year + 1)

    @property
    def is_income(self) -> bool:
        return self.annual_income > 0 and self.income_start_year is not None

    @property
    def is_maturity(self) -> bool:
        return self.maturity_year is not None and self.maturity_value > 0

    @property
    def maturity_date(self) -> date | None:
        if self.maturity_year is None:
            return None
        return date(self.maturity_year, FY_END_MONTH, FY_END_DAY)

    @property
    def maturity_value(self) -> float:
        """Amount payable at maturity: the user's illustration figure if
        supplied, otherwise the guaranteed Sum Assured floor."""
        if self.expected_maturity_value and self.expected_maturity_value > 0:
            return self.expected_maturity_value
        return self.sum_assured

    def value_at(self, as_of: date) -> float:
        """Realizable guaranteed value at ``as_of``:

        - maturity lump sum once the policy has matured (else 0), plus
        - cumulative guaranteed income received from its start year to ``as_of``.
        """
        value = 0.0
        md = self.maturity_date
        if md is not None and as_of >= md and self.maturity_value > 0:
            value += self.maturity_value
        if self.is_income and as_of.year >= self.income_start_year:
            payments = as_of.year - self.income_start_year + 1
            value += self.annual_income * payments
        return value


def total_value_at(policies: list[LICPortfolioPolicy], as_of: date) -> float:
    """Sum of all held policies' realizable value at ``as_of``."""
    return sum(p.value_at(as_of) for p in policies)


def _num(x) -> float | None:
    """Parse a spreadsheet/editor cell to a float, treating blanks, ``None`` and
    NaN as missing. Accepts strings with thousands separators."""
    if x is None:
        return None
    if isinstance(x, str):
        x = x.replace(",", "").strip()
        if not x:
            return None
        try:
            return float(x)
        except ValueError:
            return None
    if x != x:  # NaN
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def policy_from_row(row: dict) -> LICPortfolioPolicy | None:
    """Build a policy from a row dict (see ``PORTFOLIO_COLUMNS``).

    Returns ``None`` if the row has neither a usable maturity entry (Sum Assured
    + maturity year) nor a usable income entry (annual income + start year).
    """
    sa = _num(row.get("Sum assured (Rs)")) or 0.0
    mat_year = _num(row.get("Maturity year"))
    exp = _num(row.get("Expected maturity value (Rs, optional)"))
    income = _num(row.get("Annual income (Rs, optional)")) or 0.0
    income_start = _num(row.get("Income start year"))

    premium = _num(row.get("Premium (Rs, optional)")) or 0.0
    freq = _FREQ_BY_LOWER.get(str(row.get("Premium frequency") or "").strip().lower(), "Annual")
    prem_end = _num(row.get("Premium paid until (year)"))

    has_maturity = mat_year is not None and (sa > 0 or (exp or 0) > 0)
    has_income = income > 0 and income_start is not None
    if not (has_maturity or has_income):
        return None

    return LICPortfolioPolicy(
        sum_assured=sa,
        policy_ref=str(row.get("Policy no. (label only)") or "").strip(),
        plan_name=str(row.get("Plan") or "").strip(),
        maturity_year=int(mat_year) if has_maturity else None,
        expected_maturity_value=exp if exp and exp > 0 else None,
        annual_income=income if has_income else 0.0,
        income_start_year=int(income_start) if has_income else None,
        premium=premium,
        frequency=freq,
        premium_end_year=int(prem_end) if prem_end is not None else None,
    )


def _missing(v) -> bool:
    return v is None or (isinstance(v, float) and v != v) or (isinstance(v, str) and not v.strip())


def is_blank_row(row: dict) -> bool:
    """True if every column except the defaulted premium frequency is empty."""
    return all(_missing(row.get(c)) for c in PORTFOLIO_COLUMNS if c != "Premium frequency")


# (keyword found in the Plan name, premium frequency) for the user's two policies.
MY_POLICIES = [("utsav", "Half-yearly"), ("new jeevan anand", "Annual")]


def keep_only(rows: list[dict], wanted=MY_POLICIES, details: list[dict] | None = None) -> list[dict]:
    """Reduce ``rows`` to one row per wanted plan, with its premium frequency set.

    A plan is matched by keyword in the Plan name (case-insensitive); if several
    rows match, the first one that parses as a real policy wins. A wanted plan
    with no row is added from ``DEFAULT_LIC_ROWS``. Everything else is dropped.

    ``details`` (rows typed in from the user's policy statements) are laid over the
    matching row: every value they give wins, and fields they leave out (e.g. a
    premium amount the user typed in) are kept.
    """
    out = []
    for key, freq in wanted:
        cands = [r for r in rows if key in str(r.get("Plan") or "").lower()]
        best = next((r for r in cands if policy_from_row(r)), cands[0] if cands else None)
        if best is None:
            best = next(d for d in DEFAULT_LIC_ROWS if key in d["Plan"].lower())
        known = next((d for d in details or [] if key in str(d.get("Plan") or "").lower()), {})
        # (the user's own Plan name, e.g. with its plan number, is kept)
        out.append({**best, **{k: v for k, v in known.items() if k != "Plan" and not _missing(v)},
                    "Premium frequency": freq})
    return out


def _selfcheck() -> None:
    p = policy_from_row({"Sum assured (Rs)": 500000, "Maturity year": 2040,
                         "Premium (Rs, optional)": 3000, "Premium frequency": "quarterly",
                         "Premium paid until (year)": 2034})
    assert p.annual_premium == 12000 and p.monthly_premium_in(2030) == 1000
    assert p.monthly_premium_in(2035) == 0.0 and p.premiums_remaining(2030) == 60000
    m = policy_from_row({"Sum assured (Rs)": 1, "Maturity year": 2040,
                         "Premium (Rs, optional)": 500, "Premium frequency": "Monthly"})
    assert m.annual_premium == 6000 and m.premiums_remaining(2030) == 0.0
    assert p.value_at(date(2040, 3, 31)) == 500000 and p.value_at(date(2039, 3, 31)) == 0
    h = policy_from_row({"Sum assured (Rs)": 1, "Maturity year": 2040,
                         "Premium (Rs, optional)": 25000, "Premium frequency": "Half-yearly"})
    assert h.frequency == "Half-yearly" and h.annual_premium == 50000


if __name__ == "__main__":
    _selfcheck()
    print("ok")
