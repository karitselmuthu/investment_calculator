import streamlit as st
import pandas as pd
from datetime import date

from pf_engine.models import PFAccount, employer_pf_portion, EPS_MONTHLY_CAP
from pf_engine.parser import parse_pf_statement, PFParseError
from pf_engine.calculator import project_pf
from common.rates import get_rate, VERIFIED_ON

st.set_page_config(page_title="PF (EPF) Calculator", page_icon="\U0001F3E6", layout="centered")
st.title("Provident Fund (EPF) Calculator")
st.caption(
    "Projects your EPF corpus from your current passbook balance and monthly "
    "employee + employer contributions. Only financial figures are used — no "
    "UAN, name, employer or bank details."
)

epf_rate = get_rate("EPF")
st.info(
    f"**EPFO interest rate: {epf_rate.rate_percent}%** ({epf_rate.period}) — "
    f"source: [{epf_rate.source_name}]({epf_rate.source_url}), "
    f"verified {VERIFIED_ON.strftime('%d-%b-%Y')}. "
    f"{epf_rate.note}"
)

st.header("1. Your current EPF account")

# Optional: prefill the fields below from an EPF passbook PDF.
d_balance, d_employee, d_employer = 800000.0, 6000.0, 6000.0
uploaded_is_pf_only = False
pf_source = st.radio("How do you want to provide your details?",
                     ["Enter manually", "Upload EPF passbook PDF"], horizontal=True)
if pf_source == "Upload EPF passbook PDF":
    up = st.file_uploader("EPF member passbook PDF", type=["pdf"])
    pw = st.text_input("PDF password (leave blank if not protected)", type="password")
    if up is not None:
        try:
            parsed = parse_pf_statement(up.read(), pw or None)
            if parsed["current_balance"] is not None:
                d_balance = parsed["current_balance"]
            if parsed["latest_monthly_employee"] is not None:
                d_employee = parsed["latest_monthly_employee"]
            if parsed["latest_monthly_employer_to_pf"] is not None:
                d_employer = parsed["latest_monthly_employer_to_pf"]
                uploaded_is_pf_only = True  # passbook ER column is already PF-only
            bits = []
            if parsed["contributions"]:
                bits.append(f"{len(parsed['contributions'])} contribution rows")
            if parsed["current_balance"] is not None:
                bits.append(f"closing PF balance Rs {parsed['current_balance']:,.2f}")
            st.success("Parsed: " + "; ".join(bits) + ". Confirm the values below.")
            if parsed["contributions"]:
                with st.expander("Show parsed contributions"):
                    df = pd.DataFrame(
                        [(c.wage_month, c.employee, c.employer, c.pension)
                         for c in parsed["contributions"]],
                        columns=["Wage month", "Employee (Rs)", "Employer→PF (Rs)", "Pension/EPS (Rs)"],
                    )
                    st.dataframe(df, hide_index=True, use_container_width=True)
        except PFParseError as e:
            st.error(str(e))
            st.info("EPF passbook layouts vary — please enter your details manually below.")

col1, col2 = st.columns(2)
with col1:
    current_balance = st.number_input("Current EPF balance (Rs)", min_value=0.0,
                                      value=float(d_balance), step=10000.0,
                                      help="Total EPF corpus from your passbook / UAN portal.")
    monthly_employee = st.number_input("Your monthly contribution (Rs)", min_value=0.0,
                                       value=float(d_employee), step=500.0)
with col2:
    monthly_employer_input = st.number_input("Employer monthly contribution (Rs)",
                                             min_value=0.0, value=float(d_employer), step=500.0)
    as_of = st.date_input("Balance as-of date", value=date(2026, 3, 31))

split_eps = st.checkbox(
    "The employer amount above is the full 12% — auto-split the 8.33% EPS (pension) portion out",
    value=False,
    help=f"EPS diversion is capped at Rs {EPS_MONTHLY_CAP:,}/month. Leave unchecked if you already "
         "entered only the part that lands in EPF.",
)
if uploaded_is_pf_only and not split_eps:
    st.caption("Your passbook's employer column is already the PF-only share (the EPS/pension "
               "portion is separate), so leave the split box above unchecked.")
monthly_employer_to_pf = (
    employer_pf_portion(monthly_employer_input) if split_eps else monthly_employer_input
)
if split_eps:
    st.caption(f"Employer share entering EPF after EPS split: **Rs {monthly_employer_to_pf:,.0f}/month** "
               f"(Rs {monthly_employer_input - monthly_employer_to_pf:,.0f} goes to the pension scheme).")

st.header("2. Assumptions")
col1, col2, col3 = st.columns(3)
with col1:
    rate = st.number_input("Annual interest rate (%)", min_value=0.0,
                           value=float(epf_rate.rate_percent), step=0.05,
                           help="Defaults to the EPFO-declared rate above.")
with col2:
    step_up = st.number_input("Annual contribution step-up (%)", min_value=0.0,
                              value=5.0, step=1.0, help="Expected yearly salary/contribution growth.")
with col3:
    retire_year = st.number_input("Contribute until year-end", min_value=2026,
                                  max_value=2060, value=2045,
                                  help="Usually the year you turn 58 (EPF retirement age).")

projection_end = st.date_input("Project value as of", value=date(2050, 3, 31))

if st.button("Project EPF corpus", type="primary"):
    account = PFAccount(
        current_balance=current_balance,
        monthly_employee=monthly_employee,
        monthly_employer_to_pf=monthly_employer_to_pf,
        annual_rate_percent=rate,
        annual_step_up_percent=step_up,
        stop_contribution_date=date(int(retire_year), 3, 31),
    )
    result = project_pf(account, base_date=as_of, projection_end_date=projection_end)

    st.header("3. Result")
    st.metric("Projected EPF corpus", f"Rs {result.value:,.0f}", help=f"as of {projection_end}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Your contributions", f"Rs {result.employee_contributed:,.0f}")
    c2.metric("Employer contributions", f"Rs {result.employer_contributed:,.0f}")
    c3.metric("Interest earned", f"Rs {result.interest_earned:,.0f}")
    st.caption(
        "EPF interest is computed on the monthly running balance and credited at each "
        "financial-year close. The 8.33% employer share diverted to the pension scheme "
        "(EPS) is excluded from this corpus."
    )
