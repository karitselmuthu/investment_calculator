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


def fetch_quote(code: str) -> tuple[float, str, float | None]:
    """(NAV, last-updated date, trailing annual return %) for one scheme code.

    The return is the 5-year figure, else the 3-year one; ``None`` for schemes
    younger than 3 years (a 1-year number is too noisy to project from).
    """
    r = fetch_scheme_returns(code)
    ret = r.returns.get("5Y")
    if ret is None:
        ret = r.returns.get("3Y")
    return r.nav, r.last_updated, ret


def holdings_values(rows: list[dict], scheme_map: dict[str, str],
                    get_quote: Callable[[str], tuple[float, str, float | None]]):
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
            nav, asof, ret = get_quote(scheme_map[name])
        except Exception as e:  # network / unexpected payload: report and skip
            errors.append(f"{name}: {e}")
            continue
        value = float(units) * nav
        totals[acct] += value
        details.append({"Account": acct, "Scheme": name, "Units": float(units),
                        "NAV (Rs)": nav, "As of": asof, "Value (Rs)": value,
                        "Past return (% p.a.)": ret})
    return totals, details, errors


def blended_return(details: list[dict], account: str) -> float | None:
    """Value-weighted past return (%) over an account's holdings.

    Uses only holdings that have a return figure; ``None`` if there are none, so
    the caller falls back to its typed assumption.
    # ponytail: weights are today's values; ignores future rebalancing of the mix."""
    rows = [d for d in details if d["Account"] == account and d["Past return (% p.a.)"] is not None
            and d["Value (Rs)"] > 0]
    total = sum(d["Value (Rs)"] for d in rows)
    if total <= 0:
        return None
    return sum(d["Value (Rs)"] * d["Past return (% p.a.)"] for d in rows) / total


def _selfcheck() -> None:
    rows = [{"Account": "Tier I", "Scheme": "A", "Units": 100.0},
            {"Account": "Tier I", "Scheme": "C", "Units": 100.0},
            {"Account": "MSF", "Scheme": "B", "Units": 10.0},
            {"Account": "MSF", "Scheme": "B", "Units": float("nan")},  # blank cell
            {"Account": "MSF", "Scheme": "Unknown", "Units": 5.0},
            {"Account": "MSF", "Scheme": "BAD", "Units": 5.0}]
    smap = {"A": "a", "B": "b", "C": "c", "BAD": "bad"}

    def quote(code):
        if code == "bad":
            raise RuntimeError("down")
        return {"a": (50.0, "01-12-2026", 10.0), "c": (10.0, "01-12-2026", 5.0),
                "b": (12.5, "01-12-2026", None)}[code]

    totals, details, errors = holdings_values(rows, smap, quote)
    assert totals == {"Tier I": 6000.0, "MSF": 125.0} and len(details) == 3 and len(errors) == 1
    # (5000*10 + 1000*5) / 6000
    assert abs(blended_return(details, "Tier I") - 55000 / 6000) < 1e-9
    assert blended_return(details, "MSF") is None  # no return history -> fall back to typed


if __name__ == "__main__":
    _selfcheck()
    print("ok")
