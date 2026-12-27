"""Verification suite for the 6-step Engine Upgrade:
  1. Benchmark runner (covered by benchmarks/run_benchmark.py)
  2. Evidence / Provenance PDF verifier (pdf_verified vs unverified vs no_pdf)
  3. Single unit converter (units.py)
  4. Externalized dated SEBI rules (config/sebi_rules.yaml + sebi_rules.py)
  5. Staged JSON artifacts & Gemini-free re-render (pipeline/stages.py + render_stage.py)
  6. Deterministic Python 5-pillar Scorecard (scorecard.py)
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import app.config  # noqa: F401
import pymupdf

from app.calculations import compute_all_metrics
from app.pipeline.render_stage import rerender_from_saved_stage
from app.pipeline.stages import STAGES_ROOT, load_stage, save_stage
from app.provenance import verify_report_evidence
from app.schema import FinancialPeriod, FinancialsSection, IPOReportData, Snapshot
from app.scorecard import compute_deterministic_scorecard
from app.sebi_rules import (
    get_anchor_lockin_days,
    get_anchor_min_qib_pct,
    get_corporate_tax_rate_pct,
    get_min_lots,
    load_sebi_rules,
)
from app.units import detect_unit_from_text, from_crores, to_crores


class ArchitectureV2Tests(unittest.TestCase):
    def test_units_single_source_of_truth(self) -> None:
        self.assertEqual(to_crores(12500.0, "lakhs"), 125.0)
        self.assertEqual(from_crores(125.0, "lakhs"), 12500.0)
        self.assertEqual(to_crores(564.06, "millions"), 56.41)
        self.assertEqual(from_crores(56.41, "millions"), 564.1)
        self.assertEqual(detect_unit_from_text("(Amount in ₹ in mn) (₹ in mn)")[0], "millions")
        self.assertEqual(detect_unit_from_text("(Rs. in lakhs)")[0], "lakhs")
        self.assertEqual(detect_unit_from_text("No unit mentioned")[0], "unknown")

    def test_sebi_rules_yaml_loaded(self) -> None:
        rules = load_sebi_rules()
        self.assertNotEqual(rules.get("version"), "fallback")
        self.assertEqual(get_min_lots("SME"), 2)
        self.assertEqual(get_min_lots("Mainboard"), 1)
        self.assertEqual(get_anchor_min_qib_pct(), 5.0)
        self.assertEqual(get_anchor_lockin_days(), (30, 90))
        self.assertAlmostEqual(get_corporate_tax_rate_pct(), 25.168, places=3)
        self.assertTrue(rules.get("application", {}).get("upcoming_revisions"))

    def test_provenance_verifies_real_pdf_and_flags_unverified(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ipo_prov_") as tmp:
            pdf_p = Path(tmp) / "prov.pdf"
            doc = pymupdf.open()
            p1 = doc.new_page()
            p1.insert_text((45, 60), "CIN: U29100GJ2020PLC123456\nISIN: INE123A01018\n", fontsize=11)
            p2 = doc.new_page()
            p2.insert_text((45, 60), "Restated Statement of Profit and Loss (Rs. in lakhs)\nRevenue: 12,500.00\nPAT: 1,350.00\n", fontsize=11)
            doc.save(str(pdf_p))
            doc.close()

            data = {
                "snapshot": {"cin": "U29100GJ2020PLC123456", "isin": "INE999Z99999"},
                "financials": {"periods": [{"label": "FY26", "revenue_cr": 125.0, "pat_cr": 999.99, "page_ref": "p.2"}]},
            }
            ev, summary = verify_report_evidence(data, str(pdf_p), unit_hint="lakhs")
            by_field = {x["field"]: x for x in ev}
            self.assertTrue(by_field["snapshot.cin"]["verified"])
            self.assertEqual(by_field["snapshot.cin"]["page"], 1)
            self.assertFalse(by_field["snapshot.isin"]["verified"])
            self.assertEqual(by_field["snapshot.isin"]["source"], "unverified")
            self.assertTrue(by_field["FY26.revenue_cr"]["verified"])
            self.assertEqual(by_field["FY26.revenue_cr"]["page"], 2)
            self.assertFalse(by_field["FY26.pat_cr"]["verified"])
            self.assertEqual(summary["verified"], 2)
            self.assertEqual(summary["unverified"], 2)

            # Without PDF -> never falsely verified!
            _, no_pdf_sum = verify_report_evidence(data, None, unit_hint="lakhs")
            self.assertFalse(no_pdf_sum["has_pdf"])
            self.assertEqual(no_pdf_sum["verified"], 0)

    def test_provenance_rejects_loss_sign_flip_note_number_and_wrong_row(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ipo_prov_adv_") as tmp:
            pdf_p = Path(tmp) / "adv.pdf"
            doc = pymupdf.open()
            p1 = doc.new_page()
            p1.insert_text(
                (45, 60),
                "Restated Summary Statement of Profit and Loss (Rs. in crores)\n"
                "Note 1. Corporate information and accounting policies.\n"
                "Revenue from operations 250.00\n"
                "Loss for the year (25.00)\n",
                fontsize=11,
            )
            doc.save(str(pdf_p))
            doc.close()

            bad_claims = {
                "snapshot": {},
                "financials": {
                    "periods": [{
                        "label": "FY26",
                        "page_ref": "p.1",
                        "revenue_cr": 250.0,       # real row match -> MUST verify!
                        "pat_cr": 25.0,            # WRONG sign vs Loss (25.00) -> MUST fail!
                        "ebitda_cr": 1.4,          # near "Note 1." -> MUST fail!
                        "total_assets_cr": 250.0,  # WRONG row (250 is Revenue!) -> MUST fail!
                    }]
                },
            }
            ev, summary = verify_report_evidence(bad_claims, str(pdf_p), unit_hint="crores")
            by_f = {x["field"]: x for x in ev}
            self.assertTrue(by_f["FY26.revenue_cr"]["verified"])
            self.assertFalse(by_f["FY26.pat_cr"]["verified"])
            self.assertFalse(by_f["FY26.ebitda_cr"]["verified"])
            self.assertFalse(by_f["FY26.total_assets_cr"]["verified"])
            self.assertEqual(summary["verified"], 1)
            self.assertEqual(summary["unverified"], 3)

            # Correct negative loss sign (-25.0) MUST verify!
            good_loss = {
                "snapshot": {},
                "financials": {"periods": [{"label": "FY26", "page_ref": "p.1", "pat_cr": -25.0}]},
            }
            ev_ok, _ = verify_report_evidence(good_loss, str(pdf_p), unit_hint="crores")
            self.assertTrue(ev_ok[0]["verified"])

    def test_deterministic_scorecard(self) -> None:
        strong = compute_all_metrics(IPOReportData(
            snapshot=Snapshot(company_name_gu="સ્ટ્રોંગ", company_name_en="Strong Co", qib_pct=50.0, price_band_high=100.0, pre_ipo_shares_cr=10.0),
            financials=FinancialsSection(periods=[
                FinancialPeriod(label="FY26", revenue_cr=200.0, ebitda_cr=44.0, pat_cr=28.0, net_worth_cr=120.0, total_debt_cr=10.0, total_liabilities_cr=30.0, total_assets_cr=150.0, cfo_cr=24.0, da_cr=5.0, finance_cost_cr=1.0, pbt_cr=38.0, tax_cr=10.0),
                FinancialPeriod(label="FY25", revenue_cr=150.0, ebitda_cr=30.0, pat_cr=18.0, net_worth_cr=90.0, total_debt_cr=15.0, total_liabilities_cr=25.0, total_assets_cr=115.0, cfo_cr=16.0, da_cr=4.0, finance_cost_cr=1.5, pbt_cr=24.5, tax_cr=6.5),
                FinancialPeriod(label="FY24", revenue_cr=100.0, ebitda_cr=18.0, pat_cr=10.0, net_worth_cr=70.0, total_debt_cr=20.0, total_liabilities_cr=20.0, total_assets_cr=90.0, cfo_cr=9.0, da_cr=3.0, finance_cost_cr=2.0, pbt_cr=13.0, tax_cr=3.0),
            ]),
        ))
        sc1 = compute_deterministic_scorecard(strong.model_dump(), strong.computed)
        sc2 = compute_deterministic_scorecard(strong.model_dump(), strong.computed)
        self.assertEqual(sc1["items"], sc2["items"])  # 100% reproducible!
        self.assertEqual(sc1["method"], "deterministic_rules_yaml")
        self.assertEqual(len(sc1["items"]), 5)

        weak = compute_all_metrics(IPOReportData(
            snapshot=Snapshot(company_name_gu="વીક", company_name_en="Weak Co", category="SME", qib_pct=1.0),
            financials=FinancialsSection(periods=[
                FinancialPeriod(label="FY26", revenue_cr=80.0, ebitda_cr=2.0, pat_cr=-5.0, cfo_cr=-10.0, net_worth_cr=10.0, total_debt_cr=30.0),
            ]),
        ))
        wsc = compute_deterministic_scorecard(weak.model_dump(), weak.computed)
        by_lbl = {x["label"]: x["score"] for x in wsc["items"]}
        self.assertEqual(by_lbl["એન્કર બુક"], "3.0 / 10")
        strong_bg = float(sc1["items"][0]["score"].split()[0])
        weak_bg = float(wsc["items"][0]["score"].split()[0])
        self.assertGreater(strong_bg, weak_bg)

    def test_stage_save_and_gemini_free_rerender(self) -> None:
        rid = "unittest-stage-tmp"
        try:
            rep = compute_all_metrics(IPOReportData(
                snapshot=Snapshot(company_name_gu="સ્ટેજ", company_name_en="Stage Co"),
                financials=FinancialsSection(periods=[FinancialPeriod(label="FY26", revenue_cr=100.0, pat_cr=10.0)]),
            ))
            save_stage(rid, "calculate", rep.model_dump())
            loaded = load_stage(rid, "calculate")
            self.assertEqual(loaded["snapshot"]["company_name_en"], "Stage Co")
            meta = rerender_from_saved_stage(rid, "stage_co", render_pdf=False)
            html_p = Path(meta["html_path"])
            self.assertTrue(html_p.exists())
            self.assertIn("Stage Co", html_p.read_text(encoding="utf-8"))
            html_p.unlink(missing_ok=True)
        finally:
            tmp_dir = STAGES_ROOT / rid
            if tmp_dir.exists():
                shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
