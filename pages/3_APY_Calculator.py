import streamlit as st
import pandas as pd
from datetime import date

from apy_engine.parser import parse_apy_statement, APYParseError
from apy_engine.models import (
    APYAccount, APYContribution, PENSION_SLABS, INDICATIVE_CORPUS, monthly_contribution,
)
from apy_engine.calculator import project_apy
from common.rates import get_rate, VERIFIED_ON

st.set_page_config(page_title="APY Calculator", page_icon="\U0001F6E1", layout="centered")
st.title("Atal Pension Yojana (APY) Calculator")
st.caption(
    "APY is a PRAN-based, PFRDA-guaranteed pension scheme. This tool reads only "
    "contribution rows and the reported value from your statement — PRAN, name, "
    "address, bank and nominee details are never extracted or stored."
)

st.header("1. Your APY account")
source = st.radio("How do you want to provide your details?",
                  ["Enter manually", "Upload PDF statement"])

parsed = None
contributions: list[APYContribution] = []
statement_from = statement_to = None
current_corpus = 0.0
detected_slab = None

if source == "Upload PDF statement":
    uploaded = st.file_uploader("APY statement PDF", type=["pdf"])
    password = st.text_input("PDF password (leave blank if not protected)", type="password")
    if uploaded is not None:
        try:
            parsed = parse_apy_statement(uploaded.read(), password or None)
            contributions = parsed["contributions"]
            statement_from = parsed["statement_from"]
            statement_to = parsed["statement_to"]
            detected_slab = parsed["pension_slab"]
            if parsed["reported_current_value"] is not None:
                current_corpus = parsed["reported_current_value"]
            msg = []
            if contributions:
                msg.append(f"{len(contributions)} contribution rows "
                           f"({contributions[0].date} to {contributions[-1].date})")
            if parsed["reported_current_value"] is not None:
                msg.append(f"reported value Rs {parsed['reported_current_value']:,.2f}")
            st.success("Parsed: " + "; ".join(msg) + ".")
            if contributions:
                with st.expander("Show parsed contributions"):
                    df = pd.DataFrame([(c.date, c.amount) for c in contributions],
                                      columns=["Date", "Amount"])
                    st.dataframe(df, hide_index=True, use_container_width=True)
        except APYParseError as e:
            st.error(str(e))
            st.info("APY statement layouts vary a lot — please use manual entry below.")

st.subheader("Confirm the scheme parameters")
st.caption("These aren't always in the statement, so please confirm them.")
col1, col2 = st.columns(2)
with col1:
    pension_slab = st.selectbox(
        "Guaranteed monthly pension (from age 60)", PENSION_SLABS,
        index=PENSION_SLABS.index(detected_slab) if detected_slab in PENSION_SLABS else 4,
        format_func=lambda p: f"Rs {p:,}/month",
    )
    entry_age = st.number_input("Age when you joined APY", min_value=18, max_value=40, value=30)
with col2:
    default_first = contributions[0].date if contributions else (statement_from or date(2021, 4, 1))
    first_contribution_date = st.date_input("Date you joined APY (first contribution)",
                                             value=default_first)
    current_corpus = st.number_input("Current accumulated corpus (Rs)",
                                      min_value=0.0, value=float(current_corpus), step=1000.0,
                                      help="From your statement, if known. Leave 0 if unknown.")

prescribed = monthly_contribution(entry_age, pension_slab)
st.info(
    f"Prescribed contribution for entry age {entry_age} and Rs {pension_slab:,} pension: "
    f"**Rs {prescribed}/month**. Guaranteed corpus at age 60: "
    f"**Rs {INDICATIVE_CORPUS[pension_slab]:,}** (plus the Rs {pension_slab:,}/month lifelong pension)."
)

account = APYAccount(
    pension_slab=pension_slab,
    entry_age=entry_age,
    contributions=contributions or [APYContribution(first_contribution_date, prescribed)],
    current_corpus=current_corpus,
    statement_from=statement_from or first_contribution_date,
    statement_to=statement_to,
)
maturity = account.maturity_date()

st.header("2. Projection")
col1, col2 = st.columns(2)
with col1:
    _apy_rate = get_rate("APY")
    assumed_rate = st.number_input("Assumed annual return (%)", min_value=0.0,
                                   value=float(_apy_rate.rate_percent), step=0.5,
                                   help=f"{_apy_rate.note} Source: {_apy_rate.source_name} "
                                        f"(verified {VERIFIED_ON.strftime('%d-%b-%Y')}).")
with col2:
    if maturity:
        st.metric("Age-60 (maturity) date", maturity.strftime("%d-%b-%Y"))

default_end = maturity or date(2050, 3, 31)
projection_end = st.date_input("Project value as of", value=default_end)
base_date = statement_to or date.today()

if st.button("Project APY corpus", type="primary"):
    result = project_apy(account, projection_end, base_date=base_date,
                         assumed_return_percent=assumed_rate)
    st.header("3. Result")
    c1, c2, c3 = st.columns(3)
    c1.metric("Projected corpus", f"Rs {result.value:,.0f}",
              help=f"as of {projection_end}")
    c2.metric("Guaranteed corpus at 60", f"Rs {result.guaranteed_corpus_at_60:,}")
    c3.metric("Monthly pension from 60", f"Rs {pension_slab:,}")
    st.caption(
        "APY is government-guaranteed: the corpus at 60 is a floor, and the monthly "
        "pension is fixed regardless of market returns. Values before 60 are an "
        "indicative accumulation at the assumed rate."
    )
