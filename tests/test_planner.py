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
