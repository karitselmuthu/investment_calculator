import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date

from ppf_engine.parser import parse_statement, StatementParseError
from ppf_engine.models import Transaction, ppf_maturity_date, fy_start_year
from ppf_engine.calculator import project, ANNUAL_DEPOSIT_CAP
from common.rates import get_rate, VERIFIED_ON
from common import llm

st.set_page_config(page_title="PPF Calculator", page_icon="\U0001F4B0", layout="centered")
st.title("PPF Maturity Calculator")
st.caption(
    "Reads only transaction rows (date / type / amount) from your statement. "
    "Name, address and account number are never extracted or stored."
)

_ppf_rate = get_rate("PPF")
st.info(
    f"**Current government PPF rate: {_ppf_rate.rate_percent}%** ({_ppf_rate.period}) — "
    f"source: [{_ppf_rate.source_name}]({_ppf_rate.source_url}), "
    f"verified {VERIFIED_ON.strftime('%d-%b-%Y')}. {_ppf_rate.note}"
)

st.header("1. Historical data")
source = st.radio("How do you want to provide your history?", ["Upload PDF statement", "Enter manually"])

historical_transactions: list[Transaction] = []
account_open_date = None
last_hist_date = None

if source == "Upload PDF statement":
    uploaded = st.file_uploader("PPF statement PDF", type=["pdf"])
    password = st.text_input("PDF password (leave blank if not protected)", type="password")
    if uploaded is not None:
        try:
            result = parse_statement(uploaded.read(), password or None)
            historical_transactions = result["transactions"]
            last_hist_date = historical_transactions[-1].date
            account_open_date = historical_transactions[0].date
            st.success(
                f"Parsed {len(historical_transactions)} transactions "
                f"({historical_transactions[0].date} to {last_hist_date})."
            )
            if result["reported_current_value"] is not None:
                st.write(f"Statement-reported current value: Rs {result['reported_current_value']:,.2f}")
            with st.expander("Show parsed transactions"):
                df = pd.DataFrame(
                    [(t.date, t.kind, t.amount) for t in historical_transactions],
                    columns=["Date", "Type", "Amount"],
                )
                st.dataframe(df, hide_index=True, use_container_width=True)
            account_open_date = st.date_input("Account opening date (override if needed)", value=account_open_date)
        except StatementParseError as e:
            st.error(str(e))
else:
    col1, col2 = st.columns(2)
    with col1:
        account_open_date = st.date_input("Account opening date", value=date(2023, 1, 1))
    with col2:
        as_of_date = st.date_input("Balance as-of date", value=date.today())
    current_balance = st.number_input("Current balance (Rs)", min_value=0.0, value=100000.0, step=1000.0)
    if current_balance > 0:
        historical_transactions = [Transaction(as_of_date, "deposit", current_balance)]
        last_hist_date = as_of_date
        st.caption(
            "Manual mode treats the balance above as a single lump sum on the as-of date. "
            "Interest for the financial year already in progress may be slightly under-estimated "
            "since month-by-month deposit history isn't available. Upload a PDF for full accuracy."
        )

if account_open_date and historical_transactions:
    maturity = ppf_maturity_date(account_open_date)

    st.header("2. Assumptions for the future")
    col1, col2 = st.columns(2)
    with col1:
        future_monthly_deposit = st.number_input(
            "Assumed future monthly deposit (Rs)", min_value=0.0, value=5000.0, step=500.0
        )
        future_rate = st.number_input(
            "Assumed future annual interest rate (%)", min_value=0.0,
            value=float(_ppf_rate.rate_percent), step=0.1,
            help="Defaults to the current government PPF rate shown above.",
        )
    with col2:
        future_deposit_day = st.number_input(
            "Day of month for future deposits", min_value=1, max_value=28, value=1
        )
        st.metric("15-year maturity date", maturity.strftime("%d-%b-%Y"))

    st.subheader("Yearly step-up (optional)")
    step_up_type = st.radio(
        "Increase the monthly deposit every future financial year?",
        ["none", "flat", "percent"],
        index=2,
        format_func=lambda x: {
            "none": "No — keep it flat",
            "flat": "Yes — by a fixed Rs amount each year",
            "percent": "Yes — by a percentage each year",
        }[x],
        horizontal=True,
    )
    step_up_value = 0.0
    if step_up_type == "flat":
        step_up_value = st.number_input("Increase per year (Rs)", min_value=0.0, value=500.0, step=100.0)
    elif step_up_type == "percent":
        step_up_value = st.number_input("Increase per year (%)", min_value=0.0, value=10.0, step=1.0)

    st.subheader("Extension beyond maturity")
    extension_mode = st.radio(
        "If projecting past the maturity date, how should the account continue?",
        ["none", "contribute", "no_contribute"],
        format_func=lambda x: {
            "none": "Don't extend — stop at maturity",
            "contribute": "Extend with further contributions (5-yr block)",
            "no_contribute": "Extend without further contributions (5-yr block)",
        }[x],
    )

    default_end = maturity if extension_mode == "none" else date(maturity.year + 5, 3, 31)
    projection_end_date = st.date_input("Project final value as of", value=default_end, min_value=last_hist_date)

    add_checkpoint = st.checkbox("Also show the value at an interim checkpoint date", value=True)
    checkpoint_date = None
    if add_checkpoint:
        checkpoint_date = st.date_input(
            "Checkpoint date", value=date(2029, 7, 1), min_value=last_hist_date, max_value=projection_end_date
        )

    if st.button("Calculate", type="primary"):
        st.session_state.ppf_calculated = True

    # Render results from a session flag rather than the button's transient
    # press, so clicking the "Explain" button below (which reruns the script)
    # doesn't make the results disappear. Recomputing on each rerun is cheap
    # and uses the current widget values.
    if st.session_state.get("ppf_calculated"):
        result = project(
            account_open_date=account_open_date,
            historical_transactions=historical_transactions,
            projection_end_date=projection_end_date,
            future_monthly_deposit=future_monthly_deposit,
            future_annual_rate_percent=future_rate,
            future_deposit_day=int(future_deposit_day),
            extension_mode=extension_mode,
            step_up_type=step_up_type,
            step_up_value=step_up_value,
        )

        st.header("3. Result")
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Projected value", f"Rs {result.final_balance:,.0f}", help=f"as of {projection_end_date}")
        with col2:
            if checkpoint_date:
                checkpoint_result = project(
                    account_open_date=account_open_date,
                    historical_transactions=historical_transactions,
                    projection_end_date=checkpoint_date,
                    future_monthly_deposit=future_monthly_deposit,
                    future_annual_rate_percent=future_rate,
                    future_deposit_day=int(future_deposit_day),
                    extension_mode=extension_mode,
                    step_up_type=step_up_type,
                    step_up_value=step_up_value,
                )
                st.metric(
                    f"Value at checkpoint ({checkpoint_date.strftime('%d-%b-%Y')})",
                    f"Rs {checkpoint_result.final_balance:,.0f}",
                )

        years_df = pd.DataFrame(
            [
                {
                    "FY": y.fy_label,
                    "Deposits (Rs)": round(y.deposits),
                    "Interest (Rs)": y.interest,
                    "Closing balance (Rs)": round(y.closing_balance),
                    "Over Rs 1.5L cap?": "⚠️ Yes" if y.excess_deposit_flag else "",
                }
                for y in result.years
            ]
        )
        st.dataframe(years_df, hide_index=True, use_container_width=True)

        if any(y.excess_deposit_flag for y in result.years):
            st.warning(
                f"Some years exceed the statutory deposit cap of Rs {ANNUAL_DEPOSIT_CAP:,}/FY. "
                "Amounts above the cap earn no interest and aren't eligible for tax deduction."
            )

        fig = go.Figure()
        dates_ = [t.date for t in result.ledger]
        running = []
        bal = 0.0
        for t in result.ledger:
            bal += t.amount if t.kind != "withdrawal" else -t.amount
            running.append(bal)
        fig.add_trace(go.Scatter(x=dates_, y=running, mode="lines", name="Balance"))
        fig.update_layout(title="Balance over time", xaxis_title="Date", yaxis_title="Rs", height=400)
        st.plotly_chart(fig, use_container_width=True)

        # --- Optional AI explanation (local, via Ollama) ------------------
        st.subheader("Plain-language explanation")
        st.caption(
            "Generates a local, plain-language summary of the figures above "
            "using Ollama. Needs a local Ollama server running (`ollama serve`); "
            "the calculator works fully without it."
        )
        if st.button("\U0001F9E0 Explain this projection"):
            with st.spinner("Generating explanation locally…"):
                try:
                    explanation = llm.explain_ppf(
                        result,
                        _ppf_rate,
                        {
                            "future_monthly_deposit": round(future_monthly_deposit),
                            "step_up_type": step_up_type,
                            "step_up_value": step_up_value,
                        },
                    )
                    st.markdown(explanation)
                except RuntimeError as e:
                    st.error(str(e))
else:
    st.info("Provide historical data above to continue.")
