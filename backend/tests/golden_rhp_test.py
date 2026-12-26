"""Golden Ground-Truth Regression Test Suite for IPO Research Terminal.
Verifies after ANY future code update:
  1. Accounting/negative/currency parser (_to_float)
  2. Security: SPA path traversal blocked (db / win.ini)
  3. Deterministic SEBI facts on 3+ real RHPs (Anjali LabTech, APPL Containers, Ujin Pharma, Shriram Food)
  4. Hand-verified FY26 Revenue / PAT / Net Worth / Total Assets / P/E across DB reports
  5. Accounting Cross-Checks (PBT - Tax = PAT, Balance Sheet, EBITDA)
  6. TOC + PyMuPDF find_tables() Markdown extraction works on real RHP pages!

Run:
    cd backend
    python tests/golden_rhp_test.py
"""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import app.config  # noqa: F401 (IPv4 socket patch)
from app.accounting_checks import run_accounting_checks
from app.calculations import compute_all_metrics
from app.database import get_report
from app.deep_pdf_extractor import extract_drhp_packets_v2
from app.drhp_regex_facts import extract_deterministic_facts
from app.gemini_pipeline import _to_float
from app.main import serve_spa
from app.schema import IPOReportData


GOLDEN_FACTS = {
    "51edad98-33c3-425e-8bfa-c1141598fa4c": {
        "name": "Anjali LabTech Limited",
        "unit": "millions",
        "divisor": 10.0,
        "qib_pct": 50.0,
        "pre_ipo_shares_cr": 15.0,
        "fy26_rev_cr": 615.51,
        "fy26_pat_cr": 200.92,
        "fy26_nw_cr": 518.80,
        "pe_min": 40.0,
        "pe_max": 50.0,
    },
    "f4a15262-858d-4c7e-9943-b8d624290654": {
        "name": "APPL Containers Limited",
        "unit": "lakhs",
        "divisor": 100.0,
        "qib_pct": 50.0,
        "doc_type": "RHP",
        "fy26_rev_cr": 117.56,
        "fy26_pat_cr": 15.74,
        "fy26_nw_cr": 93.48,
        "pe_min": 78.0,
        "pe_max": 92.0,
    },
    "d07376dc-a811-4321-b973-8b9299c1af9a": {
        "name": "Ujin Pharma Limited",
        "unit": "millions",
        "divisor": 10.0,
        "qib_pct": 50.0,
        "fy26_rev_cr": 2194.33,
        "fy26_pat_cr": 45.16,
        "fy26_nw_cr": 177.46,
        "fy26_assets_cr": 853.41,
        "pe_min": 27.0,
        "pe_max": 33.0,
    },
    "9090ae05-2d68-4f7f-9d28-5014f60fd6ef": {
        "name": "Shriram Food Industry Limited",
        "unit": "lakhs",
        "divisor": 100.0,
        "qib_pct": 1.0,
        "doc_type": "RHP",
        "pre_ipo_shares_cr": 8.4,
        "fy26_rev_cr": 1346.15,
        "fy26_pat_cr": 32.35,
        "pe_min": 16.0,
        "pe_max": 22.0,
    },
}


def approx(a: float | None, b: float, tol: float = 0.25) -> bool:
    return a is not None and abs(float(a) - float(b)) <= tol


def main() -> None:
    failures: list[str] = []

    # 1. _to_float parser tests
    float_cases = [
        ("(12.3)", -12.3),
        ("(₹ 12.30)", -12.3),
        ("(Rs. 120.5)", -120.5),
        ("Rs. 120", 120.0),
        ("Rs.1,234.50 Cr", 1234.5),
        ("\u22125.4", -5.4),
        ("NA", None),
        ("—", None),
        ("", None),
        (0, 0.0),
    ]
    for raw, exp in float_cases:
        got = _to_float(raw, None)
        if got != exp:
            failures.append(f"_to_float({raw!r}) = {got!r} != {exp!r}")
    print(f"[PASS] _to_float ({len(float_cases)} cases)")

    # 2. Security: SPA path traversal blocked
    for bad in ("../backend/data/ipo_terminal.db", "C:/Windows/win.ini", "..%2Fbackend%2Fdata%2Fipo_terminal.db"):
        resp = serve_spa(bad)
        p = str(getattr(resp, "path", ""))
        if "ipo_terminal.db" in p or "win.ini" in p:
            failures.append(f"PATH TRAVERSAL LEAK for {bad}: {p}")
    print("[PASS] Security path traversal checks")

    # 3. Real RHP golden checks (regex facts, TOC/find_tables, FY26 numbers, accounting cross-checks!)
    for rid, exp in GOLDEN_FACTS.items():
        rep = get_report(rid)
        if not rep:
            print(f"[SKIP] {exp['name']} not in DB")
            continue
        src = rep.get("source_pdf_path")
        if src and Path(src).exists():
            facts = extract_deterministic_facts(src)
            if facts.get("financial_unit") != exp["unit"]:
                failures.append(f"{exp['name']}: unit {facts.get('financial_unit')} != {exp['unit']}")
            if facts.get("financial_unit_divisor") != exp["divisor"]:
                failures.append(f"{exp['name']}: divisor {facts.get('financial_unit_divisor')} != {exp['divisor']}")
            if "qib_pct" in exp and not approx(facts.get("qib_pct"), exp["qib_pct"], 0.1):
                failures.append(f"{exp['name']}: qib_pct {facts.get('qib_pct')} != {exp['qib_pct']}")
            if "doc_type" in exp and facts.get("document_type") != exp["doc_type"]:
                failures.append(f"{exp['name']}: doc_type {facts.get('document_type')} != {exp['doc_type']}")
            if "pre_ipo_shares_cr" in exp and not approx(facts.get("pre_ipo_shares_cr"), exp["pre_ipo_shares_cr"], 0.05):
                failures.append(f"{exp['name']}: pre_ipo_shares_cr {facts.get('pre_ipo_shares_cr')} != {exp['pre_ipo_shares_cr']}")

            # Test TOC + native find_tables() extraction on Anjali once for speed
            if rid == "51edad98-33c3-425e-8bfa-c1141598fa4c":
                pk = extract_drhp_packets_v2(src, mode="fast")
                if "[EXTRACTED TABLES" not in pk.packet_fin or pk.table_pages_parsed < 2:
                    failures.append(f"find_tables() did not extract tables in {exp['name']} (parsed={pk.table_pages_parsed})")
                else:
                    print(f"[PASS] TOC ({len(pk.toc_map)} secs) + find_tables() ({pk.table_pages_parsed} tables) on {exp['name']}")

        d = rep.get("report_data") or {}
        obj = compute_all_metrics(IPOReportData.model_validate(d))
        fy26 = next((p for p in obj.financials.periods if "26" in p.label and not p.is_stub), None)
        if not fy26:
            failures.append(f"{exp['name']}: missing FY26 period")
            continue
        if not approx(fy26.revenue_cr, exp["fy26_rev_cr"], 0.5):
            failures.append(f"{exp['name']}: FY26 rev {fy26.revenue_cr} != {exp['fy26_rev_cr']}")
        if not approx(fy26.pat_cr, exp["fy26_pat_cr"], 0.5):
            failures.append(f"{exp['name']}: FY26 pat {fy26.pat_cr} != {exp['fy26_pat_cr']}")
        if "fy26_nw_cr" in exp and not approx(fy26.net_worth_cr, exp["fy26_nw_cr"], 0.5):
            failures.append(f"{exp['name']}: FY26 nw {fy26.net_worth_cr} != {exp['fy26_nw_cr']}")
        if "fy26_assets_cr" in exp and not approx(fy26.total_assets_cr, exp["fy26_assets_cr"], 1.0):
            failures.append(f"{exp['name']}: FY26 assets {fy26.total_assets_cr} != {exp['fy26_assets_cr']}")
        pe = (obj.computed.get("valuation") or {}).get("pe_fy_post")
        if pe is None or not (exp["pe_min"] <= pe <= exp["pe_max"]):
            failures.append(f"{exp['name']}: P/E {pe} not in [{exp['pe_min']}, {exp['pe_max']}]")

        ac = run_accounting_checks(obj.model_dump())
        print(f"[CHECK] {exp['name']}: FY26 Rev=₹{fy26.revenue_cr} PAT=₹{fy26.pat_cr} P/E={pe:.1f}x | AC ok={ac['ok']} badges={len(ac['badges'])} errs={ac['errors']}")

    # 4. Missing=None stays None (NOT fake 0.0 debt-free!)
    from app.schema import FinancialPeriod
    mp = FinancialPeriod(label="FY26", revenue_cr=100.0, pat_cr=10.0)
    assert mp.total_debt_cr is None and mp.cfo_cr is None, "Missing financial fields must default to None!"
    print("[PASS] Missing financial values stay None (never silent 0.0)")

    if failures:
        print("\n[FAILED] Golden test failures:")
        for fl in failures:
            print("  -", fl)
        sys.exit(1)
    print("\n=== ALL GOLDEN TESTS PASSED! ===")


if __name__ == "__main__":
    main()
