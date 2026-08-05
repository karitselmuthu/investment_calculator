"""Compares the subscriber's current NPS scheme against alternatives and
recommends whether to stay, switch PFM, or (since Oct-2025) add a second
scheme under the Multiple Scheme Framework instead of switching outright.
"""

from dataclasses import dataclass, field
from datetime import date

from .models import NPSStatement
from .market_data import SchemeReturns
from .rules import check_switch_eligibility, SwitchEligibility, MSF_EFFECTIVE_DATE

MIN_DATA_PERIOD = "1Y"  # minimum track record required to consider a scheme
SWITCH_MARGIN_PERCENT = 1.0  # blended return must beat current by this much to recommend switching


@dataclass
class PFMBlendedReturn:
    pfm: str
    blended_returns: dict  # period -> float | None
    has_min_data: bool


@dataclass
class AdvisorResult:
    current_pfm: str
    current_blended: dict
    alternatives: list[PFMBlendedReturn]
    best_alternative: PFMBlendedReturn | None
    eligibility: SwitchEligibility
    recommendation: str
    reasoning: list[str] = field(default_factory=list)


def _blend(allocation: dict[str, float], scheme_returns: dict[str, SchemeReturns], period: str) -> float | None:
    """Weighted-average return for `period`, given {scheme_letter: pct} and
    that PFM's {scheme_letter: SchemeReturns}. None if any held scheme is
    missing data for this period (can't honestly blend a partial number)."""
    total = 0.0
    for scheme_letter, pct in allocation.items():
        sr = scheme_returns.get(scheme_letter)
        if sr is None or sr.returns.get(period) is None:
            return None
        total += sr.returns[period] * (pct / 100)
    return total


def compare(statement: NPSStatement, market: dict[str, dict[str, SchemeReturns]], as_of: date | None = None) -> AdvisorResult:
    as_of = as_of or date.today()
    allocation = {h.scheme: h.percentage for h in statement.holdings}
    current_pfm = statement.current_pfms[0] if statement.current_pfms else "Unknown"

    current_scheme_returns = market.get(current_pfm, {})
    current_blended = {
        period: _blend(allocation, current_scheme_returns, period)
        for period in ("1Y", "3Y", "5Y")
    }

    alternatives: list[PFMBlendedReturn] = []
    for pfm, scheme_returns in market.items():
        if pfm == current_pfm:
            continue
        blended = {period: _blend(allocation, scheme_returns, period) for period in ("1Y", "3Y", "5Y")}
        has_min_data = blended[MIN_DATA_PERIOD] is not None
        alternatives.append(PFMBlendedReturn(pfm=pfm, blended_returns=blended, has_min_data=has_min_data))

    eligible_alternatives = [a for a in alternatives if a.has_min_data]
    eligible_alternatives.sort(key=lambda a: a.blended_returns["1Y"], reverse=True)
    best_alternative = eligible_alternatives[0] if eligible_alternatives else None

    eligibility = check_switch_eligibility(statement, as_of)

    reasoning = []
    current_1y = current_blended["1Y"]
    if current_1y is None:
        recommendation = (
            "Can't fully evaluate — your current PFM's scheme(s) don't have a full 1-year "
            "return history yet, so no reliable stay/switch comparison can be made."
        )
        reasoning.append("Current portfolio's blended 1-year return is unavailable (insufficient data).")
    elif best_alternative is None:
        recommendation = "Stay — no alternative PFM has a full 1-year track record to compare against yet."
    else:
        gap = best_alternative.blended_returns["1Y"] - current_1y
        reasoning.append(
            f"Your current blend ({current_pfm}) returned {current_1y:.2f}% over 1Y, vs "
            f"{best_alternative.pfm} at {best_alternative.blended_returns['1Y']:.2f}% "
            f"using the same {', '.join(f'{k}:{v:.0f}%' for k, v in allocation.items())} allocation weights."
        )
        if gap < SWITCH_MARGIN_PERCENT:
            recommendation = f"Stay with {current_pfm} — no alternative beats it by a meaningful margin (>{SWITCH_MARGIN_PERCENT:.0f} pts) over 1 year."
        else:
            reasoning.append(f"That's a {gap:.2f} point gap over 1 year, above the {SWITCH_MARGIN_PERCENT:.0f}-point noise margin used here.")
            three_y_current = current_blended["3Y"]
            three_y_best = best_alternative.blended_returns["3Y"]
            if three_y_current is not None and three_y_best is not None:
                reasoning.append(f"Over 3Y: {current_pfm} {three_y_current:.2f}% vs {best_alternative.pfm} {three_y_best:.2f}%.")
                consistent = three_y_best > three_y_current
            else:
                consistent = None

            if eligibility.msf_available:
                recommendation = (
                    f"Consider adding {best_alternative.pfm} as a second scheme under the Multiple Scheme "
                    f"Framework (available since {MSF_EFFECTIVE_DATE.strftime('%d-%b-%Y')}) "
                    f"rather than fully switching — you keep your {current_pfm} track record and diversify PFM risk."
                )
                if consistent is False:
                    recommendation += " Note: the 1Y edge doesn't hold up over 3Y, so weight this as a smaller allocation if you do add it."
            elif eligibility.pfm_change_allowed:
                recommendation = f"Switch PFM to {best_alternative.pfm} — you still have your once-a-year PFM change available for {eligibility.fy_label}."
                if consistent is False:
                    recommendation += " Caveat: the outperformance is 1Y-only and doesn't hold over 3Y — treat as lower-confidence."
            else:
                recommendation = (
                    f"{best_alternative.pfm} looks better, but you've already used your PFM change for "
                    f"{eligibility.fy_label} — you'll need to wait until next financial year."
                )

    return AdvisorResult(
        current_pfm=current_pfm,
        current_blended=current_blended,
        alternatives=sorted(alternatives, key=lambda a: (a.blended_returns["1Y"] is None, -(a.blended_returns["1Y"] or -999))),
        best_alternative=best_alternative,
        eligibility=eligibility,
        recommendation=recommendation,
        reasoning=reasoning,
    )
