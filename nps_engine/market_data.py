"""Live NPS scheme performance data.

Source: npsnav.in's public JSON API (no key required, unlimited
non-commercial use per their disclaimer). It compiles official daily NAV
disclosures published by Protean eGov Technologies and NPS Trust, so the
NAVs match your CRA statement exactly — verified against a real statement
during development.

This module only covers the retail/individual ("POP") Tier I E/C/G/A
schemes — one set per Pension Fund Manager — which is the set relevant to
an individual subscriber deciding whether to switch.
"""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import requests

from .pfm_registry import find_pfm

BASE_URL = "https://npsnav.in/api"
SOURCE_NOTE = (
    "Scheme NAV/returns from npsnav.in (compiled from Protean/NPS Trust public "
    "disclosures), for personal non-commercial use."
)

_RETAIL_TIER1_RE = re.compile(r"SCHEME\s+([ECGA])\s*-\s*TIER\s*I(\s*POP)?$")


@dataclass
class SchemeReturns:
    pfm: str
    scheme: str  # E/C/G/A
    scheme_code: str
    nav: float
    returns: dict  # keys like "1Y", "3Y", "5Y" -> percent (float) or None
    last_updated: str


def _canonical_pfm(scheme_name: str) -> str | None:
    return find_pfm(scheme_name)


def fetch_retail_tier1_scheme_codes(session: requests.Session | None = None) -> dict[str, dict[str, str]]:
    """Returns {pfm_canonical_name: {scheme_letter: scheme_code}}."""
    session = session or requests
    resp = session.get(f"{BASE_URL}/schemes", timeout=15)
    resp.raise_for_status()
    codes: dict[str, dict[str, str]] = {}
    for code, name in resp.json()["data"]:
        m = _RETAIL_TIER1_RE.search(name.upper().strip())
        if not m:
            continue
        pfm = _canonical_pfm(name)
        if not pfm:
            continue
        codes.setdefault(pfm, {})[m.group(1)] = code
    return codes


def fetch_scheme_returns(scheme_code: str, session: requests.Session | None = None) -> SchemeReturns:
    session = session or requests
    resp = session.get(f"{BASE_URL}/detailed/{scheme_code}", timeout=15)
    resp.raise_for_status()
    d = resp.json()
    returns = {}
    for period in ("1D", "7D", "1M", "3M", "6M", "1Y", "3Y", "5Y"):
        val = d.get(period)
        returns[period] = float(val) if val not in (None, "") else None
    scheme_letter_match = re.search(r"SCHEME\s+([ECGA])\b", d["Scheme Name"].upper())
    return SchemeReturns(
        pfm=_canonical_pfm(d["PFM Name"]) or d["PFM Name"],
        scheme=scheme_letter_match.group(1) if scheme_letter_match else "?",
        scheme_code=scheme_code,
        nav=float(d["NAV"]),
        returns=returns,
        last_updated=d["Last Updated"],
    )


def fetch_all_retail_tier1_returns() -> dict[str, dict[str, SchemeReturns]]:
    """Returns {pfm_canonical_name: {scheme_letter: SchemeReturns}} for
    every PFM's retail Tier I E/C/G/A schemes. Fetches in parallel since
    this is ~44 independent small API calls."""
    with requests.Session() as session:
        codes = fetch_retail_tier1_scheme_codes(session)
        jobs = [(pfm, letter, code) for pfm, scheme_map in codes.items() for letter, code in scheme_map.items()]

        result: dict[str, dict[str, SchemeReturns]] = {pfm: {} for pfm in codes}
        with ThreadPoolExecutor(max_workers=16) as pool:
            futures = {pool.submit(fetch_scheme_returns, code, session): (pfm, letter) for pfm, letter, code in jobs}
            for future, (pfm, letter) in futures.items():
                result[pfm][letter] = future.result()
    return result
