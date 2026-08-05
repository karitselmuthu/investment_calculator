"""Tests for common.guardrails — PII redaction and LLM output validation.

Run with:  python -m pytest tests/test_guardrails.py
(or plain:  python tests/test_guardrails.py)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common.guardrails import (  # noqa: E402
    DISCLAIMER,
    find_pii,
    redact_pii,
    validate_llm_output,
)


# --- PII redaction ---------------------------------------------------------

def test_redacts_pran_uan_12_digits():
    text = "PRAN 110012345678 and UAN 100987654321 belong to the holder."
    out = redact_pii(text)
    assert "110012345678" not in out
    assert "100987654321" not in out
    assert out.count("[REDACTED_ID]") == 2


def test_redacts_pan():
    out = redact_pii("PAN: ABCDE1234F on file")
    assert "ABCDE1234F" not in out
    assert "[REDACTED_PAN]" in out


def test_redacts_email_and_phone():
    out = redact_pii("Contact me@example.com or +91 9876543210 anytime.")
    assert "me@example.com" not in out
    assert "9876543210" not in out
    assert "[REDACTED_EMAIL]" in out
    assert "[REDACTED_PHONE]" in out


def test_redacts_aadhaar_grouped():
    out = redact_pii("Aadhaar 1234 5678 9012 recorded")
    assert "1234 5678 9012" not in out
    assert "[REDACTED_AADHAAR]" in out


def test_find_pii_lists_matches():
    matches = find_pii("PRAN 110012345678, PAN ABCDE1234F")
    assert "110012345678" in matches
    assert "ABCDE1234F" in matches


def test_redact_is_idempotent():
    once = redact_pii("PRAN 110012345678")
    twice = redact_pii(once)
    assert once == twice


def test_financial_figures_are_not_pii():
    # A rupee amount must survive redaction — it isn't an identifier.
    out = redact_pii("Projected value Rs 1,50,000 at maturity.")
    assert "1,50,000" in out


# --- Output validation -----------------------------------------------------

def test_accepts_reply_with_only_allowed_numbers():
    reply = "Your PPF grows to Rs 15,00,000 driven by the 7.1% rate."
    ok, cleaned = validate_llm_output(reply, {"1500000", "7.1"})
    assert ok is True
    assert cleaned.endswith(DISCLAIMER)


def test_rejects_hallucinated_number():
    reply = "Your corpus will reach Rs 99,99,999 — a great outcome."
    ok, cleaned = validate_llm_output(reply, {"1500000"})
    assert ok is False
    assert "99,99,999" not in cleaned


def test_rejects_advice_language():
    reply = "You should invest more into this scheme immediately."
    ok, cleaned = validate_llm_output(reply, set())
    assert ok is False


def test_rejects_guarantee_language():
    reply = "This gives guaranteed returns forever."
    ok, _ = validate_llm_output(reply, set())
    assert ok is False


if __name__ == "__main__":
    # Minimal runner so the file works without pytest installed.
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"  PASS  {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL  {fn.__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    sys.exit(1 if failed else 0)
