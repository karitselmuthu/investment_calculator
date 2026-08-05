"""Parse PPF passbook/statement PDFs into Transaction rows.

Only transaction rows (date, type, amount) and the statement date range /
reported current balance are selected into the returned data. To run those
regexes the PDF's full page text is loaded into memory transiently, so PII
does pass through RAM while parsing; but name, address and account number are
never written to any output structure, persisted to disk, logged, or
transmitted — they are simply not matched or kept.
"""

import io
import re
from datetime import date, datetime

import pdfplumber

from common.pdf_utils import decrypt_if_needed, PdfDecryptError
from .models import Transaction

_TXN_LINE = re.compile(
    r"(\d{2}-\d{2}-\d{4})\s+(Deposit|Withdrawal|Interest)\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})",
    re.IGNORECASE,
)
_PERIOD_LINE = re.compile(
    r"from\s+(\d{2}-\d{2}-\d{4})\s+to\s+(\d{2}-\d{2}-\d{4})", re.IGNORECASE
)
_CURRENT_VALUE_LINE = re.compile(
    r"current value.*?INR\s*([\d,]+\.\d{2})", re.IGNORECASE | re.DOTALL
)

_KIND_MAP = {"deposit": "deposit", "withdrawal": "withdrawal", "interest": "interest"}


def _parse_date(s: str) -> date:
    return datetime.strptime(s, "%d-%m-%Y").date()


def _parse_amount(s: str) -> float:
    return float(s.replace(",", ""))


class StatementParseError(Exception):
    pass


def parse_statement(file_bytes: bytes, password: str | None = None) -> dict:
    """Returns {
        'transactions': list[Transaction] (oldest first),
        'statement_from': date | None,
        'statement_to': date | None,
        'reported_current_value': float | None,
    }
    """
    try:
        file_bytes = decrypt_if_needed(file_bytes, password)
    except PdfDecryptError as e:
        raise StatementParseError(str(e)) from e

    transactions: list[Transaction] = []
    statement_from = statement_to = None
    reported_value = None

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        full_text = "\n".join(page.extract_text() or "" for page in pdf.pages)

    period_match = _PERIOD_LINE.search(full_text)
    if period_match:
        statement_from = _parse_date(period_match.group(1))
        statement_to = _parse_date(period_match.group(2))

    value_match = _CURRENT_VALUE_LINE.search(full_text)
    if value_match:
        reported_value = _parse_amount(value_match.group(1))

    for line in full_text.splitlines():
        m = _TXN_LINE.search(line)
        if not m:
            continue
        txn_date = _parse_date(m.group(1))
        kind = _KIND_MAP[m.group(2).lower()]
        amount = _parse_amount(m.group(3))
        transactions.append(Transaction(txn_date, kind, amount))

    if not transactions:
        raise StatementParseError(
            "No transaction rows could be found in this PDF. The statement "
            "format may differ from what this parser expects."
        )

    transactions.sort(key=lambda t: t.date)

    return {
        "transactions": transactions,
        "statement_from": statement_from,
        "statement_to": statement_to,
        "reported_current_value": reported_value,
    }
