"""Thin client for a local Ollama LLM, used only to *explain* numbers the app
has already computed — it never produces a figure of its own.

Design guarantees:
  - **Graceful degradation.** ``is_available()`` pings the local Ollama server;
    if it isn't running (or the package/host is unreachable), the caller hides
    the AI feature and the calculators work exactly as before.
  - **Guardrailed.** Every prompt is run through ``redact_pii`` on the way in and
    every reply through ``validate_llm_output`` on the way out (see
    ``common.guardrails``), so no stray identifier is sent to the model and no
    invented rupee figure is shown to the user.

Only depends on ``requests`` (already a core dependency) — importing this module
never requires the optional AI extras.
"""

import requests
import streamlit as st

from common.config import OLLAMA_URL, OLLAMA_MODEL, OLLAMA_TIMEOUT
from common.guardrails import redact_pii, validate_llm_output

_SYSTEM_PROMPT = (
    "You are a concise assistant that explains Indian retirement-savings "
    "projections to a layperson. You are given figures that have ALREADY been "
    "calculated by the application. Your job is only to explain what they mean "
    "and what drives them (interest rate, deposit amount, time, the statutory "
    "cap, any step-up). Rules: do NOT invent, recompute, or state any rupee "
    "amount that is not already in the numbers given to you. Do NOT give "
    "financial advice, recommendations, or guarantees. Keep it to a short "
    "paragraph or a few bullet points."
)


@st.cache_data(ttl=30, show_spinner=False)
def is_available() -> bool:
    """True if a local Ollama server answers within a second. Cached briefly so
    the check doesn't run on every Streamlit rerun."""
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=1)
        return r.status_code == 200
    except requests.RequestException:
        return False


def generate(prompt: str, *, system: str = _SYSTEM_PROMPT) -> str:
    """Send a single prompt to Ollama and return the completion text.

    Raises ``RuntimeError`` with a friendly message if the server can't be
    reached, so the UI can show it with ``st.error`` instead of a traceback.
    """
    try:
        r = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "system": system,
                "prompt": prompt,
                "stream": False,
            },
            timeout=OLLAMA_TIMEOUT,
        )
        r.raise_for_status()
    except requests.RequestException as e:
        raise RuntimeError(
            f"Could not reach the local Ollama server at {OLLAMA_URL}. "
            f"Is it running (`ollama serve`) and is the model pulled "
            f"(`ollama pull {OLLAMA_MODEL}`)? [{e}]"
        ) from e
    return r.json().get("response", "").strip()


def explain_ppf(result, rate, assumptions: dict) -> str:
    """Build a grounded prompt from an already-computed PPF ``ProjectionResult``,
    call the model, and return a guardrail-validated explanation.

    ``result``      - ppf_engine.calculator.ProjectionResult
    ``rate``        - common.rates.GovtRate used for the projection
    ``assumptions`` - the user's future inputs (monthly deposit, step-up, etc.)
    """
    # The exact set of figures the model is allowed to mention. The output
    # validator rejects any rupee amount outside this set.
    allowed_numbers = {
        str(round(result.final_balance)),
        str(assumptions.get("future_monthly_deposit", "")),
        str(rate.rate_percent),
    }
    for y in result.years:
        allowed_numbers.add(str(round(y.closing_balance)))
        allowed_numbers.add(str(round(y.deposits)))
        allowed_numbers.add(str(int(y.interest)))

    year_lines = "\n".join(
        f"  - FY {y.fy_label}: deposits Rs {round(y.deposits)}, "
        f"interest Rs {int(y.interest)}, closing balance Rs {round(y.closing_balance)}"
        f"{'  [OVER the Rs 1,50,000 cap]' if y.excess_deposit_flag else ''}"
        for y in result.years
    )
    prompt = redact_pii(
        "Explain this PPF (Public Provident Fund) projection.\n\n"
        f"Interest rate used: {rate.rate_percent}% per year.\n"
        f"Assumed future monthly deposit: Rs {assumptions.get('future_monthly_deposit')}.\n"
        f"Yearly step-up: {assumptions.get('step_up_type', 'none')} "
        f"{assumptions.get('step_up_value', '')}.\n"
        f"Maturity date: {result.maturity_date}.\n"
        f"Final projected value on {result.final_date}: Rs {round(result.final_balance)}.\n\n"
        "Year-by-year:\n"
        f"{year_lines}\n\n"
        "Explain in plain language what drives the growth and what the cap "
        "warning (if any) means. Do not state any rupee figure not listed above."
    )

    raw = generate(prompt)
    ok, cleaned = validate_llm_output(raw, allowed_numbers)
    return cleaned
