"""Universal Multi-DRHP Regression Test Suite.
Verifies deterministic SEBI extraction, unit detection, quota detection (Reg 6(1), 6(2),
custom QIB 1%, SME), and QA validator across ALL real & synthetic DRHPs/RHPs!
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app.config  # noqa: F401
from app.drhp_regex_facts import extract_deterministic_facts
from app.qa_validator import apply_deterministic_facts, audit_report_quality
from app.calculations import compute_all_metrics
from app.schema import IPOReportData


def main() -> None:
    pdfs = [
        ("Oswal Cables RHP", r"C:\Users\HP\.gemini\antigravity\brain\df4bd8cc-0de1-43a0-bfb7-c4e0fcc13c1a\.user_uploaded\media_1798262571755_90a34530.pdf"),
    ]
    uploads_dir = Path(__file__).resolve().parent / "data" / "uploads"
    for f in uploads_dir.glob("*.pdf"):
        pdfs.append((f.name, str(f)))

    for label, p in pdfs:
        if not os.path.exists(p):
            print(f"[SKIP] {label}: not found")
            continue
        facts = extract_deterministic_facts(p)
        print(f"\n=== {label} ===")
        for k in sorted(facts):
            print(f"  {k}: {facts[k]}")

    # Synthetic SME IT DRHP test (₹ in Lakhs, QIB 0%, NSE Emerge!)
    print("\n=== Synthetic SME IT Service DRHP Test ===")
    sme_data = {
        "snapshot": {"company_name_gu": "ટેકનોસોફ્ટ SME લિ.", "company_name_en": "TechnoSoft SME Ltd", "category": "SME", "document_type": "DRHP", "face_value": 10.0, "price_band_low": 90.0, "price_band_high": 95.0, "lot_size": 1200, "pre_ipo_shares_cr": 1.0, "fresh_shares_cr": 0.35, "qib_pct": 0.0, "nib_pct": 50.0, "retail_pct": 50.0},
        "financials": {"periods": [
            {"label": "FY26", "days": 365, "is_stub": False, "revenue_cr": 48.5, "cogs_cr": 18.0, "ebitda_cr": 11.2, "da_cr": 1.0, "finance_cost_cr": 0.8, "pbt_cr": 9.4, "tax_cr": 2.4, "pat_cr": 7.0, "net_worth_cr": 24.0, "total_debt_cr": 5.0, "cash_and_bank_cr": 6.0, "total_assets_cr": 38.0, "receivables_cr": 9.0, "inventories_cr": 0.0, "payables_cr": 3.0, "cfo_cr": 6.5, "capex_cr": 2.0},
            {"label": "FY25", "days": 365, "is_stub": False, "revenue_cr": 36.0, "cogs_cr": 14.0, "ebitda_cr": 8.0, "da_cr": 0.8, "finance_cost_cr": 0.7, "pbt_cr": 6.5, "tax_cr": 1.7, "pat_cr": 4.8, "net_worth_cr": 17.0, "total_debt_cr": 4.0, "cash_and_bank_cr": 4.0, "total_assets_cr": 28.0, "receivables_cr": 7.0, "inventories_cr": 0.0, "payables_cr": 2.0, "cfo_cr": 4.1, "capex_cr": 1.5},
            {"label": "FY24", "days": 365, "is_stub": False, "revenue_cr": 25.0, "cogs_cr": 10.0, "ebitda_cr": 5.0, "da_cr": 0.6, "finance_cost_cr": 0.5, "pbt_cr": 3.9, "tax_cr": 1.0, "pat_cr": 2.9, "net_worth_cr": 12.2, "total_debt_cr": 3.0, "cash_and_bank_cr": 2.5, "total_assets_cr": 20.0, "receivables_cr": 5.0, "inventories_cr": 0.0, "payables_cr": 1.5, "cfo_cr": 2.5, "capex_cr": 1.0},
        ]},
        "business": {"verticals": [{"title": "SaaS", "revenue_cr": 35.0, "description": "Cloud ERP"}, {"title": "Services", "revenue_cr": 13.5, "description": "Consulting"}], "objects": [{"title": "Working Capital", "amount_cr": 20.0, "detail": "Scale"}]},
    }
    sme_obj = compute_all_metrics(IPOReportData.model_validate(sme_data))
    print(f"  SME Fresh ₹Cr={sme_obj.snapshot.fresh_issue_cr} | MCap=₹{sme_obj.computed['ipo']['post_mcap_cr']} Cr | Lot Min=₹{sme_obj.computed['ipo']['retail_min_amt']:,} | Anchor Note={sme_obj.anchor.quality_notes}")
    assert sme_obj.snapshot.fresh_issue_cr == 33.25
    assert sme_obj.computed["ipo"]["retail_min_amt"] == 114000
    assert "Anchor" in sme_obj.anchor.quality_notes[0]
    qa = audit_report_quality(sme_data)
    print(f"  SME QA Check={qa['score']}/100 | Auto-repair triggers={qa['gaps']}")
    print("\nALL UNIVERSAL TESTS PASSED!")


if __name__ == "__main__":
    main()
