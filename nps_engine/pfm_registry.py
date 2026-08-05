"""Single source of truth for Pension Fund Manager canonical names.

Used by both the statement parser (matching squashed PDF text) and the
market-data fetcher (matching npsnav.in's scheme names), so a PFM parsed
from a statement always matches the same key used to look up its market
data. Keep this as the only place PFM name variants are listed.
"""

PFM_KEYWORDS = {
    "SBI": "SBI Pension Fund",
    "LIC": "LIC Pension Fund",
    "UTI": "UTI Retirement Solutions",
    "HDFC": "HDFC Pension Fund",
    "ICICI": "ICICI Prudential Pension Fund",
    "KOTAK": "Kotak Mahindra Pension Fund",
    "ADITYA BIRLA": "Aditya Birla Sun Life Pension",
    "BIRLA": "Aditya Birla Sun Life Pension",
    "TATA": "Tata Pension Management",
    "MAX LIFE": "Max Life Pension Fund",
    "MAXLIFE": "Max Life Pension Fund",
    "AXIS": "Axis Pension Fund",
    "DSP": "DSP Pension Fund",
}


def find_pfm(text: str) -> str | None:
    upper = text.upper().replace(" ", "")
    for keyword, canonical in PFM_KEYWORDS.items():
        if keyword.replace(" ", "") in upper:
            return canonical
    return None
