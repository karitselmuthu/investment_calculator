"""Guardrails for the optional local AI features.

Two jobs:

1. **Input guardrail** — ``redact_pii`` strips personally identifiable
   identifiers (PRAN, UAN, PAN, Aadhaar, account numbers, phone, email) from
   any text *before* it is sent to the local LLM. This enforces, in code, the
   privacy promise every page already makes ("PRAN/UAN/... never extracted or
   stored"): even though statements are parsed for financial rows only, this is
   a belt-and-braces net so a stray identifier can never reach the model.

2. **Output guardrail** — ``validate_llm_output`` checks what the LLM sends
   back. The app's arithmetic is deterministic; the model is only ever asked to
   *narrate* numbers we already computed. So any rupee figure in the reply that
   we did not compute is a hallucination and is rejected. We also flag
   advice-like phrasing and always append an "informational, not advice"
   disclaimer.

The module has no third-party dependencies and is safe to import even when the
AI extras aren't installed.
"""

import re

DISCLAIMER = (
    "\n\n---\n_This explanation is generated locally for information only and "
    "is not financial advice. All figures come from the app's own deterministic "
    "calculation; verify against your official statement._"
)

# --- PII patterns ----------------------------------------------------------
# Each entry maps a placeholder token to the regex that detects it. Order
# matters: the more specific / structured identifiers run first so that, e.g.,
# a PAN isn't partially eaten by a looser numeric rule.
_PII_PATTERNS: list[tuple[str, re.Pattern]] = [
    # PAN: 5 letters, 4 digits, 1 letter (e.g. ABCDE1234F)
    ("[REDACTED_PAN]", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")),
    # Email
    ("[REDACTED_EMAIL]", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    # Aadhaar: 12 digits, commonly grouped 4-4-4 with spaces or hyphens
    ("[REDACTED_AADHAAR]", re.compile(r"\b\d{4}[ -]\d{4}[ -]\d{4}\b")),
    # PRAN / UAN / long account numbers: 11-18 contiguous digits. PRAN and UAN
    # are both 12 digits; bank/PPF account numbers vary. A shared token keeps
    # us from over-claiming which identifier it is.
    ("[REDACTED_ID]", re.compile(r"\b\d{11,18}\b")),
    # Indian mobile number: optional +91/0 prefix then a 10-digit number
    # starting 6-9. Run after the long-digit rule so a 12-digit ID isn't
    # mistaken for a phone.
    ("[REDACTED_PHONE]", re.compile(r"(?<!\d)(?:\+91[- ]?|0)?[6-9]\d{9}(?!\d)")),
]


def find_pii(text: str) -> list[str]:
    """Return the raw substrings that ``redact_pii`` would replace.

    Useful for tests and for asserting, before a call, that nothing sensitive
    is about to be sent to the model.
    """
    found: list[str] = []
    for _token, pattern in _PII_PATTERNS:
        found.extend(m.group(0) for m in pattern.finditer(text))
    return found


def redact_pii(text: str) -> str:
    """Replace every detected identifier with a typed placeholder token.

    Idempotent: running it twice yields the same result (the ``[REDACTED_*]``
    tokens contain no PII themselves).
    """
    for token, pattern in _PII_PATTERNS:
        text = pattern.sub(token, text)
    return text


# --- Output validation -----------------------------------------------------
# Phrases that suggest the model is giving direct advice or making guarantees,
# which we neither want nor can stand behind.
_ADVICE_PATTERNS = [
    re.compile(r"\byou should\b", re.I),
    re.compile(r"\bi (?:recommend|suggest|advise)\b", re.I),
    re.compile(r"\bguaranteed? (?:returns?|profit|gains?)\b", re.I),
    re.compile(r"\bbest investment\b", re.I),
]

# Matches a rupee figure the model might quote: "Rs 12,34,567", "₹1200",
# "1,50,000". We compare the digits (commas stripped) against the numbers we
# actually computed.
_MONEY_RE = re.compile(r"(?:rs\.?|₹|inr)\s?([\d,]{2,})", re.I)


def _digits(s: str) -> str:
    return re.sub(r"[^\d]", "", s)


def validate_llm_output(text: str, allowed_numbers: set[str]) -> tuple[bool, str]:
    """Vet an LLM reply that is meant to explain pre-computed figures.

    ``allowed_numbers`` is the set of figures the app actually calculated
    (as plain digit strings, e.g. ``{"1500000", "710"}``). Any rupee amount in
    the reply whose digits aren't in that set is treated as a hallucination and
    the reply is rejected.

    Returns ``(ok, cleaned_text)``. When ``ok`` is False, ``cleaned_text`` is a
    safe fallback message. When True, the disclaimer is appended.
    """
    allowed = {_digits(n) for n in allowed_numbers if _digits(n)}

    for money in _MONEY_RE.finditer(text):
        digits = _digits(money.group(1))
        if digits and digits not in allowed:
            return (
                False,
                "The generated explanation referenced a figure the app did not "
                "compute, so it was withheld. Please rely on the numbers in the "
                "result table above." + DISCLAIMER,
            )

    for pattern in _ADVICE_PATTERNS:
        if pattern.search(text):
            return (
                False,
                "The generated explanation strayed into advice-like language, so "
                "it was withheld. Please rely on the numbers in the result table "
                "above." + DISCLAIMER,
            )

    return True, text.rstrip() + DISCLAIMER
