"""Parse Protean/NSDL NPS Tier I CRA "Transaction Statement" PDFs.

Only scheme/financial data is selected into the returned data: PFM name,
scheme (E/C/G/A), allocation percentages, NAV, units, value, XIRR, and the
regulatory/subscriber change log. To run those regexes the PDF's full page
text is loaded into memory transiently, so PII does pass through RAM while
parsing; but PRAN, subscriber name, address, phone, email, nominee names and
employer/CBO-CHO details are never written to any output structure, persisted
to disk, logged, or transmitted — they are simply not matched or kept.
"""

import io
import re
from datetime import date, datetime

import pdfplumber

from common.pdf_utils import decrypt_if_needed, PdfDecryptError
from .models import Holding, ChangeEvent, NPSStatement
from .pfm_registry import find_pfm

_SCHEME_PREF_LINE = re.compile(
    r"Scheme\s+\d+\s+(.+?SCHEME\s*[ECGA][^0-9%]*)(\d+\.\d{2})\s*%", re.IGNORECASE
)
_SCHEME_CHOICE_LINE = re.compile(r"Scheme Choice\s*-\s*(.+)")
_SCHEME_LETTER = re.compile(r"SCHEME\s*([ECGA])\b", re.IGNORECASE)
_XIRR_LINE = re.compile(r"Return on\s*Investment\s*\(XIRR\)\s*([\d.]+)\s*%", re.IGNORECASE)
_CUR = r"(?:₹|Rs\.?)?\s*"
_SUMMARY_ROW = re.compile(
    _CUR + r"([\d,]+\.\d{2})\s+(\d+)\s+" + _CUR + r"([\d,]+\.\d{2})\s+" + _CUR + r"([\d,]+\.\d{2})\s+"
    + _CUR + r"([\d,]+\.\d{2})\s+" + _CUR + r"([\d,]+\.\d{2})"
)
_SCHEME_WISE_NUMS = re.compile(r"^([\d,]+\.\d{2})\s+([\d,]+\.\d{4})\s+([\d,]+\.\d{4})$")
_CHANGE_LINE = re.compile(r"(\d{2}-[A-Za-z]{3}-\d{4})\s+Tier-1\s+(.+)")


class NPSParseError(Exception):
    pass


def _amt(s: str) -> float:
    return float(s.replace(",", ""))


def _find_pfm(text: str) -> str:
    return find_pfm(text) or "Unknown PFM"


def _parse_dmy(s: str) -> date:
    return datetime.strptime(s.strip(), "%d-%b-%Y").date()


def parse_nps_statement(file_bytes: bytes, password: str | None = None) -> NPSStatement:
    try:
        file_bytes = decrypt_if_needed(file_bytes, password)
    except PdfDecryptError as e:
        raise NPSParseError(str(e)) from e

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        full_text = "\n".join(page.extract_text() or "" for page in pdf.pages)

    return parse_nps_text(full_text)


def parse_nps_text(full_text: str) -> NPSStatement:
    choice_match = _SCHEME_CHOICE_LINE.search(full_text)
    scheme_choice_label = choice_match.group(1).strip() if choice_match else "Unknown"

    # --- Current Scheme Preference (allocation %) ---
    pref_holdings: dict[str, tuple[str, float]] = {}
    for m in _SCHEME_PREF_LINE.finditer(full_text):
        blob, pct_str = m.group(1), m.group(2)
        letter_match = _SCHEME_LETTER.search(blob)
        if not letter_match:
            continue
        scheme_letter = letter_match.group(1).upper()
        pfm = _find_pfm(blob)
        pref_holdings[scheme_letter] = (pfm, float(pct_str))

    if not pref_holdings:
        raise NPSParseError(
            "Could not find the 'Current Scheme Preference' section in this PDF. "
            "The statement format may differ from what this parser expects."
        )

    # --- Investment Details - Scheme Wise Summary (value / units / NAV) ---
    lines = full_text.splitlines()
    holdings: list[Holding] = []
    context_buffer = ""
    for line in lines:
        num_match = _SCHEME_WISE_NUMS.match(line.strip())
        if num_match:
            letter_match = _SCHEME_LETTER.search(context_buffer)
            if letter_match:
                scheme_letter = letter_match.group(1).upper()
                pfm = _find_pfm(context_buffer)
                if scheme_letter in pref_holdings:
                    pfm = pref_holdings[scheme_letter][0]
                    pct = pref_holdings[scheme_letter][1]
                else:
                    pct = 0.0
                holdings.append(Holding(
                    pfm=pfm,
                    scheme=scheme_letter,
                    percentage=pct,
                    value=_amt(num_match.group(1)),
                    units=_amt(num_match.group(2)),
                    nav=_amt(num_match.group(3)),
                ))
            context_buffer = ""
        else:
            if "NPSTRUST" in line.upper() or "SCHEME" in line.upper():
                context_buffer += " " + line

    if not holdings:
        raise NPSParseError(
            "Could not find the 'Investment Details - Scheme Wise Summary' section. "
            "The statement format may differ from what this parser expects."
        )

    # --- Investment Summary (value, contributions, withdrawal, gain/loss, XIRR) ---
    xirr_match = _XIRR_LINE.search(full_text)
    xirr = float(xirr_match.group(1)) if xirr_match else None

    total_value = total_contribution = total_withdrawal = notional_gain_loss = 0.0
    summary_match = _SUMMARY_ROW.search(full_text)
    if summary_match:
        total_value = _amt(summary_match.group(1))
        total_contribution = _amt(summary_match.group(3))
        total_withdrawal = _amt(summary_match.group(4))
        notional_gain_loss = _amt(summary_match.group(5))
    else:
        total_value = sum(h.value for h in holdings)

    # --- Change log ---
    change_events = [
        ChangeEvent(txn_date=_parse_dmy(m.group(1)), description=m.group(2).strip())
        for m in _CHANGE_LINE.finditer(full_text)
    ]

    return NPSStatement(
        scheme_choice_label=scheme_choice_label,
        holdings=holdings,
        total_value=total_value,
        total_contribution=total_contribution,
        total_withdrawal=total_withdrawal,
        notional_gain_loss=notional_gain_loss,
        xirr_percent=xirr,
        change_events=change_events,
    )
