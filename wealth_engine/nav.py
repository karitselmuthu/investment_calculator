"""NPS balance from units x live NAV, for the Wealth Analyser.

Scheme list and NAVs come from npsnav.in via ``nps_engine.market_data`` (same
source as the NPS Scheme Advisor). Only a scheme *name/code* is requested — no
personal data (PRAN, name, units) is ever sent; units are multiplied locally.
"""

from typing import Callable

import requests

from nps_engine.market_data import BASE_URL, fetch_scheme_returns

ACCOUNTS = ("Tier I", "MSF")


def fetch_scheme_list() -> dict[str, str]:
    """{scheme name: scheme code} for every scheme the NAV service lists."""
    resp = requests.get(f"{BASE_URL}/schemes", timeout=15)
    resp.raise_for_status()
    return {name: code for code, name in resp.json()["data"]}


def fetch_nav(code: str) -> tuple[float, str]:
    """(NAV, last-updated date) for one scheme code."""
    r = fetch_scheme_returns(code)
    return r.nav, r.last_updated


def holdings_values(rows: list[dict], scheme_map: dict[str, str],
                    get_nav: Callable[[str], tuple[float, str]]):
    """Value each (Account, Scheme, Units) row at its NAV.

    Returns ({account: total value}, [detail row per valued holding], [error strings]).
    Rows that are blank, have an unknown scheme/account, or whose NAV lookup fails
    are skipped (failures are reported, never guessed).
    """
    totals = {a: 0.0 for a in ACCOUNTS}
    details, errors = [], []
    for r in rows:
        acct, name, units = r.get("Account"), r.get("Scheme"), r.get("Units")
        if acct not in totals or name not in scheme_map or units is None or units != units:
            continue
        try:
            nav, asof = get_nav(scheme_map[name])
        except Exception as e:  # network / unexpected payload: report and skip
            errors.append(f"{name}: {e}")
            continue
        value = float(units) * nav
        totals[acct] += value
        details.append({"Account": acct, "Scheme": name, "Units": float(units),
                        "NAV (Rs)": nav, "As of": asof, "Value (Rs)": value})
    return totals, details, errors


def _selfcheck() -> None:
    rows = [{"Account": "Tier I", "Scheme": "A", "Units": 100.0},
            {"Account": "MSF", "Scheme": "B", "Units": 10.0},
            {"Account": "MSF", "Scheme": "B", "Units": float("nan")},  # blank cell
            {"Account": "MSF", "Scheme": "Unknown", "Units": 5.0},
            {"Account": "MSF", "Scheme": "BAD", "Units": 5.0}]
    smap = {"A": "a", "B": "b", "BAD": "bad"}

    def nav(code):
        if code == "bad":
            raise RuntimeError("down")
        return {"a": 50.0, "b": 12.5}[code], "01-12-2026"

    totals, details, errors = holdings_values(rows, smap, nav)
    assert totals == {"Tier I": 5000.0, "MSF": 125.0} and len(details) == 2 and len(errors) == 1


if __name__ == "__main__":
    _selfcheck()
    print("ok")
