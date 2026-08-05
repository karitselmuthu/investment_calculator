"""Curated reference data for well-known LIC of India plans.

This is the *deterministic* core of the LIC Policy Advisor, mirroring how the
other engines keep a grounded reference table (``apy_engine`` contribution
chart, ``nps_engine.pfm_registry``). Web search (``lic_engine.search``) then
*augments and confirms* this with live links from licindia.in.

What is stored here is the **benefit structure** of each plan — how the maturity
benefit, death benefit and sum assured are defined — which is stable across
individual policies. Actual rupee amounts depend on the policyholder's age, sum
assured and term and are therefore never hard-coded here; they come from the
policy document / an official illustration.

Plan and UIN numbers are given for reference and were noted on ``VERIFIED_ON``;
LIC periodically launches, revises and withdraws plans, so the advisor always
shows the official licindia.in source alongside and invites the user to confirm.
"""

from dataclasses import dataclass, field
from datetime import date
import difflib

VERIFIED_ON = date(2026, 7, 3)
OFFICIAL_SITE = "https://licindia.in"


@dataclass
class LICPolicy:
    name: str                        # Canonical marketing name
    plan_no: str                     # LIC plan/table number (reference)
    uin: str                         # IRDAI Unique Identification Number (reference)
    category: str                    # Endowment / Whole Life / Term / Money Back / ...
    term_range: str                  # Typical policy-term range
    sum_assured_basis: str           # How the Basic Sum Assured is defined
    maturity_benefit: str            # What is paid at the END of the term (survival)
    death_benefit: str               # What is paid on death during the term
    key_benefits: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    has_maturity_benefit: bool = True  # False for pure-protection term plans


# --- Reusable benefit-structure phrasings ---------------------------------
# LIC participating endowment plans share a maturity formula; keeping the exact
# wording in one place avoids drift between similar plans.
_PAR_ENDOWMENT_MATURITY = (
    "On surviving to the end of the policy term: Basic Sum Assured (“Sum "
    "Assured on Maturity”) + vested Simple Reversionary Bonuses + Final "
    "(Additional) Bonus, if any."
)
_PAR_DEATH = (
    "On death during the term: “Sum Assured on Death” (the higher of the "
    "Basic Sum Assured or a multiple of annualised premium, and at least 105% of "
    "total premiums paid) + vested bonuses + final bonus."
)


REGISTRY: list[LICPolicy] = [
    LICPolicy(
        name="LIC New Endowment Plan",
        plan_no="914", uin="512N277V02", category="Endowment (participating)",
        term_range="12–35 years",
        sum_assured_basis="Basic Sum Assured chosen at outset (min Rs 1,00,000; no upper limit).",
        maturity_benefit=_PAR_ENDOWMENT_MATURITY,
        death_benefit=_PAR_DEATH,
        key_benefits=[
            "Guaranteed lump sum at maturity plus participation in LIC's profits (bonuses).",
            "Optional Accidental Death & Disability Benefit rider.",
            "Loan available after the policy acquires a surrender value.",
        ],
        aliases=["new endowment", "endowment plan", "endowment"],
    ),
    LICPolicy(
        name="LIC New Jeevan Anand",
        plan_no="915", uin="512N279V02", category="Endowment + whole-life cover (participating)",
        term_range="15–35 years",
        sum_assured_basis="Basic Sum Assured chosen at outset (min Rs 1,00,000).",
        maturity_benefit=(
            "At the end of the term: Basic Sum Assured + vested Simple Reversionary "
            "Bonuses + Final Additional Bonus. Life cover then CONTINUES for the whole "
            "of life at no further premium."
        ),
        death_benefit=(
            "Before maturity: Sum Assured on Death (≥125% of Basic SA, and ≥105% "
            "of premiums) + bonuses. AFTER maturity (lifelong cover): an additional "
            "Basic Sum Assured is paid on death."
        ),
        key_benefits=[
            "Pays a maturity lump sum AND keeps whole-life cover running afterwards.",
            "Double benefit: maturity payout at term end, plus Sum Assured again on eventual death.",
        ],
        aliases=["jeevan anand", "new jeevan anand", "anand"],
    ),
    LICPolicy(
        name="LIC Jeevan Labh",
        plan_no="936", uin="512N304V02", category="Limited-premium Endowment (participating)",
        term_range="16 / 21 / 25 years (premium paying term 10 / 15 / 16 years)",
        sum_assured_basis="Basic Sum Assured chosen at outset (min Rs 2,00,000).",
        maturity_benefit=_PAR_ENDOWMENT_MATURITY,
        death_benefit=_PAR_DEATH,
        key_benefits=[
            "Limited premium: you pay for fewer years than the cover lasts.",
            "Guaranteed maturity lump sum plus bonuses at the end of the term.",
        ],
        aliases=["jeevan labh", "labh"],
    ),
    LICPolicy(
        name="LIC Jeevan Umang",
        plan_no="945", uin="512N312V02", category="Whole Life + annual money-back (participating)",
        term_range="Premium term 15/20/25/30 yrs; cover to age 100",
        sum_assured_basis="Basic Sum Assured chosen at outset (min Rs 2,00,000).",
        maturity_benefit=(
            "Survival benefit of 8% of Basic Sum Assured every year after the premium-"
            "paying term ends, until age 100. FINAL maturity at age 100: Basic Sum "
            "Assured + vested bonuses + final bonus."
        ),
        death_benefit=_PAR_DEATH,
        key_benefits=[
            "Lifelong 8%-of-SA annual income after premiums stop.",
            "Maturity (Sum Assured + bonuses) paid at age 100; death cover throughout.",
        ],
        aliases=["jeevan umang", "umang"],
    ),
    LICPolicy(
        name="LIC New Money Back Plan - 20 Years",
        plan_no="920", uin="512N280V02", category="Money Back (participating)",
        term_range="20 years",
        sum_assured_basis="Basic Sum Assured chosen at outset (min Rs 1,00,000).",
        maturity_benefit=(
            "Periodic Survival Benefits of 20% of Basic Sum Assured at the end of the "
            "5th, 10th and 15th years. At maturity (end of 20th year): the remaining "
            "40% of Basic Sum Assured + vested bonuses + final bonus."
        ),
        death_benefit=(
            "Full Sum Assured on Death + bonuses on death during the term, irrespective "
            "of the survival benefits already paid."
        ),
        key_benefits=[
            "Money back at regular intervals rather than only at the end.",
            "Full death benefit regardless of survival payouts already received.",
        ],
        aliases=["money back", "new money back", "money back 20", "moneyback"],
    ),
    LICPolicy(
        name="LIC New Money Back Plan - 25 Years",
        plan_no="921", uin="512N278V02", category="Money Back (participating)",
        term_range="25 years",
        sum_assured_basis="Basic Sum Assured chosen at outset (min Rs 1,00,000).",
        maturity_benefit=(
            "Survival Benefits of 15% of Basic Sum Assured at the end of the 5th, 10th, "
            "15th and 20th years. At maturity (end of 25th year): the remaining 40% of "
            "Basic Sum Assured + vested bonuses + final bonus."
        ),
        death_benefit=(
            "Full Sum Assured on Death + bonuses on death during the term, irrespective "
            "of the survival benefits already paid."
        ),
        key_benefits=[
            "Longer money-back plan with four interim survival payouts.",
            "Full death benefit regardless of survival payouts already received.",
        ],
        aliases=["money back 25", "new money back 25"],
    ),
    LICPolicy(
        name="LIC Bima Jyoti",
        plan_no="960", uin="512N339V01", category="Guaranteed-Addition Endowment (non-participating)",
        term_range="15–20 years",
        sum_assured_basis="Basic Sum Assured chosen at outset (min Rs 1,00,000).",
        maturity_benefit=(
            "At the end of the term: Basic Sum Assured (“Sum Assured on Maturity”) "
            "+ Guaranteed Additions of Rs 50 per Rs 1,000 of Basic Sum Assured accrued "
            "for each completed policy year. (Non-par: additions are guaranteed, not "
            "bonus-based.)"
        ),
        death_benefit=(
            "Sum Assured on Death (≥125% of Basic SA, ≥ 7× annualised premium) "
            "+ accrued Guaranteed Additions."
        ),
        key_benefits=[
            "Guaranteed additions instead of variable bonuses — fully predictable maturity value.",
            "Non-participating: the end-of-term amount is known up front.",
        ],
        aliases=["bima jyoti", "jyoti"],
    ),
    LICPolicy(
        name="LIC Jeevan Utsav",
        plan_no="871", uin="512N363V01", category="Whole Life + guaranteed income (non-participating)",
        term_range="Premium term 5–16 yrs; whole-life cover",
        sum_assured_basis="Basic Sum Assured chosen at outset (min Rs 5,00,000).",
        maturity_benefit=(
            "No fixed maturity date (whole-life). Regular Income Benefit of 10% of Basic "
            "Sum Assured every year for life, starting after the deferment period "
            "(Flexi Income option lets you accumulate and withdraw)."
        ),
        death_benefit=(
            "Sum Assured on Death (≥ 7× annualised premium, ≥105% of premiums) "
            "+ Guaranteed Additions of Rs 40 per Rs 1,000 Basic SA per year during the "
            "premium term."
        ),
        key_benefits=[
            "Guaranteed lifelong income of 10% of Sum Assured per year.",
            "Whole-life cover with guaranteed additions — no market risk.",
        ],
        aliases=["jeevan utsav", "utsav"],
    ),
    LICPolicy(
        name="LIC New Tech-Term",
        plan_no="954", uin="512N351V01", category="Pure-protection Term (non-participating)",
        term_range="10–40 years",
        sum_assured_basis="Sum Assured chosen at outset (min Rs 50,00,000 typical for online term).",
        maturity_benefit="No maturity benefit — this is a pure protection (term) plan; nothing is paid on surviving the term.",
        death_benefit=(
            "Sum Assured on Death paid to the nominee if death occurs during the term "
            "(Level Sum Assured or Increasing Sum Assured option). No survival/maturity payout."
        ),
        has_maturity_benefit=False,
        key_benefits=[
            "Highest cover for the lowest premium — pure life protection.",
            "No maturity value by design: premiums buy risk cover, not savings.",
        ],
        aliases=["tech term", "tech-term", "new tech term", "term plan", "term"],
    ),
    LICPolicy(
        name="LIC Jeevan Amar",
        plan_no="955", uin="512N332V01", category="Pure-protection Term (non-participating)",
        term_range="10–40 years",
        sum_assured_basis="Sum Assured chosen at outset (min Rs 25,00,000).",
        maturity_benefit="No maturity benefit — pure term protection; nothing is paid on surviving the term.",
        death_benefit=(
            "Sum Assured on Death to the nominee on death during the term (Level or "
            "Increasing Sum Assured). No survival/maturity payout."
        ),
        has_maturity_benefit=False,
        key_benefits=[
            "Offline pure-term cover with level or increasing sum assured.",
            "No maturity value by design.",
        ],
        aliases=["jeevan amar", "amar", "new jeevan amar"],
    ),
    LICPolicy(
        name="LIC Jeevan Akshay VII",
        plan_no="857", uin="512N337V03", category="Immediate Annuity / Pension (non-participating)",
        term_range="Lifelong annuity (single premium)",
        sum_assured_basis="Purchase Price (single premium) paid once; min annuity Rs 1,000/month.",
        maturity_benefit=(
            "No maturity lump sum — an immediate annuity. It pays a guaranteed pension "
            "for life from the chosen frequency; under return-of-purchase-price options "
            "the purchase price is returned to the nominee on death."
        ),
        death_benefit=(
            "Depends on the annuity option chosen: some options pay nothing on death, "
            "others return the Purchase Price or continue to a joint annuitant."
        ),
        has_maturity_benefit=False,
        key_benefits=[
            "Guaranteed lifelong pension from a single premium — 10 annuity options.",
            "Return-of-Purchase-Price options pay the corpus back to the nominee.",
        ],
        aliases=["jeevan akshay", "akshay", "annuity", "pension"],
    ),
    LICPolicy(
        name="LIC Jeevan Tarun",
        plan_no="934", uin="512N299V02", category="Children's Money Back (participating)",
        term_range="Cover to age 25 (entry age 0–12)",
        sum_assured_basis="Basic Sum Assured chosen at outset (min Rs 75,000).",
        maturity_benefit=(
            "Survival benefits between ages 20 and 24 (a percentage of Sum Assured each "
            "year, per the chosen option). At maturity (age 25): the balance of Sum "
            "Assured + vested bonuses + final bonus."
        ),
        death_benefit=_PAR_DEATH,
        key_benefits=[
            "Designed to fund a child's higher-education/early-career years.",
            "Four options varying the split between annual survival benefits and final maturity.",
        ],
        aliases=["jeevan tarun", "tarun", "children", "child plan"],
    ),
]


def _norm(text: str) -> str:
    return " ".join(text.lower().replace("-", " ").split())


# Pre-computed lookup keys: canonical names + aliases -> policy.
_KEYS: dict[str, LICPolicy] = {}
for _p in REGISTRY:
    _KEYS[_norm(_p.name)] = _p
    _KEYS[_norm(_p.name).replace("lic ", "")] = _p
    for _a in _p.aliases:
        _KEYS[_norm(_a)] = _p


def match_policy(name: str) -> LICPolicy | None:
    """Best-effort match of a free-text policy name to a known plan.

    Tries, in order: exact normalised match, substring match against any known
    key, then fuzzy (difflib) match. Returns ``None`` if nothing is close, in
    which case the advisor relies purely on web-search results.
    """
    q = _norm(name)
    if not q:
        return None
    if q in _KEYS:
        return _KEYS[q]
    # Substring: user typed "jeevan labh policy details" etc. Prefer the
    # longest (most specific) matching key so "money back 25" doesn't get
    # captured by the shorter "money back" alias of another plan.
    candidates = [key for key in _KEYS if key in q or q in key]
    if candidates:
        return _KEYS[max(candidates, key=len)]
    close = difflib.get_close_matches(q, list(_KEYS), n=1, cutoff=0.6)
    return _KEYS[close[0]] if close else None


def all_policy_names() -> list[str]:
    """Canonical names of every plan in the registry (for the UI picker)."""
    return [p.name for p in REGISTRY]
