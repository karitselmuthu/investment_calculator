"""Current PFRDA rules on switching PFM/scheme, hardcoded with citations.

Verified via web research on 2026-07-02. Rules can change — re-verify
periodically against pfrda.org.in rather than trusting this file blindly
after a long gap.
"""

from dataclasses import dataclass
from datetime import date

from .models import NPSStatement

RULES_VERIFIED_ON = date(2026, 7, 2)

PFM_CHANGE_LIMIT_PER_FY = 1
SCHEME_PREF_CHANGE_LIMIT_PER_FY = 4  # includes switching between Active and Auto choice

MSF_EFFECTIVE_DATE = date(2025, 10, 1)
MSF_CITATION = (
    "PFRDA Circular PFRDA/2025/09/REG-PF/01 (16-Sep-2025): Multiple Scheme "
    "Framework (MSF) for non-government sector subscribers, effective 1-Oct-2025."
)
PFM_CHANGE_CITATION = (
    "PFRDA/CRA rules (via npscra.nsdl.co.in \"Scheme Preference & Investment "
    "Option in Tier I Account\" and finlib.in summary): PFM may be changed once "
    "per financial year."
)
SCHEME_PREF_CITATION = (
    "PFRDA rules (finlib.in / Business Standard, Dec-2021 update): scheme "
    "preference (including Active/Auto choice) may be changed up to 4 times "
    "per financial year, online via the eNPS/CRA portal, T+4 settlement."
)


@dataclass
class SwitchEligibility:
    fy_label: str
    pfm_changes_used: int
    pfm_change_allowed: bool
    scheme_pref_changes_used: int
    scheme_pref_change_allowed: bool
    msf_available: bool
    notes: list[str]


def _classify(description: str) -> str:
    d = description.lower()
    if "regulatory" in d or "rebalanc" in d:
        return "regulatory"
    if "pfm" in d and "change" in d:
        return "pfm_change"
    if "scheme preference" in d or "asset allocation" in d or "investment option" in d:
        return "scheme_pref_change"
    return "other"


def check_switch_eligibility(statement: NPSStatement, as_of: date | None = None) -> SwitchEligibility:
    as_of = as_of or date.today()
    fy_start_year = as_of.year if as_of.month >= 4 else as_of.year - 1
    changes = statement.changes_this_fy(as_of)

    pfm_changes = sum(1 for c in changes if _classify(c.description) == "pfm_change")
    scheme_changes = sum(1 for c in changes if _classify(c.description) == "scheme_pref_change")
    unclassified = [c for c in changes if _classify(c.description) == "other"]

    notes = [PFM_CHANGE_CITATION, SCHEME_PREF_CITATION]
    if as_of >= MSF_EFFECTIVE_DATE:
        notes.append(MSF_CITATION)
    if unclassified:
        notes.append(
            f"{len(unclassified)} change event(s) this FY had an unrecognised description and "
            "weren't counted against either quota — check them manually: "
            + "; ".join(f"{c.txn_date}: {c.description}" for c in unclassified)
        )

    return SwitchEligibility(
        fy_label=f"{fy_start_year}-{str(fy_start_year + 1)[-2:]}",
        pfm_changes_used=pfm_changes,
        pfm_change_allowed=pfm_changes < PFM_CHANGE_LIMIT_PER_FY,
        scheme_pref_changes_used=scheme_changes,
        scheme_pref_change_allowed=scheme_changes < SCHEME_PREF_CHANGE_LIMIT_PER_FY,
        msf_available=as_of >= MSF_EFFECTIVE_DATE,
        notes=notes,
    )
