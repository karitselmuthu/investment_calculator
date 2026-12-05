from wealth_engine.planner import _selfcheck


def test_required_monthly():
    _selfcheck()


def test_lic_premiums():
    from lic_engine.holdings import _selfcheck as lic_check
    lic_check()
