import streamlit as st

st.set_page_config(page_title="Financial Tools", page_icon="\U0001F4CA", layout="centered")
st.title("Financial Tools")
st.write("Use the sidebar to open a calculator:")
st.markdown(
    "- **PPF Calculator** — maturity projection from your PPF statement\n"
    "- **NPS Scheme Advisor** — compare your current NPS scheme against alternatives\n"
    "- **APY Calculator** — Atal Pension Yojana corpus & guaranteed pension projection\n"
    "- **PF (EPF) Calculator** — provident-fund corpus from employee + employer contributions\n"
    "- **Retirement Portfolio** — combined PPF + PF + NPS + APY + LIC value every year to retirement (2043)\n"
    "- **Wealth Analyser** — today's balances + a target corpus → extra monthly saving needed\n"
    "- **LIC Policy Advisor** — look up an LIC plan by name for its benefits, sum assured & maturity value"
)
st.caption(
    "Interest rates default to the current government figures (PPF: Min. of Finance / "
    "NSI; EPF: EPFO), web-verified and shown with their source on each page."
)
