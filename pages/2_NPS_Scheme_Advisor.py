import streamlit as st
import pandas as pd
from datetime import date

from nps_engine.parser import parse_nps_statement, NPSParseError
from nps_engine.market_data import fetch_all_retail_tier1_returns, SOURCE_NOTE
from nps_engine.advisor import compare
from nps_engine.rules import RULES_VERIFIED_ON
from nps_engine.models import Holding, NPSStatement
from nps_engine.pfm_registry import PFM_KEYWORDS

PFM_NAMES = sorted(set(PFM_KEYWORDS.values()))
SCHEME_LABELS = {"E": "Equity (E)", "C": "Corporate bonds (C)",
                 "G": "Govt securities (G)", "A": "Alternative (A)"}

st.set_page_config(page_title="NPS Scheme Advisor", page_icon="\U0001F4C8", layout="centered")
st.title("NPS Tier I Scheme Advisor")
st.caption(
    "Reads only scheme/financial data (PFM, scheme allocation, NAV, units, XIRR) — from your "
    "uploaded statement or your manual entry. PRAN, name, address, phone, email, nominees and "
    "employer details are never extracted or stored."
)


def _upload_entry() -> NPSStatement | None:
    uploaded = st.file_uploader("NPS Tier I transaction statement (Protean/NSDL CRA PDF)", type=["pdf"])
    password = st.text_input("PDF password (leave blank if not protected)", type="password")
    if uploaded is None:
        return None
    try:
        stmt = parse_nps_statement(uploaded.read(), password or None)
    except NPSParseError as e:
        st.error(str(e))
        return None
    st.success(f"Parsed. Current PFM: {stmt.current_pfms[0]}")
    st.write(f"**Scheme choice:** {stmt.scheme_choice_label} "
             f"({'Auto Choice' if stmt.is_auto_choice else 'Active Choice'})")
    holdings_df = pd.DataFrame(
        [(h.scheme, h.pfm, f"{h.percentage:.2f}%", h.units, h.nav, h.value) for h in stmt.holdings],
        columns=["Scheme", "PFM", "Allocation", "Units", "NAV", "Value (Rs)"],
    )
    st.dataframe(holdings_df, hide_index=True, use_container_width=True)
    col1, col2, col3 = st.columns(3)
    col1.metric("Total value", f"Rs {stmt.total_value:,.0f}")
    col2.metric("Total contribution", f"Rs {stmt.total_contribution:,.0f}")
    if stmt.xirr_percent is not None:
        col3.metric("XIRR", f"{stmt.xirr_percent:.2f}%")
    return stmt


def _manual_entry() -> NPSStatement | None:
    st.write(
        "Enter your current NPS Tier I details — find them on your CRA statement or the "
        "NPS app under **Scheme Preference / Holding**. The comparison only needs your PFM "
        "and your allocation across the four asset classes."
    )
    pfm = st.selectbox("Current Pension Fund Manager (PFM)", PFM_NAMES, key="m_pfm")
    choice = st.radio("Scheme choice", ["Active Choice", "Auto Choice"],
                      horizontal=True, key="m_choice")

    st.write("**Allocation** across the four asset classes — must total 100%:")
    c1, c2, c3, c4 = st.columns(4)
    alloc = {
        "E": c1.number_input(SCHEME_LABELS["E"] + " %", 0.0, 100.0, 50.0, step=5.0, key="m_e"),
        "C": c2.number_input(SCHEME_LABELS["C"] + " %", 0.0, 100.0, 30.0, step=5.0, key="m_c"),
        "G": c3.number_input(SCHEME_LABELS["G"] + " %", 0.0, 100.0, 20.0, step=5.0, key="m_g"),
        "A": c4.number_input(SCHEME_LABELS["A"] + " %", 0.0, 100.0, 0.0, step=5.0, key="m_a"),
    }
    total_alloc = sum(alloc.values())

    c1, c2 = st.columns(2)
    total_value = c1.number_input("Total current value (Rs, optional)", min_value=0.0,
                                  value=0.0, step=10000.0, key="m_value",
                                  help="Only used for on-screen display, not for the comparison.")
    xirr_in = c2.number_input("Your XIRR % (optional, 0 = unknown)", min_value=0.0,
                              value=0.0, step=0.5, key="m_xirr")

    if abs(total_alloc - 100.0) > 0.01:
        st.warning(f"Allocation currently totals {total_alloc:.0f}% — adjust the four "
                   "values so they add up to 100%.")
        return None

    holdings = [
        Holding(pfm=pfm, scheme=letter, percentage=pct,
                value=total_value * pct / 100.0, units=0.0, nav=0.0)
        for letter, pct in alloc.items() if pct > 0
    ]
    if not holdings:
        st.warning("Enter at least one non-zero allocation.")
        return None

    st.success(f"Using {choice} with {pfm}: "
               + ", ".join(f"{letter} {pct:.0f}%" for letter, pct in alloc.items() if pct > 0))
    st.caption(
        "Manual entry assumes you haven't used any PFM or scheme-preference change this "
        "financial year — so the eligibility counts below start from zero. Adjust for any "
        "changes you've already made."
    )
    return NPSStatement(
        scheme_choice_label=choice,
        holdings=holdings,
        total_value=total_value,
        total_contribution=0.0,
        total_withdrawal=0.0,
        notional_gain_loss=0.0,
        xirr_percent=xirr_in if xirr_in > 0 else None,
        change_events=[],
    )


st.header("1. Your current scheme")
mode = st.radio("How do you want to provide your current scheme?",
                ["Upload PDF statement", "Enter manually"], horizontal=True, key="nps_input_mode")
statement = _upload_entry() if mode == "Upload PDF statement" else _manual_entry()

if statement is not None:
    st.header("2. Compare against other Pension Fund Managers")
    st.caption(SOURCE_NOTE)

    if st.button("Fetch live scheme performance & compare", type="primary"):
        with st.spinner("Fetching current NAV/returns for all PFMs..."):
            market = fetch_all_retail_tier1_returns()
            result = compare(statement, market, as_of=date.today())

        st.subheader("Your blended return vs. alternatives")
        rows = [{
            "PFM": result.current_pfm + " (current)",
            "1Y": result.current_blended["1Y"],
            "3Y": result.current_blended["3Y"],
            "5Y": result.current_blended["5Y"],
        }]
        for a in result.alternatives:
            rows.append({
                "PFM": a.pfm,
                "1Y": a.blended_returns["1Y"],
                "3Y": a.blended_returns["3Y"],
                "5Y": a.blended_returns["5Y"],
            })
        cmp_df = pd.DataFrame(rows)
        st.dataframe(
            cmp_df.style.format({"1Y": "{:.2f}%", "3Y": "{:.2f}%", "5Y": "{:.2f}%"}, na_rep="insufficient data"),
            hide_index=True, use_container_width=True,
        )
        st.caption(
            "Blended return = your current allocation percentages applied to each PFM's actual scheme "
            "returns. PFMs without a full 1-year track record are excluded from the ranking/recommendation."
        )

        st.subheader("3. Can you actually switch?")
        e = result.eligibility
        c1, c2, c3 = st.columns(3)
        c1.metric("PFM changes used this FY", f"{e.pfm_changes_used}/1", help=e.fy_label)
        c2.metric("Scheme pref. changes used this FY", f"{e.scheme_pref_changes_used}/4", help=e.fy_label)
        c3.metric("Multiple Scheme Framework", "Available" if e.msf_available else "Not yet")
        with st.expander("Rule citations (verified " + RULES_VERIFIED_ON.strftime("%d-%b-%Y") + " — re-check periodically)"):
            for note in e.notes:
                st.write("- " + note)

        st.subheader("4. Recommendation")
        st.info(result.recommendation)
        for r in result.reasoning:
            st.write("- " + r)
else:
    st.info("Upload your NPS Tier I statement, or switch to **Enter manually**, to continue.")
