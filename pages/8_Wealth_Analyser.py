import streamlit as st
from datetime import date

from ppf_engine.models import Transaction
from pf_engine.models import PFAccount, employer_pf_portion
from apy_engine.models import APYAccount, APYContribution, PENSION_SLABS, monthly_contribution
from portfolio_engine.aggregator import (
    PPFSpec, PFSpec, NPSSpec, APYSpec, build_portfolio, RETIREMENT_YEAR,
)
from wealth_engine.planner import required_monthly
from common.rates import get_rate, VERIFIED_ON

st.set_page_config(page_title="Wealth Analyser", page_icon="\U0001F4B0", layout="wide")
st.title("Wealth Analyser")
st.write("Enter **today's balances** — no statements needed. Set a target corpus and "
         "the app tells you the extra monthly saving required to reach it.")
st.caption(f"Default rates are government figures verified on {VERIFIED_ON:%d-%b-%Y}. "
           "LIC policies (premium frequency + web-looked-up outcomes) are coming in the next step.")

today = date.today()

# ---------------------------------------------------------------- Inputs ----
st.subheader("1. Today's balances & current contributions")
c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("**PPF**")
    ppf_open = st.date_input("Opening date", value=date(2020, 4, 1), key="w_ppf_open")
    ppf_bal = st.number_input("Balance today (Rs)", 0.0, value=500000.0, step=10000.0, key="w_ppf_bal")
    ppf_cont = st.number_input("Monthly deposit (Rs)", 0.0, 12500.0, 5000.0, 500.0, key="w_ppf_c",
                               help="PPF allows at most Rs 1.5 lakh a year (Rs 12,500/month).")
with c2:
    st.markdown("**PF (EPF)**")
    pf_bal = st.number_input("Balance today (Rs)", 0.0, value=800000.0, step=10000.0, key="w_pf_bal")
    pf_emp = st.number_input("Your monthly (Rs)", 0.0, value=6000.0, step=500.0, key="w_pf_e")
    pf_empr_in = st.number_input("Employer monthly (Rs)", 0.0, value=6000.0, step=500.0, key="w_pf_r")
    pf_split = st.checkbox("Employer amount is the full 12% (split off EPS)", key="w_pf_split")
with c3:
    st.markdown("**NPS (Tier I)**")
    nps_bal = st.number_input("Value today (Rs)", 0.0, value=800000.0, step=10000.0, key="w_nps_bal")
    nps_cont = st.number_input("Monthly contribution (Rs)", 0.0, value=5000.0, step=500.0, key="w_nps_c")
    nps_ret = st.number_input("Expected return (%)", 0.0, value=10.0, step=0.5, key="w_nps_r")

c1, c2, c3, c4 = st.columns(4)
apy_on = c1.checkbox("I have APY", value=True, key="w_apy_on")
apy_slab = c2.selectbox("APY pension slab", PENSION_SLABS, index=4, key="w_apy_s",
                        format_func=lambda p: f"Rs {p:,}", disabled=not apy_on)
apy_age = c3.number_input("APY entry age", 18, 40, 30, key="w_apy_a", disabled=not apy_on)
apy_bal = c4.number_input("APY corpus today (Rs)", 0.0, value=0.0, step=1000.0,
                          key="w_apy_b", disabled=not apy_on)

st.subheader("2. Goal")
c1, c2, c3 = st.columns(3)
retire_year = c1.number_input("Retirement year (March year-end)", today.year + 1, 2060,
                              RETIREMENT_YEAR, key="w_ret")
target = c2.number_input("Target corpus (Rs)", 0.0, value=30_000_000.0, step=500_000.0, key="w_target")
vehicle = c3.selectbox("Put the extra saving into", ["NPS", "PPF"], key="w_veh",
                       help="PPF is limited to Rs 12,500/month in total.")


# ---------------------------------------------------------------- Engine ----
def final_total(extra: float) -> float:
    ppf_m = ppf_cont + (extra if vehicle == "PPF" else 0.0)
    nps_m = nps_cont + (extra if vehicle == "NPS" else 0.0)
    end = date(int(retire_year), 3, 31)
    ppf = PPFSpec(account_open_date=ppf_open,
                  historical_transactions=[Transaction(today, "deposit", ppf_bal)],
                  future_monthly_deposit=ppf_m,
                  future_annual_rate_percent=float(get_rate("PPF").rate_percent))
    pf = PFSpec(account=PFAccount(
        current_balance=pf_bal, monthly_employee=pf_emp,
        monthly_employer_to_pf=employer_pf_portion(pf_empr_in) if pf_split else pf_empr_in,
        annual_rate_percent=float(get_rate("EPF").rate_percent), stop_contribution_date=end),
        base_date=today)
    nps = NPSSpec(current_value=nps_bal, base_date=today, monthly_contribution=nps_m,
                  annual_return_percent=nps_ret, stop_contribution_date=end)
    apy = None
    if apy_on:
        presc = monthly_contribution(apy_age, apy_slab)
        apy = APYSpec(account=APYAccount(
            pension_slab=apy_slab, entry_age=apy_age, current_corpus=apy_bal,
            contributions=[APYContribution(today, presc)], statement_from=today),
            base_date=today, assumed_return_percent=float(get_rate("APY").rate_percent))
    res = build_portfolio([end], ppf_spec=ppf, pf_spec=pf, nps_spec=nps, apy_spec=apy)
    return res.rows[-1].total


# --------------------------------------------------------------- Results ----
if st.button("Analyse", type="primary"):
    base = final_total(0.0)
    need = required_monthly(final_total, target, 12500.0 - ppf_cont if vehicle == "PPF" else 500_000.0)
    m1, m2, m3 = st.columns(3)
    m1.metric(f"Projected by {int(retire_year)} (current plan)", f"Rs {base:,.0f}")
    m2.metric("Target", f"Rs {target:,.0f}")
    if need is None:
        m3.metric("Extra monthly needed", "Not reachable")
        st.warning(f"Even the maximum extra saving in {vehicle} does not reach the target. "
                   "Lower the target, move the retirement year out, or switch vehicle.")
    else:
        m3.metric("Extra monthly needed", f"Rs {need:,.0f}")
        total_month = ppf_cont + pf_emp + nps_cont + need
        st.success(f"Keep your current contributions and add Rs {need:,.0f}/month to {vehicle}. "
                   f"Your own monthly savings would be about Rs {total_month:,.0f} "
                   "(PPF + EPF employee share + NPS + extra; excludes employer share and APY).")
    st.caption("Projection only — assumes the rates above stay constant; NPS return is market-linked.")
