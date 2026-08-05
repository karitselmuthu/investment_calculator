import streamlit as st
import pandas as pd

from lic_engine.advisor import lookup_policy
from lic_engine.privacy import PolicyNumberError
from lic_engine.registry import all_policy_names, VERIFIED_ON, OFFICIAL_SITE
from lic_engine.holdings import policy_from_row, PORTFOLIO_COLUMNS
from lic_engine.store import load_policies, save_policies

st.set_page_config(page_title="LIC Policy Advisor", page_icon="\U0001F6E1", layout="centered")
st.title("LIC Policy Advisor")
st.caption(
    "Look up an LIC of India plan by its **name** to see its benefits, how the "
    "sum assured works, and what is paid at the **end of the term (maturity)**. "
    "Searches the web by policy name only."
)

# --- Privacy banner: name only, never a personal policy number ---------------
st.warning(
    "\U0001F512 **Privacy:** enter only the **policy/plan name** (e.g. “LIC Jeevan "
    "Labh”). Do **not** enter your personal policy number — this tool refuses to "
    "search any number, PAN, Aadhaar, phone or email, so nothing that identifies "
    "you is ever sent to the web."
)

st.header("1. Which policy?")
col1, col2 = st.columns([2, 1])
with col1:
    typed = st.text_input(
        "Policy / plan name",
        placeholder="e.g. Jeevan Labh, New Endowment Plan, Jeevan Umang",
    )
with col2:
    picked = st.selectbox(
        "…or pick a known plan",
        ["—"] + all_policy_names(),
        help="Common LIC plans in the built-in reference table.",
    )

use_web = st.checkbox("Search the web for the latest official details", value=True,
                      help="Off = show the built-in reference details only, fully offline.")

policy_name = typed.strip() or ("" if picked == "—" else picked)

if st.button("Look up policy", type="primary"):
    if not policy_name:
        st.info("Enter a policy name above, or pick one from the list.")
        st.stop()

    try:
        with st.spinner("Looking up policy details…"):
            result = lookup_policy(policy_name, use_web=use_web)
    except PolicyNumberError as e:
        st.error(str(e))
        st.stop()

    if not result.found:
        st.error(
            f"Couldn't find “{policy_name}”. Try the exact plan name (e.g. "
            "“Jeevan Labh”) or pick one from the list on the right."
        )
        st.stop()

    p = result.matched

    # --- Curated benefit structure (deterministic reference) -----------------
    if p is not None:
        st.header("2. " + p.name)
        c1, c2, c3 = st.columns(3)
        c1.metric("Category", p.category.split("(")[0].strip())
        c2.metric("Plan / Table no.", p.plan_no, help="Reference — confirm on licindia.in")
        c3.metric("UIN", p.uin, help="IRDAI Unique Identification Number (reference)")
        st.caption(f"Typical policy term: **{p.term_range}**")

        st.subheader("\U0001F4B0 Sum assured")
        st.write(p.sum_assured_basis)

        st.subheader("\U0001F3AF Maturity benefit — what you get at the end of the term")
        if p.has_maturity_benefit:
            st.success(p.maturity_benefit)
        else:
            st.info(p.maturity_benefit)

        st.subheader("\U0001F6E1 Death benefit — during the term")
        st.write(p.death_benefit)

        st.subheader("✨ Key benefits")
        for b in p.key_benefits:
            st.write("- " + b)

        st.caption(
            f"Benefit *structure* from the app's built-in reference table (noted "
            f"{VERIFIED_ON.strftime('%d-%b-%Y')}). Actual rupee amounts depend on your "
            f"age, sum assured and term — see an official illustration on "
            f"[licindia.in]({OFFICIAL_SITE})."
        )
    else:
        st.header("2. Web results for “" + result.query + "”")
        st.info(
            "This plan isn't in the built-in reference table, so the details below "
            "come only from the web sources. Confirm on the official LIC site."
        )

    # --- Web sources (fetched by name only) ----------------------------------
    st.subheader("\U0001F517 Official & web sources")
    st.caption(result.web_note)
    if result.sources:
        for s in result.sources:
            st.markdown(f"- [{s.title or s.url}]({s.url})")
        if result.page_excerpt:
            with st.expander("Text pulled from the top source"):
                st.write(result.page_excerpt)
    else:
        st.write("_No web sources retrieved — showing built-in reference details only._")

    st.divider()
    st.caption(
        "Informational only, not insurance advice. LIC periodically revises and "
        "withdraws plans; always verify the current terms, benefits and sum assured "
        f"in the policy document on the official site, [licindia.in]({OFFICIAL_SITE})."
    )
else:
    st.info("Enter a policy name and click **Look up policy**.")

# ------------------------------------------------------------------------------
# Add YOUR policy to the Retirement Portfolio (local only — never networked)
# ------------------------------------------------------------------------------
st.divider()
st.header("Add a policy to your Retirement Portfolio")
st.caption(
    "Enter your own policy's **Sum Assured** and **maturity year** to include its "
    "guaranteed maturity value in the combined **Retirement Portfolio**. Saved "
    "policies are stored locally and loaded automatically next time — no re-entering. "
    "\U0001F512 The policy number is a **local label only** — it stays on your machine "
    "so you can tell policies apart, and is **never sent to the web** "
    "(this tool only ever searches by policy *name*)."
)

# Load saved policies from disk once per session.
if "lic_policies" not in st.session_state:
    st.session_state["lic_policies"] = load_policies()

MATURITY_TYPE = "Maturity lump sum (endowment / money-back)"
INCOME_TYPE = "Annual income (e.g. Jeevan Utsav)"
BLANK_PICK = "— enter manually —"

# Widget keys so a "prefill from saved policy" picker can populate the form.
FKEYS = {"ref": "lic_f_ref", "plan": "lic_f_plan", "ptype": "lic_f_ptype",
         "sa": "lic_f_sa", "mat": "lic_f_mat", "exp": "lic_f_exp",
         "income": "lic_f_income", "incstart": "lic_f_incstart"}


def _policy_label(i: int, row: dict) -> str:
    plan_n = (row.get("Plan") or "LIC policy").strip()
    ref_n = (row.get("Policy no. (label only)") or "").strip()
    sa_n = float(row.get("Sum assured (Rs)") or 0)
    inc_n = row.get("Annual income (Rs, optional)")
    has_income = isinstance(inc_n, (int, float)) and inc_n == inc_n and inc_n > 0  # not None/NaN/0
    mat_n = row.get("Maturity year")
    mat_txt = int(mat_n) if isinstance(mat_n, (int, float)) and mat_n == mat_n else mat_n
    kind = (f"income Rs {float(inc_n):,.0f}/yr" if has_income else f"matures {mat_txt}")
    tag = f" [{ref_n}]" if ref_n else ""
    return f"{i + 1}. {plan_n}{tag} — SA Rs {sa_n:,.0f}, {kind}"


_saved_rows = st.session_state.get("lic_policies", [])
_label_to_row = {_policy_label(i, r): r for i, r in enumerate(_saved_rows)}

# A pending message / field reset survives the rerun after a successful add.
if _msg := st.session_state.pop("_lic_msg", None):
    st.success(_msg)
if st.session_state.pop("_lic_reset", False):
    for _k in list(FKEYS.values()) + ["lic_prefill_pick"]:
        st.session_state.pop(_k, None)

# Seed form defaults once (so keyed widgets have an initial value).
_form_defaults = {"ref": "", "plan": (policy_name or ""), "ptype": MATURITY_TYPE,
                  "sa": 500000.0, "mat": 2040, "exp": 0.0, "income": 0.0, "incstart": 2034}
for _name, _key in FKEYS.items():
    st.session_state.setdefault(_key, _form_defaults[_name])


def _prefill_from_saved():
    """Copy a chosen saved policy's data into the add-form fields."""
    row = _label_to_row.get(st.session_state.get("lic_prefill_pick"))
    if row is None:
        return
    st.session_state[FKEYS["ref"]] = row.get("Policy no. (label only)") or ""
    st.session_state[FKEYS["plan"]] = row.get("Plan") or ""
    st.session_state[FKEYS["sa"]] = float(row.get("Sum assured (Rs)") or 0.0)
    income = row.get("Annual income (Rs, optional)")
    if income:  # income-type policy
        st.session_state[FKEYS["ptype"]] = INCOME_TYPE
        st.session_state[FKEYS["income"]] = float(income)
        st.session_state[FKEYS["incstart"]] = int(row.get("Income start year") or 2034)
        st.session_state[FKEYS["mat"]] = 2040
        st.session_state[FKEYS["exp"]] = 0.0
    else:  # maturity-type policy
        st.session_state[FKEYS["ptype"]] = MATURITY_TYPE
        st.session_state[FKEYS["mat"]] = int(row.get("Maturity year") or 2040)
        st.session_state[FKEYS["exp"]] = float(row.get("Expected maturity value (Rs, optional)") or 0.0)
        st.session_state[FKEYS["income"]] = 0.0
        st.session_state[FKEYS["incstart"]] = 2034


if _label_to_row:
    st.selectbox(
        "Prefill from a saved policy (by name)", [BLANK_PICK] + list(_label_to_row),
        key="lic_prefill_pick", on_change=_prefill_from_saved,
        help="Pick one of your saved policies to auto-fill the form below, then edit and re-add.",
    )

with st.form("add_lic_policy"):
    c1, c2 = st.columns(2)
    ref = c1.text_input("Policy no. (label only, optional)", key=FKEYS["ref"],
                        placeholder="e.g. last 4 digits — for your reference")
    plan = c2.text_input("Plan name (optional)", key=FKEYS["plan"],
                         placeholder="e.g. Jeevan Labh")
    ptype = st.radio(
        "How does this policy pay out?", [MATURITY_TYPE, INCOME_TYPE], key=FKEYS["ptype"],
        help="Endowment/money-back plans pay a lump sum at maturity. Income plans "
             "like Jeevan Utsav pay a guaranteed amount every year for life.",
    )
    sum_assured = st.number_input("Sum assured (Rs)", min_value=0.0, step=50000.0, key=FKEYS["sa"])

    st.markdown("**If it pays a maturity lump sum:**")
    c3, c4 = st.columns(2)
    maturity_year = c3.number_input("Maturity year", min_value=2026, max_value=2075, step=1,
                                    key=FKEYS["mat"],
                                    help="Use the financial-year end after the actual "
                                         "maturity date (e.g. Oct-2031 maturity → 2032).")
    expected = c4.number_input("Expected maturity value (Rs, optional)", min_value=0.0,
                               step=50000.0, key=FKEYS["exp"],
                               help="From an official LIC illustration (Sum Assured + bonuses), "
                                    "if you have it. Leave 0 to use the guaranteed Sum Assured.")

    st.markdown("**If it pays annual income:**")
    c5, c6 = st.columns(2)
    annual_income = c5.number_input("Annual income (Rs)", min_value=0.0, step=10000.0,
                                    key=FKEYS["income"],
                                    help="Guaranteed yearly income — e.g. ~10% of Sum Assured "
                                         "for Jeevan Utsav.")
    income_start = c6.number_input("Income start year", min_value=2026, max_value=2075, step=1,
                                   key=FKEYS["incstart"],
                                   help="First year the income is received — usually the year "
                                        "after your premium-paying term ends.")

    submitted = st.form_submit_button("Add to my portfolio", type="primary")
    if submitted:
        row = {col: None for col in PORTFOLIO_COLUMNS}
        row["Policy no. (label only)"] = ref
        row["Plan"] = plan
        row["Sum assured (Rs)"] = float(sum_assured)
        if ptype == MATURITY_TYPE:
            row["Maturity year"] = int(maturity_year)
            row["Expected maturity value (Rs, optional)"] = float(expected)
        else:
            row["Annual income (Rs, optional)"] = float(annual_income)
            row["Income start year"] = int(income_start)

        parsed = policy_from_row(row)
        if parsed is None:
            st.error(
                "Couldn't add this policy. For a **maturity** policy enter a Sum Assured "
                "> 0; for an **income** policy enter an Annual income > 0."
            )
        else:
            st.session_state.setdefault("lic_policies", [])
            st.session_state["lic_policies"].append(row)
            save_policies(st.session_state["lic_policies"])  # persist to disk
            if parsed.is_income:
                st.session_state["_lic_msg"] = (
                    f"Added income policy (Rs {annual_income:,.0f}/yr from {int(income_start)}). "
                    "Open the **Retirement Portfolio** page to see it in your combined total."
                )
            else:
                st.session_state["_lic_msg"] = (
                    f"Added (Sum Assured Rs {sum_assured:,.0f}, matures {int(maturity_year)}). "
                    "Open the **Retirement Portfolio** page to see it in your combined total."
                )
            st.session_state["_lic_reset"] = True  # clear the form for the next add
            st.rerun()

saved = st.session_state.get("lic_policies", [])
if saved:
    st.caption(f"{len(saved)} LIC policy(ies) saved for the portfolio (stored locally):")
    saved_df = pd.DataFrame(saved).reindex(columns=PORTFOLIO_COLUMNS)
    st.dataframe(saved_df, hide_index=True, use_container_width=True)
    if st.button("Clear saved policies"):
        st.session_state["lic_policies"] = []
        save_policies([])  # clear on disk too
        st.rerun()
