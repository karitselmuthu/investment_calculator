"""Current statutory interest rates for the schemes in this app, each sourced
from the body that actually administers it.

The app runs locally and cannot itself call a web-search engine at runtime, so
each rate below was confirmed by web search against the official government
source on ``VERIFIED_ON`` and is stored here with that source URL. Pages read
these as their default rate and surface the source link so the number can be
re-checked at any time.

Re-verify at the source URLs:
  - PPF (small savings): reset **quarterly** by the Ministry of Finance.
  - EPF: declared **annually** by EPFO / the Central Board of Trustees.
  - NPS: market-linked — there is no fixed statutory rate; live scheme returns
    come from ``nps_engine.market_data`` (official NAVs via npsnav.in).
  - APY: contributions and corpus are fixed by the PFRDA chart; an ~8% notional
    return underlies the government guarantee, so there is no separate rate to
    look up.
"""

from dataclasses import dataclass
from datetime import date

# The date the rates below were last confirmed against their government source.
VERIFIED_ON = date(2026, 7, 2)


@dataclass(frozen=True)
class GovtRate:
    scheme: str
    rate_percent: float | None   # None => market-linked / no single published rate
    source_name: str
    source_url: str
    period: str
    note: str = ""

    @property
    def is_market_linked(self) -> bool:
        return self.rate_percent is None


RATES: dict[str, GovtRate] = {
    "PPF": GovtRate(
        scheme="PPF",
        rate_percent=7.1,
        source_name="National Savings Institute, Dept. of Economic Affairs, Min. of Finance",
        source_url="https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=132",
        period="Q2 FY2026-27 (Jul-Sep 2026)",
        note="Reset quarterly; unchanged for 9 straight quarters (since Q2 FY2020-21).",
    ),
    "EPF": GovtRate(
        scheme="EPF",
        rate_percent=8.25,
        source_name="EPFO, Ministry of Labour & Employment",
        source_url="https://www.epfindia.gov.in/site_docs/PDFs/MiscPDFs/InterestRate_OnPFAccumulationsSince1952.pdf",
        period="FY2025-26",
        note="Declared annually by EPFO/CBT; unchanged for 3 consecutive years.",
    ),
    "NPS": GovtRate(
        scheme="NPS",
        rate_percent=None,
        source_name="PFRDA / NPS Trust (official daily NAVs via npsnav.in)",
        source_url="https://npsnav.in",
        period="market-linked",
        note="No fixed statutory rate — use the live scheme returns feed or your statement XIRR.",
    ),
    "APY": GovtRate(
        scheme="APY",
        rate_percent=8.0,
        source_name="PFRDA (Atal Pension Yojana contribution chart)",
        source_url="https://www.pfrda.org.in",
        period="guaranteed",
        note="Contributions/corpus are fixed by the PFRDA chart; ~8% notional underlies the guarantee.",
    ),
}


def get_rate(scheme: str) -> GovtRate:
    """Return the web-verified government rate record for a scheme key
    ('PPF' | 'EPF' | 'NPS' | 'APY')."""
    return RATES[scheme]
