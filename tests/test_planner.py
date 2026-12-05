from wealth_engine.planner import _selfcheck


def test_required_monthly():
    _selfcheck()


def test_lic_premiums():
    from lic_engine.holdings import _selfcheck as lic_check
    lic_check()


def test_wealth_page_with_no_saved_lic(tmp_path, monkeypatch):
    """Regression: empty LIC store must not crash the data editor."""
    import lic_engine.store as store
    monkeypatch.setattr(store, "STORE_PATH", str(tmp_path / "none.json"))
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("pages/8_Wealth_Analyser.py", default_timeout=60).run()
    assert not at.exception, at.exception
    at.button[-1].click().run()
    assert not at.exception, at.exception


def test_assets_math():
    from wealth_engine.assets import _selfcheck as assets_check
    assets_check()


def test_wealth_page_new_assets(tmp_path, monkeypatch):
    import lic_engine.store as store
    monkeypatch.setattr(store, "STORE_PATH", str(tmp_path / "none.json"))
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("pages/8_Wealth_Analyser.py", default_timeout=60).run()
    assert not at.exception, at.exception
    at.button[-1].click().run()
    base = at.metric[0].value
    at.number_input(key="w_np_c").set_value(5000.0).run()   # NPS pension account
    at.button[-1].click().run()
    assert not at.exception, at.exception
    labels = [m.label for m in at.metric]
    assert "NPS corpus (all accounts)" in labels and "FDs" in labels
    assert "NPS monthly pension" not in labels
    assert at.metric[0].value != base  # the new account raised the projection


def test_nav_holdings_math():
    from wealth_engine.nav import _selfcheck as nav_check
    nav_check()


import pytest


@pytest.fixture(autouse=True)
def _offline_nav(monkeypatch):
    """Keep page tests off the network: fake scheme list."""
    import wealth_engine.nav as nav
    monkeypatch.setattr(nav, "fetch_scheme_list", lambda: {"Fake Scheme": "x"})


@pytest.fixture(autouse=True)
def _no_local_policy_details(monkeypatch, tmp_path):
    """Tests must never read the owner's real policy_details.local.json."""
    import lic_engine.store as store
    monkeypatch.setattr(store, "LOCAL_DETAILS_PATH", str(tmp_path / "no_details.json"))


_JUNK_AND_REAL = [
    {},
    {"Plan": "Jeevan Anand Plan 149", "Sum assured (Rs)": 100000, "Maturity year": 2028},
    {"Plan": "Jeevan Utsav Plan 871", "Sum assured (Rs)": 1000000,
     "Annual income (Rs, optional)": 100000, "Income start year": 2030},
    {"Plan": "New Jeevan Anand Plan 815", "Sum assured (Rs)": 1600000, "Maturity year": 2032},
]


def test_keep_only_my_two_policies():
    from lic_engine.holdings import keep_only
    out = keep_only(_JUNK_AND_REAL)
    assert [r["Plan"] for r in out] == ["Jeevan Utsav Plan 871", "New Jeevan Anand Plan 815"]
    assert [r["Premium frequency"] for r in out] == ["Half-yearly", "Annual"]
    # a wanted plan with no row is added from the defaults
    out2 = keep_only([_JUNK_AND_REAL[3]])
    assert [r["Plan"] for r in out2] == ["Jeevan Utsav", "New Jeevan Anand Plan 815"]


def test_keep_only_button_backs_up_and_saves(tmp_path, monkeypatch):
    import json
    import lic_engine.store as store
    from streamlit.testing.v1 import AppTest
    f = tmp_path / "lic.json"
    f.write_text(json.dumps(_JUNK_AND_REAL))
    monkeypatch.setattr(store, "STORE_PATH", str(f))
    at = AppTest.from_file("pages/8_Wealth_Analyser.py", default_timeout=60).run()
    next(b for b in at.button if b.label.startswith("Keep only my two policies")).click().run()
    assert not at.exception, at.exception
    saved = json.loads(f.read_text())
    assert [r["Plan"] for r in saved] == ["Jeevan Utsav Plan 871", "New Jeevan Anand Plan 815"]
    # The page re-saves a tidied copy on load, so the backup is that copy: same rows and
    # values as the original, though not byte-identical.
    bak = json.loads((tmp_path / "lic.json.bak").read_text())
    # (the blank row is never stored any more, so it is not in the backup either)
    assert [r["Plan"] for r in bak] == [r["Plan"] for r in _JUNK_AND_REAL if r.get("Plan")]
    assert bak[1]["Sum assured (Rs)"] == 1000000 and bak[2]["Maturity year"] == 2032


def test_store_never_loads_or_saves_blank_rows(tmp_path):
    from lic_engine.store import load_policies, save_policies
    f = str(tmp_path / "s.json")
    real = {"Plan": "New Jeevan Anand", "Sum assured (Rs)": 1600000, "Maturity year": 2032}
    blanks = [{}, {"Plan": "", "Premium frequency": "Annual"}, {"Plan": None, "Sum assured (Rs)": float("nan")}]
    save_policies(blanks + [real] + blanks, f)
    assert [r["Plan"] for r in load_policies(f)] == ["New Jeevan Anand"]
    # an already-polluted file loads clean too
    import json
    (tmp_path / "old.json").write_text(json.dumps(blanks + [real]))
    assert len(load_policies(str(tmp_path / "old.json"))) == 1


def test_stale_session_never_overwrites_a_cleaned_file(tmp_path, monkeypatch):
    """Regression: a page's old in-memory copy of the LIC list was saved back over a
    cleaned file, bringing the deleted '22y term' rows back."""
    import json
    import os
    import lic_engine.store as store
    from streamlit.testing.v1 import AppTest
    junk = [{"Policy no. (label only)": f"{n}y term", "Plan": "Jeevan Anand Plan 149",
             "Sum assured (Rs)": 100000, "Maturity year": 2028} for n in (22, 23, 24)]
    real = [{"Plan": "Jeevan Utsav", "Sum assured (Rs)": 1000000,
             "Annual income (Rs, optional)": 100000, "Income start year": 2030},
            {"Plan": "New Jeevan Anand", "Sum assured (Rs)": 1600000, "Maturity year": 2032}]
    f = tmp_path / "lic.json"
    monkeypatch.setattr(store, "STORE_PATH", str(f))
    for page in ("pages/4_Portfolio.py", "pages/8_Wealth_Analyser.py", "pages/7_LIC_Policy_Advisor.py"):
        f.write_text(json.dumps(junk + real))
        at = AppTest.from_file(page, default_timeout=60).run()      # this session reads all 5 rows
        f.write_text(json.dumps(real))                              # the file is cleaned down to 2
        os.utime(f, (f.stat().st_atime + 5, f.stat().st_mtime + 5))  # make the change visible
        at.run()                                                    # the same session reruns the page
        assert [r.get("Plan") for r in json.loads(f.read_text())] == ["Jeevan Utsav", "New Jeevan Anand"], page


_DETAILS = [
    {"Plan": "Jeevan Utsav", "Sum assured (Rs)": 1000000, "Annual income (Rs, optional)": 100000,
     "Income start year": 2034, "Premium frequency": "Half-yearly", "Premium paid until (year)": 2033},
    {"Plan": "New Jeevan Anand", "Sum assured (Rs)": 1600000, "Maturity year": 2032,
     "Expected maturity value (Rs, optional)": 2759733, "Premium frequency": "Annual",
     "Premium paid until (year)": 2030},
]


def test_statement_details_give_the_right_value_in_each_year():
    from datetime import date
    from lic_engine.holdings import keep_only, policy_from_row, total_value_at
    saved = [{"Plan": "New Jeevan Anand Plan 815", "Sum assured (Rs)": 1600000, "Maturity year": 2032,
              "Premium (Rs, optional)": 40000},           # a premium the user typed in
             {"Plan": "Jeevan Anand Plan 149", "Sum assured (Rs)": 100000, "Maturity year": 2028}]
    rows = keep_only(saved, details=_DETAILS)
    assert [r["Plan"] for r in rows] == ["Jeevan Utsav", "New Jeevan Anand Plan 815"]
    assert rows[1]["Premium (Rs, optional)"] == 40000            # typed premium survives the overlay
    pols = [policy_from_row(r) for r in rows]
    assert all(pols)
    year = lambda y: total_value_at(pols, date(y, 3, 31))
    assert year(2031) == 0                                        # nothing payable yet
    assert year(2032) == 2759733                                  # Anand matures (FY end 2032)
    assert year(2034) == 2759733 + 100000                         # + first Utsav income
    assert year(2043) == 2759733 + 10 * 100000                    # 2034..2043 = 10 payments
    assert pols[0].frequency == "Half-yearly" and pols[1].frequency == "Annual"


def test_load_local_details(tmp_path):
    import json
    from lic_engine.store import load_local_details
    assert load_local_details(str(tmp_path / "missing.json")) == []
    f = tmp_path / "d.json"
    f.write_text(json.dumps([{"Plan": "X", "Sum assured (Rs)": 1, "_source": "note", "junk": 2}, "not a row"]))
    assert load_local_details(str(f)) == [{"Plan": "X", "Sum assured (Rs)": 1}]
