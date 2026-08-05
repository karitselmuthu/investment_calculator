"""Best-effort parser for EPF (Employees' Provident Fund) member passbook PDFs.

The EPFO member passbook (downloaded from the EPFO/UAN portal) lists, per wage
month, the employee share, the employer share that lands in EPF, and the EPS
(pension) diversion, plus a closing balance. Layouts vary between passbook
downloads, so this parser extracts only what it can reliably find: the
contribution rows, the closing EE/ER balances (the PF corpus), and — inferred
from the latest row — the current monthly employee and employer-to-PF amounts.

Only financial figures are selected into the returned data. To run these
regexes the PDF's full page text is loaded into memory transiently, so PII does
pass through RAM while parsing; but UAN, Member ID, name, employer and bank
details are never written to any output structure, persisted, logged, or
transmitted — they are simply not matched or kept.
"""

import io
import re
from datetime import date, datetime

import pdfplumber

from common.pdf_utils import decrypt_if_needed, PdfDecryptError
from .models import PFContribution


class PFParseError(Exception):
    pass


_AMT = r"([\d,]+\.\d{2})"
_MONTH = r"([A-Za-z]{3}[-/ ]\d{4})"      # Apr-2023 / Apr 2023
_DATE = r"(\d{2}[-/]\d{2}[-/]\d{4})"

# A contribution row: a wage month followed (in column order) by the EE, ER and
# EPS/pension amounts. The lazy ".*?" skips the deposit date and type text; the
# date can't be captured as an amount because it has no ".dd" decimal part.
_CONTRIB_LINE = re.compile(_MONTH + r".*?" + _AMT + r"\s+" + _AMT + r"\s+" + _AMT)
# Combined EE+ER balance, if the passbook prints one total.
_COMBINED_BAL = re.compile(r"total\s+balance[^0-9]*" + _AMT, re.IGNORECASE)
# Closing balance row with separate EE and ER columns (EE first, then ER).
_CLOSING_BAL = re.compile(r"closing\s+balance[^0-9]*" + _AMT + r"\s+" + _AMT, re.IGNORECASE)
_PERIOD_LINE = re.compile(
    r"(?:period|from)\s*:?\s*" + _DATE + r"\s*(?:to|-)\s*" + _DATE, re.IGNORECASE
)


def _amount(s: str) -> float:
    return float(s.replace(",", ""))


def _parse_date(s: str) -> date:
    return datetime.strptime(s.replace("/", "-"), "%d-%m-%Y").date()


def _month_key(wage_month: str):
    """Sort key for a wage month like 'Apr-2023'; falls back to None on failure."""
    norm = wage_month.replace("/", "-").replace(" ", "-")
    for fmt in ("%b-%Y", "%B-%Y"):
        try:
            return datetime.strptime(norm, fmt).date()
        except ValueError:
            continue
    return None


def parse_pf_statement(file_bytes: bytes, password: str | None = None) -> dict:
    """Returns {
        'contributions': list[PFContribution] (oldest first when months parse),
        'statement_from': date | None,
        'statement_to': date | None,
        'closing_employee': float | None,
        'closing_employer': float | None,
        'current_balance': float | None,          # EE + ER (the PF corpus)
        'latest_monthly_employee': float | None,
        'latest_monthly_employer_to_pf': float | None,
    }
    """
    try:
        file_bytes = decrypt_if_needed(file_bytes, password)
    except PdfDecryptError as e:
        raise PFParseError(str(e)) from e

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        full_text = "\n".join(page.extract_text() or "" for page in pdf.pages)

    statement_from = statement_to = None
    period_match = _PERIOD_LINE.search(full_text)
    if period_match:
        statement_from = _parse_date(period_match.group(1))
        statement_to = _parse_date(period_match.group(2))

    contributions: list[PFContribution] = []
    for line in full_text.splitlines():
        m = _CONTRIB_LINE.search(line)
        if not m:
            continue
        contributions.append(PFContribution(
            wage_month=m.group(1).strip(),
            employee=_amount(m.group(2)),
            employer=_amount(m.group(3)),
            pension=_amount(m.group(4)),
        ))

    # Closing balances -> current PF corpus (EE + ER; pension is not PF corpus).
    closing_employee = closing_employer = current_balance = None
    closing_match = _CLOSING_BAL.search(full_text)
    if closing_match:
        closing_employee = _amount(closing_match.group(1))
        closing_employer = _amount(closing_match.group(2))
        current_balance = closing_employee + closing_employer
    combined_match = _COMBINED_BAL.search(full_text)
    if combined_match:
        current_balance = _amount(combined_match.group(1))

    if not contributions and current_balance is None:
        raise PFParseError(
            "Could not find any contribution rows or a closing balance in this "
            "PDF. EPF passbook layouts vary — please enter your EPF details "
            "manually instead."
        )

    # Order oldest-first when the wage months parse; otherwise keep as-found.
    if all(_month_key(c.wage_month) for c in contributions):
        contributions.sort(key=lambda c: _month_key(c.wage_month))

    latest_employee = contributions[-1].employee if contributions else None
    latest_employer = contributions[-1].employer if contributions else None

    return {
        "contributions": contributions,
        "statement_from": statement_from,
        "statement_to": statement_to,
        "closing_employee": closing_employee,
        "closing_employer": closing_employer,
        "current_balance": current_balance,
        "latest_monthly_employee": latest_employee,
        "latest_monthly_employer_to_pf": latest_employer,
    }
