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
