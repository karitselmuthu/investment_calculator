import streamlit as st
import pandas as pd
from datetime import date

from lic_engine.holdings import policy_from_row, PORTFOLIO_COLUMNS, FREQUENCIES
from lic_engine.store import load_policies, save_policies
from lic_engine.advisor import lookup_policy
from lic_engine.privacy import PolicyNumberError

from ppf_engine.models import Transaction
from pf_engine.models import PFAccount, employer_pf_portion
from apy_engine.models import APYAccount, APYContribution, PENSION_SLABS, monthly_contribution
from portfolio_engine.aggregator import (
    PPFSpec, PFSpec, NPSSpec, APYSpec, LICSpec, build_portfolio, RETIREMENT_YEAR,
)
from wealth_engine.planner import required_monthly
from wealth_engine.assets import fd_value, sgb_value, nps_pension
from wealth_engine.nav import ACCOUNTS, fetch_scheme_list, fetch_quote, holdings_values, blended_return
from nps_engine.projection import project_nps_value
from common.rates import get_rate, VERIFIED_ON

st.set_page_config(page_title="Wealth Analyser", page_icon="\U0001F4B0", layout="wide")
st.title("Wealth Analyser")
st.write("Enter **today's balances** — no statements needed. Set a target corpus and "
         "the app tells you the extra monthly saving required to reach it.")
st.caption(f"Default rates are government figures verified on {VERIFIED_ON:%d-%b-%Y}.")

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

st.subheader("2. LIC policies")
st.caption("Each policy can have a different premium frequency and a different outcome "
           "(maturity lump sum or yearly income). Saved locally in `user_data/` (git-ignored), "
           "shared with the Portfolio page. The *Policy no.* is a label only — never sent anywhere.")
if "w_lic_rows" not in st.session_state:
    st.session_state["w_lic_rows"] = load_policies()
seed = pd.DataFrame(st.session_state["w_lic_rows"] or [{}], columns=PORTFOLIO_COLUMNS)
# An empty/partial table comes out all-float; give each column the dtype its editor type needs.
_TEXT_COLS = ["Policy no. (label only)", "Plan", "Premium frequency"]
for _c in PORTFOLIO_COLUMNS:
    if _c in _TEXT_COLS:
        seed[_c] = seed[_c].fillna("Annual" if _c == "Premium frequency" else "").astype(str)
    else:
        seed[_c] = pd.to_numeric(seed[_c], errors="coerce").astype(float)
edited = st.data_editor(
    seed, num_rows="dynamic", hide_index=True, use_container_width=True, key="w_lic_editor",
    column_config={
        "Policy no. (label only)": st.column_config.TextColumn(help="Local label; never networked."),
        "Plan": st.column_config.TextColumn(help="Plan name, e.g. Jeevan Labh — used for the web lookup."),
        "Sum assured (Rs)": st.column_config.NumberColumn(min_value=0.0, format="%.0f"),
        "Maturity year": st.column_config.NumberColumn(min_value=2026, max_value=2075, step=1, format="%d"),
        "Expected maturity value (Rs, optional)": st.column_config.NumberColumn(
            min_value=0.0, format="%.0f", help="From your LIC illustration (SA + bonuses). Blank = Sum Assured only."),
        "Annual income (Rs, optional)": st.column_config.NumberColumn(min_value=0.0, format="%.0f"),
        "Income start year": st.column_config.NumberColumn(min_value=2026, max_value=2075, step=1, format="%d"),
        "Premium (Rs, optional)": st.column_config.NumberColumn(
            min_value=0.0, format="%.0f", help="Amount per instalment."),
        "Premium frequency": st.column_config.SelectboxColumn(options=list(FREQUENCIES)),
        "Premium paid until (year)": st.column_config.NumberColumn(
            min_value=2026, max_value=2075, step=1, format="%d", help="Last year a premium is paid."),
    },
)
lic_rows = edited.to_dict("records")
lic_policies = [p for p in (policy_from_row(r) for r in lic_rows) if p]
st.session_state["w_lic_rows"] = lic_rows
if lic_policies:
    save_policies(lic_rows)  # only when real policies exist, so a blank row never wipes the file
lic_spec = LICSpec(policies=lic_policies) if lic_policies else None

with st.expander("Look up a plan's benefits on the web (by plan name only)"):
    names = sorted({str(r.get("Plan")).strip() for r in lic_rows if str(r.get("Plan") or "").strip()})
    plan = st.selectbox("Plan", names) if names else None
    if not names:
        st.info("Add a plan name in the table above first.")
    elif st.button("Look up"):
        try:
            with st.spinner("Searching…"):
                res = lookup_policy(plan)
        except PolicyNumberError as e:
            st.error(str(e))
        else:
            if res.matched:
                st.markdown(f"**{res.matched.name}** — {res.matched.category}")
                st.write("**Maturity benefit:** " + res.matched.maturity_benefit)
            for s in res.sources[:4]:
                st.markdown(f"- [{s.title}]({s.url})")
            st.caption(res.web_note + " The web gives plan *terms*, not your personal bonus-inclusive "
                       "maturity amount — copy that from your LIC illustration into the table.")

st.subheader("3. Other investments")
st.caption("Fixed deposits, Sovereign Gold Bonds (SGB) and an NPS Tier I (MSF) account. "
           "Entered each session — not saved to disk.")
st.markdown("**Fixed deposits** — assumed rolled over at the same rate, compounded quarterly.")
fd_df = st.data_editor(
    pd.DataFrame({"FD name": pd.Series(dtype="str"), "Amount today (Rs)": pd.Series(dtype="float"),
                  "Rate (%)": pd.Series(dtype="float")}),
    num_rows="dynamic", hide_index=True, use_container_width=True, key="w_fd",
    column_config={"Amount today (Rs)": st.column_config.NumberColumn(min_value=0.0, format="%.0f"),
                   "Rate (%)": st.column_config.NumberColumn(min_value=0.0, max_value=20.0, format="%.2f")})
st.markdown("**Sovereign Gold Bonds** — 2.5% p.a. coupon on issue price + gold price growth; redeemed at maturity.")
g1, g2 = st.columns(2)
gold_today = g1.number_input("Gold price today (Rs/gram) — enter the current rate", 0.0, value=10000.0,
                             step=100.0, key="w_gold")
gold_growth = g2.number_input("Assumed gold price growth (% p.a.)", 0.0, value=6.0, step=0.5, key="w_gold_g")
sgb_df = st.data_editor(
    pd.DataFrame({"Grams": pd.Series(dtype="float"), "Issue price (Rs/gram)": pd.Series(dtype="float"),
                  "Maturity year": pd.Series(dtype="float")}),
    num_rows="dynamic", hide_index=True, use_container_width=True, key="w_sgb",
    column_config={"Grams": st.column_config.NumberColumn(min_value=0.0, format="%.1f"),
                   "Issue price (Rs/gram)": st.column_config.NumberColumn(min_value=0.0, format="%.0f"),
                   "Maturity year": st.column_config.NumberColumn(min_value=2026, max_value=2060, step=1, format="%d")})
st.markdown("**NPS Tier I Pension Scheme (MSF)** — your newer account, separate from the Tier I above. "
            "MSF allows up to 100% equity and a 15-year minimum horizon, so set the expected return "
            "for the equity mix you chose.")
n1, n2, n3 = st.columns(3)
np_monthly = n1.number_input("Monthly contribution (Rs)", 0.0, value=0.0, step=500.0, key="w_np_c")
np_months = n2.number_input("Months contributed so far", 0, 600, 1, key="w_np_m",
                            help="Balance is approximated as contribution × months (returns so far ignored).")
np_return = n3.number_input("Expected return (%)", 0.0, value=10.0, step=0.5, key="w_np_r")

st.markdown("**NPS holdings — units × live NAV** (optional). Rows here replace the typed Tier I value "
            "and the MSF contribution × months estimate. Units are on your CRA statement; only the "
            "scheme name is sent to the NAV service.")


@st.cache_data(ttl=3600, show_spinner=False)
def _scheme_map():
    return fetch_scheme_list()


@st.cache_data(ttl=3600, show_spinner=False)
def _nav(code):
    return fetch_quote(code)


try:
    scheme_map = _scheme_map()
except Exception as _e:
    scheme_map = {}
    st.warning(f"NAV service unreachable ({_e}) — using the typed balances instead.")
units_df = st.data_editor(
    pd.DataFrame({"Account": pd.Series(dtype="str"), "Scheme": pd.Series(dtype="str"),
                  "Units": pd.Series(dtype="float")}),
    num_rows="dynamic", hide_index=True, use_container_width=True, key="w_units",
    column_config={"Account": st.column_config.SelectboxColumn(options=list(ACCOUNTS)),
                   "Scheme": st.column_config.SelectboxColumn(options=sorted(scheme_map) or [""]),
                   "Units": st.column_config.NumberColumn(min_value=0.0, format="%.4f")})
nav_totals, nav_details, nav_errors = holdings_values(units_df.to_dict("records"), scheme_map, _nav)
for _msg in nav_errors:
    st.warning(f"NAV lookup failed — {_msg}")
if nav_details:
    st.dataframe(pd.DataFrame(nav_details), hide_index=True, use_container_width=True)
tier1_units_val, msf_units_val = nav_totals["Tier I"], nav_totals["MSF"]
tier1_blended = blended_return(nav_details, "Tier I")  # None -> use the typed Tier I return
if tier1_units_val or msf_units_val:
    st.caption(f"Balances now from units × NAV — Tier I: Rs {tier1_units_val:,.0f}, "
               f"MSF: Rs {msf_units_val:,.0f}. NAVs are cached for an hour.")
if tier1_blended is not None:
    st.info(f"**Tier I expected return: {tier1_blended:.2f}% p.a.** — value-weighted past "
            "5-year (else 3-year) returns of your Tier I schemes. It replaces the typed Tier I "
            "return above. Past returns are not a guarantee.")

with st.expander("Optional: NPS pension assumptions (the defaults are fine if you're unsure)"):
    st.caption("Only used for the 'NPS monthly pension' estimate in the results. "
               "Nothing here needs your data.")
    a1, a2, a3 = st.columns(3)
annuity_pct = a1.number_input("Share of NPS corpus used to buy an annuity (%)", 0.0, 100.0, 20.0, 5.0,
                              key="w_ann_pct", help="Default 20%: reported minimum annuity for "
                              "non-government subscribers since PFRDA's Dec-2025 exit-rule change "
                              "(up to 80% lump sum). Government subscribers: use 40%. Verify against "
                              "PFRDA's regulations before relying on this.")
msf_pct = a2.number_input("Share of the MSF account used for pension (%)", 0.0, 100.0, 100.0, 5.0,
                          key="w_msf_pct", help="You said the MSF account is only for pension, so it "
                          "defaults to 100%. The reported minimum annuity is 20%.")
annuity_rate = a3.number_input("Annuity rate (% p.a.)", 0.0, value=6.0, step=0.25, key="w_ann_rate",
                               help="Assumption; actual annuity rates vary by provider.")

st.subheader("4. Goal")
c1, c2, c3 = st.columns(3)
retire_year = c1.number_input("Retirement year (March year-end)", today.year + 1, 2060,
                              RETIREMENT_YEAR, key="w_ret")
target = c2.number_input("Target corpus (Rs)", 0.0, value=30_000_000.0, step=500_000.0, key="w_target")
vehicle = c3.selectbox("Put the extra saving into", ["NPS", "PPF"], key="w_veh",
                       help="PPF is limited to Rs 12,500/month in total.")


# ---------------------------------------------------------------- Engine ----
def other_assets_value() -> tuple[float, float, float]:
    """(FD, SGB, NPS pension account) values at the retirement year-end."""
    end = date(int(retire_year), 3, 31)
    yrs = (end - today).days / 365.25
    fd = sum(fd_value(float(r["Amount today (Rs)"]), float(r["Rate (%)"]), yrs)
             for _, r in fd_df.iterrows() if pd.notna(r["Amount today (Rs)"]) and pd.notna(r["Rate (%)"]))
    sgb = sum(sgb_value(float(r["Grams"]), float(r["Issue price (Rs/gram)"]), gold_today, gold_growth,
                        float(r["Maturity year"]) - today.year, yrs)
              for _, r in sgb_df.iterrows()
              if pd.notna(r["Grams"]) and pd.notna(r["Issue price (Rs/gram)"]) and pd.notna(r["Maturity year"]))
    nps2 = 0.0
    msf_start = msf_units_val or np_monthly * np_months
    if np_monthly > 0 or msf_start > 0:
        nps2 = project_nps_value(
            current_value=msf_start, base_date=today, projection_end_date=end,
            monthly_contribution=np_monthly, annual_return_percent=np_return,
            stop_contribution_date=end).value
    return fd, sgb, nps2


def projection(extra: float):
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
    nps = NPSSpec(current_value=tier1_units_val or nps_bal, base_date=today, monthly_contribution=nps_m,
                  annual_return_percent=tier1_blended if tier1_blended is not None else nps_ret,
                  stop_contribution_date=end)
    apy = None
    if apy_on:
        presc = monthly_contribution(apy_age, apy_slab)
        apy = APYSpec(account=APYAccount(
            pension_slab=apy_slab, entry_age=apy_age, current_corpus=apy_bal,
            contributions=[APYContribution(today, presc)], statement_from=today),
            base_date=today, assumed_return_percent=float(get_rate("APY").rate_percent))
    res = build_portfolio([end], ppf_spec=ppf, pf_spec=pf, nps_spec=nps, apy_spec=apy,
                          lic_spec=lic_spec)
    return res.rows[-1]


def final_total(extra: float) -> float:
    return projection(extra).total + sum(other_assets_value())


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
        lic_month = sum(p.monthly_premium_in(today.year) for p in lic_policies)
        total_month = ppf_cont + pf_emp + nps_cont + lic_month + need
        st.success(f"Keep your current contributions and add Rs {need:,.0f}/month to {vehicle}. "
                   f"Your own monthly savings would be about Rs {total_month:,.0f} "
                   f"(PPF + EPF employee share + NPS + LIC premiums Rs {lic_month:,.0f} + extra; "
                   "excludes employer share and APY).")
    if lic_policies:
        end = date(int(retire_year), 3, 31)
        st.markdown("**LIC policies**")
        st.dataframe(pd.DataFrame([{
            "Plan": p.plan_name or "(unnamed)",
            "Frequency": p.frequency,
            "Annual premium (Rs)": round(p.annual_premium),
            "Monthly equivalent (Rs)": round(p.monthly_premium_in(today.year)),
            "Premiums still to pay (Rs)": round(p.premiums_remaining(today.year)),
            f"Value by {int(retire_year)} (Rs)": round(p.value_at(end)),
        } for p in lic_policies]), hide_index=True, use_container_width=True)
    fd_v, sgb_v, nps2_v = other_assets_value()
    tier1_v = projection(need or 0.0).nps
    nps_total = tier1_v + nps2_v
    lump1, pen1 = nps_pension(tier1_v, annuity_pct, annuity_rate)
    lump2, pen2 = nps_pension(nps2_v, msf_pct, annuity_rate)
    lump, pension = lump1 + lump2, pen1 + pen2
    st.markdown("**Other investments & NPS pension at retirement**")
    o1, o2, o3, o4 = st.columns(4)
    o1.metric("FDs", f"Rs {fd_v:,.0f}")
    o2.metric("Sovereign Gold Bonds", f"Rs {sgb_v:,.0f}")
    o3.metric("NPS corpus (all accounts)", f"Rs {nps_total:,.0f}",
              help="Includes the extra monthly saving if it goes to NPS.")
    o4.metric("NPS monthly pension", f"Rs {pension:,.0f}",
              help=f"Tier I: Rs {pen1:,.0f}/month ({annuity_pct:.0f}% annuitised). "
                   f"MSF: Rs {pen2:,.0f}/month ({msf_pct:.0f}% annuitised). "
                   f"Annuity rate {annuity_rate}%. Lump sum Rs {lump:,.0f}.")
    st.caption("Projection only — assumes the rates above stay constant; NPS return is market-linked.")
