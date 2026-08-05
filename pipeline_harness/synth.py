"""Synthetic (fake-PII) statement PDFs for the Phase 0 compatibility harness.

Each generator builds a one-page, text-based PDF that carries BOTH:
  * realistic *fake* identifiers (name, PAN, Aadhaar, PRAN, account no., mobile,
    email, demat) for the PII_Remover_Agent redactor to mask, and
  * the exact financial/scheme layout the matching Investment_Calculator parser
    expects (Indian-formatted amounts, transaction rows, scheme summaries).

No real personal data is used — Aadhaar numbers are random but Verhoeff-valid so
the redactor's checksum gate accepts them, exactly like its own test generator.
"""

import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# --- Verhoeff check digit (so generated Aadhaar passes the redactor's gate) ---
_MUL = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_PERM = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]
_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def _verhoeff_check(payload: str) -> int:
    checksum = 0
    for i, ch in enumerate(reversed([int(c) for c in payload])):
        checksum = _MUL[checksum][_PERM[(i + 1) % 8][ch]]
    return _INV[checksum]


def valid_aadhaar() -> str:
    """A random-but-Verhoeff-valid 12-digit Aadhaar, formatted 'dddd dddd dddd'."""
    import random
    payload = str(random.randint(2, 9)) + "".join(str(random.randint(0, 9)) for _ in range(10))
    full = payload + str(_verhoeff_check(payload))
    return f"{full[0:4]} {full[4:8]} {full[8:12]}"


def _render(lines: list[str]) -> bytes:
    """Render text lines to a one-page PDF (Courier, fixed leading)."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Courier", 10)
    _, height = A4
    y = height - 50
    for line in lines:
        c.drawString(40, y, line)
        y -= 15
    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------- PPF --------
def make_ppf():
    aadhaar = valid_aadhaar()
    lines = [
        "NATIONAL SAVINGS - PUBLIC PROVIDENT FUND (PPF)",
        "Account Statement for the period from 01-04-2023 to 31-03-2024",
        "Account Holder: RAJESH KUMAR SHARMA",
        f"PAN: ABCDE1234F     Aadhaar: {aadhaar}",
        "PPF Account Number: 123456789012",
        "Mobile: 9876543210   Email: rajesh.sharma@example.com",
        "",
        "Date        Type        Amount        Balance",
        "01-04-2023  Deposit     5,000.00      5,000.00",
        "15-08-2023  Deposit     10,000.00     15,000.00",
        "10-01-2024  Deposit     1,35,100.00   1,50,100.00",
        "31-03-2024  Interest    2,240.00      1,52,340.00",
        "",
        "Current value of account as on 31-03-2024 INR 1,52,340.00",
    ]
    expected = {
        "txns": [
            ("2023-04-01", "deposit", 5000.0),
            ("2023-08-15", "deposit", 10000.0),
            ("2024-01-10", "deposit", 135100.0),
            ("2024-03-31", "interest", 2240.0),
        ],
        "from": "2023-04-01", "to": "2024-03-31", "value": 152340.0,
    }
    pii = ["ABCDE1234F", aadhaar, "123456789012", "9876543210", "rajesh.sharma@example.com"]
    return _render(lines), expected, pii


# ---------------------------------------------------------------- APY --------
def make_apy():
    aadhaar = valid_aadhaar()
    lines = [
        "ATAL PENSION YOJANA (APY) - TRANSACTION STATEMENT",
        "Subscriber: PRIYA MENON",
        "PRAN: 110012345678    PAN: ABCDE1234F",
        f"Aadhaar: {aadhaar}   Mobile: 9876543210",
        "Email: priya.menon@example.com",
        "Savings Account: 5012345678",
        "Statement for the period from 01-04-2023 to 31-03-2024",
        "Pension amount selected: Rs. 3000 per month",
        "",
        "Date        Description       Amount",
        "12-04-2023  Contribution      377.00",
        "12-07-2023  Contribution      377.00",
        "12-10-2023  Contribution      377.00",
        "12-01-2024  Contribution      377.00",
        "",
        "Total value of account: INR 45,250.00",
    ]
    expected = {
        "contribs": [
            ("2023-04-12", 377.0), ("2023-07-12", 377.0),
            ("2023-10-12", 377.0), ("2024-01-12", 377.0),
        ],
        "from": "2023-04-01", "to": "2024-03-31", "value": 45250.0, "slab": 3000,
    }
    pii = ["110012345678", "ABCDE1234F", aadhaar, "9876543210",
           "priya.menon@example.com", "5012345678"]
    return _render(lines), expected, pii


# ---------------------------------------------------------------- NPS --------
def make_nps():
    aadhaar = valid_aadhaar()
    lines = [
        "NPS (NATIONAL PENSION SYSTEM) - TIER I TRANSACTION STATEMENT",
        "Central Recordkeeping Agency: Protean (NSDL) eGov",
        "Subscriber: ARJUN NAIR",
        "PRAN: 110098765432    PAN: ABCDE1234F",
        f"Aadhaar: {aadhaar}   Mobile: 9876543210",
        "Email: arjun.nair@example.com",
        "Demat Account: 1234567890123456",
        "Scheme Choice - Active Choice",
        "",
        "Current Scheme Preference",
        "Scheme 1 SBI PENSION FUND SCHEME E - TIER I 50.00 %",
        "Scheme 2 SBI PENSION FUND SCHEME C - TIER I 30.00 %",
        "Scheme 3 SBI PENSION FUND SCHEME G - TIER I 20.00 %",
        "",
        "Investment Details - Scheme Wise Summary",
        "SBI PENSION FUND SCHEME E TIER I NPSTRUST",
        "75,000.00 2000.0000 37.5000",
        "SBI PENSION FUND SCHEME C TIER I NPSTRUST",
        "45,000.00 1500.0000 30.0000",
        "SBI PENSION FUND SCHEME G TIER I NPSTRUST",
        "30,000.00 1000.0000 30.0000",
        "",
        "Investment Summary",
        "Value Contributions Withdrawal GainLoss Total",
        "1,50,000.00 3 1,20,000.00 0.00 30,000.00 1,50,000.00",
        "Return on Investment (XIRR) 9.85 %",
        "",
        "Transaction / Change Log",
        "12-Jan-2023 Tier-1 Scheme Preference Change",
        "05-Jun-2023 Tier-1 PFM Change to SBI Pension Fund",
    ]
    expected = {
        "choice": "Active Choice",
        "holdings": [
            ("SBI Pension Fund", "E", 50.0, 75000.0, 2000.0, 37.5),
            ("SBI Pension Fund", "C", 30.0, 45000.0, 1500.0, 30.0),
            ("SBI Pension Fund", "G", 20.0, 30000.0, 1000.0, 30.0),
        ],
        "total_value": 150000.0, "total_contribution": 120000.0,
        "total_withdrawal": 0.0, "notional_gain_loss": 30000.0,
        "xirr": 9.85,
        "changes": [
            ("2023-01-12", "Scheme Preference Change"),
            ("2023-06-05", "PFM Change to SBI Pension Fund"),
        ],
    }
    pii = ["110098765432", "ABCDE1234F", aadhaar, "9876543210",
           "arjun.nair@example.com", "1234567890123456"]
    return _render(lines), expected, pii


# ------------------------------------------------------------ PF (EPF) -------
def make_pf():
    aadhaar = valid_aadhaar()
    months = [("Apr-2023", "15-05-2023"), ("May-2023", "15-06-2023"),
              ("Jun-2023", "15-07-2023"), ("Jul-2023", "15-08-2023")]
    lines = [
        "EMPLOYEES' PROVIDENT FUND ORGANISATION - MEMBER PASSBOOK",
        "Provident Fund Account Passbook (EPF)",
        "UAN: 100123456789",
        "Member ID: KDMAL00123450000012345",
        "Establishment: ACME TECH PRIVATE LIMITED",
        "Name: RAVI VERMA",
        f"PAN: ABCDE1234F   Aadhaar: {aadhaar}",
        "Mobile: 9876543210   Email: ravi.verma@example.com",
        "Statement for the period from 01-04-2023 to 31-07-2023",
        "",
        "Wage Month  Date        Type          EE        ER        Pension",
    ]
    for wm, dt in months:
        lines.append(f"{wm}    {dt}  Contribution  1,800.00  550.00    1,250.00")
    lines += [
        "",
        "Closing Balance                       7,200.00  2,200.00  5,000.00",
        "Total Balance (EE+ER): 9,400.00",
    ]
    expected = {
        "latest_employee": 1800.0, "latest_employer": 550.0,
        "closing_employee": 7200.0, "closing_employer": 2200.0,
        "current_balance": 9400.0,
    }
    pii = ["100123456789", "KDMAL00123450000012345", "ABCDE1234F", aadhaar,
           "9876543210", "ravi.verma@example.com"]
    return _render(lines), expected, pii
