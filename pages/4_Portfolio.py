import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date

from ppf_engine.parser import parse_statement, StatementParseError
from ppf_engine.models import Transaction
from pf_engine.models import PFAccount, employer_pf_portion, EPS_MONTHLY_CAP
from nps_engine.parser import parse_nps_statement, NPSParseError
from apy_engine.models import APYAccount, APYContribution, PENSION_SLABS, monthly_contribution
from portfolio_engine.aggregator import (
    PPFSpec, PFSpec, NPSSpec, APYSpec, LICSpec, build_portfolio, milestone_dates, MILESTONE_YEARS,
)
from lic_engine.holdings import policy_from_row, PORTFOLIO_COLUMNS
from lic_engine.store import session_rows, save_session
from common.rates import get_rate, VERIFIED_ON

st.set_page_config(page_title="Retirement Portfolio", page_icon="\U0001F4BC", layout="wide")
st.title("Retirement Portfolio Projection")
st.caption(
    "One combined view of your PPF, PF (EPF), NPS, APY and LIC. Enter whichever "
    "schemes you hold and see the projected total value every year up to retirement. "
    "Only financial data is used — no PRAN, UAN, name, address or nominee details."
)

st.markdown(
    f"**Milestone years:** every year from {MILESTONE_YEARS[0]} to "
    f"{MILESTONE_YEARS[-1]} (age 60 / retirement) — taken at each financial-year "
    "end (31 March)."
)

with st.expander("\U0001F3DB  Government interest rates used (web-verified)", expanded=False):
    st.caption(
        f"Rates below were confirmed by web search against each administering body's "
        f"official site on **{VERIFIED_ON.strftime('%d-%b-%Y')}** and are used as the "
        f"defaults for each scheme. Re-check at the source links (PPF quarterly, EPF yearly)."
    )
    for key in ("PPF", "EPF", "NPS", "APY"):
        r = get_rate(key)
        rate_txt = "market-linked" if r.is_market_linked else f"{r.rate_percent}%"
        st.markdown(
            f"- **{r.scheme} — {rate_txt}** ({r.period}) · "
            f"[{r.source_name}]({r.source_url}) · {r.note}"
        )

# ------------------------------------------------------------------ PPF -----
ppf_spec = None
with st.expander("\U0001F4B0  PPF", expanded=True):
    include_ppf = st.checkbox("Include PPF in my portfolio", value=True, key="inc_ppf")
    if include_ppf:
        ppf_mode = st.radio("PPF input", ["Enter manually", "Upload PDF statement"],
                            horizontal=True, key="ppf_mode")
        ppf_txns: list[Transaction] = []
        ppf_open = None
        if ppf_mode == "Upload PDF statement":
            up = st.file_uploader("PPF statement PDF", type=["pdf"], key="ppf_pdf")
            pw = st.text_input("PDF password", type="password", key="ppf_pw")
            if up is not None:
                try:
                    res = parse_statement(up.read(), pw or None)
                    ppf_txns = res["transactions"]
                    ppf_open = ppf_txns[0].date
                    st.success(f"Parsed {len(ppf_txns)} transactions "
                               f"({ppf_txns[0].date} to {ppf_txns[-1].date}).")
                except StatementParseError as e:
                    st.error(str(e))
        else:
            c1, c2, c3 = st.columns(3)
            ppf_open = c1.date_input("Account opening date", value=date(2020, 1, 1), key="ppf_open")
            as_of = c2.date_input("Balance as-of date", value=date(2026, 3, 31), key="ppf_asof")
            bal = c3.number_input("Current balance (Rs)", min_value=0.0, value=500000.0,
                                  step=10000.0, key="ppf_bal")
            if bal > 0:
                ppf_txns = [Transaction(as_of, "deposit", bal)]

        c1, c2, c3, c4 = st.columns(4)
        ppf_monthly = c1.number_input("Future monthly deposit (Rs)", min_value=0.0,
                                      value=5000.0, step=500.0, key="ppf_monthly")
        ppf_rate = c2.number_input("Assumed rate (%)", min_value=0.0,
                                   value=float(get_rate("PPF").rate_percent),
                                   step=0.1, key="ppf_rate",
                                   help="Defaults to the current government PPF rate.")
        ppf_stepup = c3.number_input("Annual step-up (%)", min_value=0.0, value=0.0,
                                     step=1.0, key="ppf_stepup")
        ppf_ext = c4.selectbox("Past 15-yr maturity", ["contribute", "no_contribute", "none"],
                               format_func={"contribute": "Extend + contribute",
                                            "no_contribute": "Extend, no deposits",
                                            "none": "Stop at maturity"}.get, key="ppf_ext")
        if ppf_open and ppf_txns:
            ppf_spec = PPFSpec(
                account_open_date=ppf_open,
                historical_transactions=ppf_txns,
                future_monthly_deposit=ppf_monthly,
                future_annual_rate_percent=ppf_rate,
                extension_mode=ppf_ext,
                step_up_type="percent" if ppf_stepup > 0 else "none",
                step_up_value=ppf_stepup,
            )
        else:
            st.warning("Provide PPF history above to include it.")

# ------------------------------------------------------------ PF (EPF) -----
pf_spec = None
with st.expander("\U0001F3E6  PF (EPF)", expanded=True):
    include_pf = st.checkbox("Include PF (EPF) in my portfolio", value=True, key="inc_pf")
    if include_pf:
        c1, c2, c3 = st.columns(3)
        pf_balance = c1.number_input("Current EPF balance (Rs)", min_value=0.0,
                                     value=800000.0, step=10000.0, key="pf_bal",
                                     help="From your passbook / UAN portal.")
        pf_emp = c2.number_input("Your monthly contribution (Rs)", min_value=0.0,
                                 value=6000.0, step=500.0, key="pf_emp")
        pf_empr_in = c3.number_input("Employer monthly contribution (Rs)", min_value=0.0,
                                     value=6000.0, step=500.0, key="pf_empr")
        pf_split = st.checkbox(
            "Employer amount is the full 12% — auto-split the 8.33% EPS (pension) portion",
            value=False, key="pf_split",
            help=f"EPS diversion is capped at Rs {EPS_MONTHLY_CAP:,}/month.")
        pf_empr = employer_pf_portion(pf_empr_in) if pf_split else pf_empr_in
        c1, c2, c3 = st.columns(3)
        pf_rate = c1.number_input("Interest rate (%)", min_value=0.0,
                                  value=float(get_rate("EPF").rate_percent), step=0.05,
                                  key="pf_rate", help="Defaults to the current EPFO rate.")
        pf_stepup = c2.number_input("Annual step-up (%)", min_value=0.0, value=5.0,
                                    step=1.0, key="pf_stepup")
        pf_retire = c3.number_input("Contribute until year-end", min_value=2026,
                                    max_value=2060, value=2045, key="pf_retire",
                                    help="Usually the year you turn 58.")
        if pf_split:
            st.caption(f"Employer share entering EPF: Rs {pf_empr:,.0f}/month "
                       f"(Rs {pf_empr_in - pf_empr:,.0f} to pension).")
        if pf_balance > 0 or pf_emp > 0 or pf_empr > 0:
            pf_spec = PFSpec(
                account=PFAccount(
                    current_balance=pf_balance,
                    monthly_employee=pf_emp,
                    monthly_employer_to_pf=pf_empr,
                    annual_rate_percent=pf_rate,
                    annual_step_up_percent=pf_stepup,
                    stop_contribution_date=date(int(pf_retire), 3, 31),
                ),
                base_date=date(2026, 3, 31),
            )
        else:
            st.warning("Provide an EPF balance or contribution to include it.")

# ------------------------------------------------------------------ NPS -----
nps_spec = None
with st.expander("\U0001F4C8  NPS (Tier I)", expanded=True):
    include_nps = st.checkbox("Include NPS in my portfolio", value=True, key="inc_nps")
    if include_nps:
        nps_mode = st.radio("NPS input", ["Enter manually", "Upload PDF statement"],
                            horizontal=True, key="nps_mode")
        nps_value = 0.0
        nps_xirr = None
        if nps_mode == "Upload PDF statement":
            up = st.file_uploader("NPS Tier I CRA statement PDF", type=["pdf"], key="nps_pdf")
            pw = st.text_input("PDF password", type="password", key="nps_pw")
            if up is not None:
                try:
                    stmt = parse_nps_statement(up.read(), pw or None)
                    nps_value = stmt.total_value
                    nps_xirr = stmt.xirr_percent
                    st.success(f"Parsed. Current value Rs {nps_value:,.0f}"
                               + (f", XIRR {nps_xirr:.2f}%" if nps_xirr else ""))
                except NPSParseError as e:
                    st.error(str(e))
        else:
            nps_value = st.number_input("Current NPS value (Rs)", min_value=0.0,
                                        value=800000.0, step=10000.0, key="nps_val")

        c1, c2, c3 = st.columns(3)
        nps_monthly = c1.number_input("Monthly contribution (Rs)", min_value=0.0,
                                      value=5000.0, step=500.0, key="nps_monthly")
        nps_rate = c2.number_input("Expected annual return (%)", min_value=0.0,
                                   value=float(nps_xirr) if nps_xirr else 10.0,
                                   step=0.5, key="nps_rate")
        retire_year = c3.number_input("Stop contributing at year-end", min_value=2026,
                                      max_value=2060, value=2045, key="nps_retire",
                                      help="Usually the year you turn 60.")
        if nps_value > 0 or nps_monthly > 0:
            nps_spec = NPSSpec(
                current_value=nps_value,
                base_date=date.today(),
                monthly_contribution=nps_monthly,
                annual_return_percent=nps_rate,
                stop_contribution_date=date(int(retire_year), 3, 31),
            )
        else:
            st.warning("Provide an NPS value or contribution to include it.")

# ------------------------------------------------------------------ APY -----
apy_spec = None
with st.expander("\U0001F6E1  APY (Atal Pension Yojana)", expanded=True):
    include_apy = st.checkbox("Include APY in my portfolio", value=True, key="inc_apy")
    if include_apy:
        c1, c2, c3 = st.columns(3)
        apy_slab = c1.selectbox("Monthly pension slab", PENSION_SLABS, index=4,
                                format_func=lambda p: f"Rs {p:,}", key="apy_slab")
        apy_age = c2.number_input("Entry age", min_value=18, max_value=40, value=30, key="apy_age")
        apy_first = c3.date_input("Joining (first contribution) date",
                                  value=date(2021, 4, 1), key="apy_first")
        c1, c2 = st.columns(2)
        apy_corpus = c1.number_input("Current APY corpus (Rs)", min_value=0.0,
                                     value=0.0, step=1000.0, key="apy_corpus")
        apy_rate = c2.number_input("Assumed return (%)", min_value=0.0,
                                   value=float(get_rate("APY").rate_percent),
                                   step=0.5, key="apy_rate",
                                   help="PFRDA's ~8% notional underlying the guarantee.")
        prescribed = monthly_contribution(apy_age, apy_slab)
        st.caption(f"Prescribed contribution: Rs {prescribed}/month. "
                   f"Guaranteed corpus at 60 is a floor.")
        account = APYAccount(
            pension_slab=apy_slab,
            entry_age=apy_age,
            contributions=[APYContribution(apy_first, prescribed)],
            current_corpus=apy_corpus,
            statement_from=apy_first,
            statement_to=None,
        )
        apy_spec = APYSpec(account=account, base_date=date.today(),
                           assumed_return_percent=apy_rate)

# ------------------------------------------------------------------ LIC -----
lic_spec = None
with st.expander("\U0001F6E1  LIC policies", expanded=True):
    include_lic = st.checkbox("Include LIC policies in my portfolio", value=True, key="inc_lic")
    if include_lic:
        st.caption(
            "Two kinds of LIC policy are supported. **Maturity-type** (endowment / "
            "money-back): enter **Sum Assured** + **Maturity year** — the guaranteed "
            "value credits in the maturity year (0 before then). **Income-type** (e.g. "
            "Jeevan Utsav): enter **Annual income** + **Income start year** — the "
            "guaranteed income accumulates each year. "
            "\U0001F512 The *policy no.* is a **local label only**, kept in this browser "
            "session to tell policies apart — it is never sent anywhere."
        )
        # Load the user's saved policies from disk once per session, then keep
        # editing them in session state (persisted back to disk on every edit).
        # (Re-read from disk if another page changed the file, so a stale copy is never saved back.)
        seed = session_rows(st.session_state, reset_keys=("lic_editor",))
        st.caption(f"\U0001F4BE Loaded from your saved policies "
                   f"({len(seed)} on file) — edits here are saved automatically.")
        default_rows = seed or [{
            "Policy no. (label only)": "", "Plan": "",
            "Sum assured (Rs)": 500000.0, "Maturity year": 2040,
        }]
        df_seed = pd.DataFrame(default_rows)
        for col in PORTFOLIO_COLUMNS:
            if col not in df_seed.columns:
                df_seed[col] = None
        df_seed = df_seed[PORTFOLIO_COLUMNS]

        edited = st.data_editor(
            df_seed,
            num_rows="dynamic", hide_index=True, use_container_width=True, key="lic_editor",
            column_config={
                "Policy no. (label only)": st.column_config.TextColumn(
                    help="For your reference only — never sent to the web."),
                "Plan": st.column_config.TextColumn(help="Optional, e.g. Jeevan Labh."),
                "Sum assured (Rs)": st.column_config.NumberColumn(min_value=0.0, format="%.0f"),
                "Maturity year": st.column_config.NumberColumn(
                    min_value=2026, max_value=2075, step=1, format="%d",
                    help="For maturity-type plans. Use the financial-year end after the "
                         "actual maturity date (e.g. Oct-2031 maturity → 2032)."),
                "Expected maturity value (Rs, optional)": st.column_config.NumberColumn(
                    min_value=0.0, format="%.0f",
                    help="From an official LIC illustration (Sum Assured + bonuses), if you "
                         "have it. Leave 0 to use the guaranteed Sum Assured floor."),
                "Annual income (Rs, optional)": st.column_config.NumberColumn(
                    min_value=0.0, format="%.0f",
                    help="For income-type plans like Jeevan Utsav (e.g. ~10% of Sum Assured "
                         "per year). Leave 0 for normal maturity policies."),
                "Income start year": st.column_config.NumberColumn(
                    min_value=2026, max_value=2075, step=1, format="%d",
                    help="First year the income is received — usually the year after your "
                         "premium-paying term ends."),
            },
        )
        rows = edited.to_dict("records")
        policies = [p for p in (policy_from_row(r) for r in rows) if p]
        # Persist back so the entry survives reruns and syncs with the LIC page.
        # Only write to disk when the table holds real policies, so an empty
        # placeholder row never silently wipes the saved file.
        st.session_state["lic_policies"] = rows
        if policies:
            save_session(st.session_state, rows)
        if policies:
            lic_spec = LICSpec(policies=policies)
            n_mat = sum(1 for p in policies if p.is_maturity)
            n_inc = sum(1 for p in policies if p.is_income)
            st.caption(
                f"{len(policies)} policy(ies) added — {n_mat} maturity-type, {n_inc} "
                "income-type. Maturity values credit in each policy's maturity year; "
                "guaranteed income accumulates yearly from its start year."
            )
        else:
            st.warning("Enter a Sum Assured + maturity year, or an annual income + start "
                       "year, to include an LIC policy.")

# -------------------------------------------------------------- Compute -----
st.header("Combined projection")
if st.button("Project my portfolio", type="primary"):
    if not (ppf_spec or pf_spec or nps_spec or apy_spec or lic_spec):
        st.error("Add at least one scheme above.")
    else:
        dates = milestone_dates()
        result = build_portfolio(dates, ppf_spec=ppf_spec, pf_spec=pf_spec,
                                 nps_spec=nps_spec, apy_spec=apy_spec, lic_spec=lic_spec)
        st.caption("Included: " + ", ".join(result.included))

        df = pd.DataFrame([{
            "Milestone": r.as_of.year,
            "As of": r.as_of.strftime("%d-%b-%Y"),
            "PPF (Rs)": round(r.ppf),
            "PF (Rs)": round(r.pf),
            "NPS (Rs)": round(r.nps),
            "APY (Rs)": round(r.apy),
            "LIC (Rs)": round(r.lic),
            "Total (Rs)": round(r.total),
        } for r in result.rows])

        final_total = result.rows[-1].total
        st.metric(f"Projected total by {result.rows[-1].as_of.year}", f"Rs {final_total:,.0f}")

        st.dataframe(
            df.style.format({c: "{:,.0f}" for c in
                             ["PPF (Rs)", "PF (Rs)", "NPS (Rs)", "APY (Rs)", "LIC (Rs)", "Total (Rs)"]}),
            hide_index=True, use_container_width=True,
        )

        fig = go.Figure()
        years = [r.as_of.year for r in result.rows]
        for label, key, color in [("PPF", "ppf", "#2E86AB"),
                                   ("PF", "pf", "#3CB371"),
                                   ("NPS", "nps", "#A23B72"),
                                   ("APY", "apy", "#F18F01"),
                                   ("LIC", "lic", "#C73E1D")]:
            vals = [getattr(r, key) for r in result.rows]
            if any(vals):
                fig.add_trace(go.Bar(name=label, x=years, y=vals, marker_color=color))
        fig.update_layout(barmode="stack", title="Portfolio value at each milestone",
                          xaxis_title="Year", yaxis_title="Rs", height=450,
                          legend=dict(orientation="h"))
        st.plotly_chart(fig, use_container_width=True)

        st.caption(
            "Rates default to the web-verified government figures shown at the top "
            "(editable per scheme). PPF & EPF interest is credited at each 31-March FY "
            "end; NPS is market-linked (rate is an assumption); APY is government-"
            "guaranteed, so its age-60 corpus is a floor. LIC maturity policies credit "
            "their guaranteed value (Sum Assured, or your illustration figure) in the year "
            "they mature (0 before then); LIC income policies (e.g. Jeevan Utsav) accumulate "
            "their guaranteed yearly income from its start year. The 2026 milestone reflects "
            "the most recent completed financial year (baseline)."
        )
