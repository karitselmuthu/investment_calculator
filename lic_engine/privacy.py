"""Privacy guard for the LIC Policy Advisor.

The advisor looks up a plan by its **public policy/plan name** (e.g. "LIC New
Endowment Plan") and never needs a subscriber's own policy number. This module
enforces that promise *in code* before any text is put on the network:

- ``ensure_name_only`` raises ``PolicyNumberError`` if the text the user typed
  contains anything that looks like a personal policy number or other
  identifier (a run of digits, a PAN, Aadhaar, phone, email, ...). This is the
  belt-and-braces net behind the UI's "name only" instruction.
- ``sanitize_name`` returns a cleaned, name-only query string, stripping any
  stray identifiers just in case.

An LIC policy number is typically a 9-digit number; some older ones differ. We
treat any run of 6 or more digits as a probable policy number and refuse, which
is intentionally conservative — a plan *name* never contains a 6-digit run
(plan/UIN codes like "Plan 914" or "512N277V02" are short and handled by the
registry, not typed into the search box).
"""

import re

from common.guardrails import find_pii

# A run of 6+ digits is almost certainly a policy/account number, not a name.
_LONG_DIGIT_RUN = re.compile(r"\d{6,}")


class PolicyNumberError(ValueError):
    """Raised when a lookup query contains a policy number or other PII.

    Carries a user-facing message explaining that only the policy *name* may be
    searched — never a personal policy number.
    """


def looks_like_policy_number(text: str) -> bool:
    """True if ``text`` contains a long digit run typical of a policy number."""
    return bool(_LONG_DIGIT_RUN.search(text or ""))


def ensure_name_only(text: str) -> str:
    """Return ``text`` unchanged if it is safe to search, else raise.

    Safe means: no long digit run and none of the identifiers that
    ``common.guardrails`` knows how to redact (PAN, Aadhaar, phone, email,
    long IDs). This runs *before* the query is sent anywhere.
    """
    pii = find_pii(text or "")
    if looks_like_policy_number(text) or pii:
        raise PolicyNumberError(
            "For your privacy this tool searches by **policy name only** and will "
            "not send a policy number, PAN, Aadhaar, phone or email to the web. "
            "Please enter just the plan name — for example “LIC New Endowment "
            "Plan” or “Jeevan Labh” — with no numbers."
        )
    return text


def sanitize_name(text: str) -> str:
    """Best-effort cleanup: strip any identifiers and collapse whitespace.

    ``ensure_name_only`` already rejects unsafe input, but this is applied to the
    final query string as a second layer so nothing sensitive can ever be built
    into a URL even if the caller forgot to validate.
    """
    cleaned = _LONG_DIGIT_RUN.sub(" ", text or "")
    for raw in find_pii(cleaned):
        cleaned = cleaned.replace(raw, " ")
    return re.sub(r"\s+", " ", cleaned).strip()
