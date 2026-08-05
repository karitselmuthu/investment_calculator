"""Phase 0 compatibility harness: does PII redaction break the calculator's parsers?

For each scheme (PPF / APY / NPS) it:
  1. generates a synthetic statement PDF (fake PII + real financial layout),
  2. parses the ORIGINAL with the matching Investment_Calculator parser,
  3. redacts it with PII_Remover_Agent's redact_and_encrypt_pdf (all detectors on),
  4. parses the REDACTED PDF with the same parser,
  5. diffs the two parse results field-by-field.

The key question is whether steps 2 and 4 agree. If they do, redaction is safe for
that scheme. It also confirms the PII was actually masked, and — when a full-detector
run shows damage — re-runs without "Investment Portfolio" to isolate Risk #2.

Run:  .venv/bin/python -m pipeline_harness.harness
"""

import io
import os
import sys
import tempfile

import pdfplumber

# Make both the calculator package and the sibling redactor importable.
_HERE = os.path.dirname(os.path.abspath(__file__))
_CALC_ROOT = os.path.dirname(_HERE)
_PII_ROOT = os.path.join(os.path.dirname(_CALC_ROOT), "PII_Remover_Agent")
sys.path.insert(0, _CALC_ROOT)
sys.path.insert(0, _PII_ROOT)

from redactor import redact_and_encrypt_pdf  # noqa: E402  (sibling app)

from ppf_engine.parser import parse_statement, StatementParseError  # noqa: E402
from apy_engine.parser import parse_apy_statement, APYParseError  # noqa: E402
from nps_engine.parser import parse_nps_statement, NPSParseError  # noqa: E402
from pf_engine.parser import parse_pf_statement, PFParseError  # noqa: E402
from pipeline_harness import synth  # noqa: E402

# Every detector the redactor offers — the most adversarial setting.
ALL_TYPES = [
    "Aadhaar", "PAN", "PRAN / APY", "Mobile", "Credit Card", "IFSC",
    "UPI ID", "GSTIN", "Email", "Bank Account", "Investment Portfolio",
    "Policy Number",
]


def _redact(pdf_bytes: bytes, enabled_types) -> tuple[bytes, dict]:
    """Write bytes to a temp file, redact, return (redacted_bytes, stats)."""
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in.pdf")
        dst = os.path.join(d, "out.pdf")
        with open(src, "wb") as f:
            f.write(pdf_bytes)
        result = redact_and_encrypt_pdf(src, dst, enabled_types)
        with open(dst, "rb") as f:
            return f.read(), result["stats"]


def _text(pdf_bytes: bytes) -> str:
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


# --- Canonicalisers: parser result -> plain comparable dict -----------------
def _canon_ppf(r) -> dict:
    return {
        "txns": [(t.date.isoformat(), t.kind, t.amount) for t in r["transactions"]],
        "from": r["statement_from"].isoformat() if r["statement_from"] else None,
        "to": r["statement_to"].isoformat() if r["statement_to"] else None,
        "value": r["reported_current_value"],
    }


def _canon_apy(r) -> dict:
    return {
        "contribs": [(c.date.isoformat(), c.amount) for c in r["contributions"]],
        "from": r["statement_from"].isoformat() if r["statement_from"] else None,
        "to": r["statement_to"].isoformat() if r["statement_to"] else None,
        "value": r["reported_current_value"], "slab": r["pension_slab"],
    }


def _canon_nps(s) -> dict:
    return {
        "choice": s.scheme_choice_label,
        "holdings": [(h.pfm, h.scheme, h.percentage, h.value, h.units, h.nav) for h in s.holdings],
        "total_value": s.total_value, "total_contribution": s.total_contribution,
        "total_withdrawal": s.total_withdrawal, "notional_gain_loss": s.notional_gain_loss,
        "xirr": s.xirr_percent,
        "changes": [(e.txn_date.isoformat(), e.description) for e in s.change_events],
    }


def _canon_pf(r) -> dict:
    return {
        "contribs": [(c.wage_month, c.employee, c.employer, c.pension) for c in r["contributions"]],
        "closing_employee": r["closing_employee"], "closing_employer": r["closing_employer"],
        "current_balance": r["current_balance"],
        "latest_employee": r["latest_monthly_employee"],
        "latest_employer": r["latest_monthly_employer_to_pf"],
        "from": r["statement_from"].isoformat() if r["statement_from"] else None,
        "to": r["statement_to"].isoformat() if r["statement_to"] else None,
    }


SCHEMES = {
    "PPF": (synth.make_ppf, lambda b: _canon_ppf(parse_statement(b)), StatementParseError),
    "APY": (synth.make_apy, lambda b: _canon_apy(parse_apy_statement(b)), APYParseError),
    "NPS": (synth.make_nps, lambda b: _canon_nps(parse_nps_statement(b)), NPSParseError),
    "PF": (synth.make_pf, lambda b: _canon_pf(parse_pf_statement(b)), PFParseError),
}


def _diff(a: dict, b: dict) -> list[str]:
    """Human-readable field-level differences between two canonical dicts."""
    diffs = []
    for key in a:
        if a[key] != b[key]:
            diffs.append(f"    {key}:\n        original: {a[key]}\n        redacted: {b[key]}")
    return diffs


def run():
    print("=" * 78)
    print("PHASE 0 — redact -> parse compatibility harness (synthetic PII, no real data)")
    print("=" * 78)
    overall_ok = True

    for name, (make, parse_canon, err_cls) in SCHEMES.items():
        print(f"\n### {name}")
        pdf_bytes, expected, pii = make()

        # 1. Parse original (sanity: does our synthetic PDF parse at all?)
        try:
            original = parse_canon(pdf_bytes)
        except err_cls as e:
            print(f"  [SETUP FAIL] original synthetic PDF didn't parse: {e}")
            overall_ok = False
            continue

        sane = all(original.get(k) == expected[k] for k in expected)
        print(f"  original parses: yes  |  matches hand-computed expected: {sane}")
        if not sane:
            for d in _diff(expected, original):
                print("   (orig vs expected)\n" + d)

        # 2. Redact with ALL detectors, then re-parse
        red_bytes, stats = _redact(pdf_bytes, ALL_TYPES)
        fired = {k: v for k, v in stats.items() if v}
        print(f"  redactor fired: {fired or 'nothing'}")

        red_text = _text(red_bytes)
        leaked = [p for p in pii if p in red_text]
        print(f"  PII masked: {len(pii) - len(leaked)}/{len(pii)}"
              + (f"  LEAKED: {leaked}" if leaked else ""))

        try:
            redacted = parse_canon(red_bytes)
        except err_cls as e:
            print(f"  [BREAK] redacted PDF no longer parses: {e}")
            overall_ok = False
            continue

        diffs = _diff(original, redacted)
        if not diffs:
            print("  RESULT: ✅ redacted parse IDENTICAL to original — safe")
        else:
            overall_ok = False
            print("  RESULT: ❌ redaction CHANGED the parsed data:")
            for d in diffs:
                print(d)
            # Isolate Risk #2: was the Investment Portfolio detector the cause?
            without_ip = [t for t in ALL_TYPES if t != "Investment Portfolio"]
            red2, _ = _redact(pdf_bytes, without_ip)
            try:
                redacted2 = parse_canon(red2)
                if not _diff(original, redacted2):
                    print("  → isolated: 'Investment Portfolio' detector is the cause "
                          "(clean without it). Phase 1 target.")
                else:
                    print("  → NOT solely Investment Portfolio; another detector also hits.")
            except err_cls:
                print("  → still breaks even without Investment Portfolio.")

    print("\n" + "=" * 78)
    print("OVERALL:", "✅ all schemes safe" if overall_ok else "❌ at least one scheme needs a Phase 1 fix")
    print("=" * 78)
    return overall_ok


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
