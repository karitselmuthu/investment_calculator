"""Best-effort parser for APY (Atal Pension Yojana) statement / passbook PDFs.

APY statements come from the NSDL/Protean CRA in a few layouts and are less
standardised than the NPS Tier-I transaction statement. This parser therefore
extracts only what it can reliably find — contribution rows (date + amount),
the statement period, the reported current value, and, where present, the
chosen pension slab. Entry age / pension slab usually have to be confirmed
manually on the page.

Only scheme/financial fields are selected into the returned data. To run
those regexes the PDF's full page text is loaded into memory transiently, so
PII does pass through RAM while parsing; but PRAN, subscriber name, address,
phone, email, bank and nominee details are never written to any output
structure, persisted to disk, logged, or transmitted — they are simply not
matched or kept.
"""

import io
import re
from datetime import date, datetime

import pdfplumber

from common.pdf_utils import decrypt_if_needed, PdfDecryptError
from .models import APYContribution, PENSION_SLABS


class APYParseError(Exception):
    pass


# Contribution rows: a date followed (eventually) by a rupee amount. Accept
# both 12-03-2024 and 12-Mar-2024 date styles.
_DATE = r"(\d{2}[-/](?:\d{2}|[A-Za-z]{3})[-/]\d{4})"
_AMT = r"([\d,]+\.\d{2})"
_CONTRIB_LINE = re.compile(
    _DATE + r".*?(?:contribution|credit|deposit).*?" + _AMT, re.IGNORECASE
)
_PERIOD_LINE = re.compile(
    r"(?:period|from)\s*:?\s*" + _DATE + r"\s*(?:to|-)\s*" + _DATE, re.IGNORECASE
)
_VALUE_LINE = re.compile(
    r"(?:current value|closing balance|total value|corpus)\D*" + _AMT,
    re.IGNORECASE,
)
_PENSION_LINE = re.compile(r"pension\D*(1000|2000|3000|4000|5000)", re.IGNORECASE)


def _parse_date(s: str) -> date:
    s = s.replace("/", "-")
    for fmt in ("%d-%m-%Y", "%d-%b-%Y", "%d-%B-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise APYParseError(f"Unrecognised date format: {s!r}")


def _parse_amount(s: str) -> float:
    return float(s.replace(",", ""))


def parse_apy_statement(file_bytes: bytes, password: str | None = None) -> dict:
    """Returns {
        'contributions': list[APYContribution] (oldest first),
        'statement_from': date | None,
        'statement_to': date | None,
        'reported_current_value': float | None,
        'pension_slab': int | None,
    }
    """
    try:
        file_bytes = decrypt_if_needed(file_bytes, password)
    except PdfDecryptError as e:
        raise APYParseError(str(e)) from e

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        full_text = "\n".join(page.extract_text() or "" for page in pdf.pages)

    statement_from = statement_to = None
    period_match = _PERIOD_LINE.search(full_text)
    if period_match:
        statement_from = _parse_date(period_match.group(1))
        statement_to = _parse_date(period_match.group(2))

    reported_value = None
    value_match = _VALUE_LINE.search(full_text)
    if value_match:
        reported_value = _parse_amount(value_match.group(1))

    pension_slab = None
    pension_match = _PENSION_LINE.search(full_text)
    if pension_match and int(pension_match.group(1)) in PENSION_SLABS:
        pension_slab = int(pension_match.group(1))

    contributions: list[APYContribution] = []
    for line in full_text.splitlines():
        m = _CONTRIB_LINE.search(line)
        if not m:
            continue
        contributions.append(
            APYContribution(_parse_date(m.group(1)), _parse_amount(m.group(2)))
        )

    contributions.sort(key=lambda c: c.date)

    if not contributions and reported_value is None:
        raise APYParseError(
            "Could not find any contribution rows or a current value in this "
            "PDF. APY statement layouts vary — please enter your APY details "
            "manually instead."
        )

    return {
        "contributions": contributions,
        "statement_from": statement_from,
        "statement_to": statement_to,
        "reported_current_value": reported_value,
        "pension_slab": pension_slab,
    }
