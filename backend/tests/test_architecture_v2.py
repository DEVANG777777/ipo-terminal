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
            p2.insert_text((45, 60), "Restated Statement of Profit and Loss (Rs. in lakhs)\nParticulars   FY26   FY25\nRevenue: 12,500.00   9,000.00\nPAT: 1,350.00   900.00\n", fontsize=11)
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
                "Particulars   FY26   FY25\n"
                "Revenue from operations 250.00 180.00\n"
                "Loss for the year (25.00) 12.00\n",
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

    def test_provenance_rejects_wrong_year_column_in_bordered_and_text_tables(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ipo_prov_col_") as tmp:
            # 1) Bordered table (PyMuPDF find_tables path!)
            pdf_tbl = Path(tmp) / "col_tbl.pdf"
            doc = pymupdf.open()
            pg = doc.new_page(width=595, height=842)
            pg.insert_text((45, 45), "Restated Statement of Profit and Loss (Rs. in crores)", fontsize=11)
            rows = [
                ["Particulars", "FY26", "FY25"],
                ["Revenue from operations", "250.00", "180.00"],
                ["Loss for the year", "(25.00)", "12.00"],
            ]
            x_cols = [45, 295, 415, 535]
            for r_i, row in enumerate(rows):
                y = 70 + r_i * 28
                for c_i, cell in enumerate(row):
                    pg.draw_rect(pymupdf.Rect(x_cols[c_i], y, x_cols[c_i + 1], y + 28), color=(0, 0, 0), width=0.6)
                    pg.insert_text((x_cols[c_i] + 6, y + 18), cell, fontsize=10)
            doc.save(str(pdf_tbl))
            doc.close()

            wrong_yr = {"snapshot": {}, "financials": {"periods": [{"label": "FY26", "page_ref": "p.1", "revenue_cr": 180.0, "pat_cr": 12.0}]}}
            ev_w, _ = verify_report_evidence(wrong_yr, str(pdf_tbl), unit_hint="crores")
            self.assertFalse(ev_w[0]["verified"], "FY25 revenue 180.0 must NOT verify as FY26!")
            self.assertFalse(ev_w[1]["verified"], "FY25 profit 12.0 must NOT verify as FY26!")

            right_yr = {"snapshot": {}, "financials": {"periods": [{"label": "FY26", "page_ref": "p.1", "revenue_cr": 250.0, "pat_cr": -25.0}]}}
            ev_r, _ = verify_report_evidence(right_yr, str(pdf_tbl), unit_hint="crores")
            self.assertTrue(ev_r[0]["verified"])
            self.assertTrue(ev_r[1]["verified"])

            # 2) Borderless text table (fallback path!)
            pdf_txt = Path(tmp) / "col_txt.pdf"
            d2 = pymupdf.open()
            p2 = d2.new_page()
            p2.insert_text((45, 60), "Particulars   FY26   FY25\nRevenue from operations 250.00 180.00\n", fontsize=11)
            d2.save(str(pdf_txt))
            d2.close()
            ev_tw, _ = verify_report_evidence({"snapshot": {}, "financials": {"periods": [{"label": "FY26", "page_ref": "p.1", "revenue_cr": 180.0}]}}, str(pdf_txt), unit_hint="crores")
            self.assertFalse(ev_tw[0]["verified"])
            ev_tr, _ = verify_report_evidence({"snapshot": {}, "financials": {"periods": [{"label": "FY26", "page_ref": "p.1", "revenue_cr": 250.0}]}}, str(pdf_txt), unit_hint="crores")
            self.assertTrue(ev_tr[0]["verified"])

            # 3) No FY header -> column indeterminate -> MUST be unverified!
            pdf_nohdr = Path(tmp) / "no_hdr.pdf"
            d3 = pymupdf.open()
            p3 = d3.new_page()
            p3.insert_text((45, 60), "Revenue from operations 250.00 180.00\n", fontsize=11)
            d3.save(str(pdf_nohdr))
            d3.close()
            ev_nh, _ = verify_report_evidence({"snapshot": {}, "financials": {"periods": [{"label": "FY26", "page_ref": "p.1", "revenue_cr": 250.0}]}}, str(pdf_nohdr), unit_hint="crores")
            self.assertFalse(ev_nh[0]["verified"])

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

    def test_real_rhp_provenance_and_math_regressions(self) -> None:
        from app.accounting_checks import run_accounting_checks
        from app.provenance import _header_matches_period
        from app.seed_oswal import get_oswal_seed_data

        # 1. Indian FY stub alignment: Sep 30, 2026 == H1 FY27!
        self.assertTrue(_header_matches_period("As at September 30, 2026", "H1 FY27"))
        self.assertTrue(_header_matches_period("June 30, 2026", "Q1 FY27"))

        # 2. PAT with parens + page > 280 without page_ref + multi-table text page + derived EBITDA
        with tempfile.TemporaryDirectory(prefix="ipo_prov_v3_") as tmp:
            pdf_big = Path(tmp) / "big.pdf"
            doc = pymupdf.open()
            for i in range(295):
                doc.new_page().insert_text((45, 50), f"Page {i+1}")
            pg = doc[290]
            pg.insert_text(
                (45, 60),
                "Restated Statement of Profit and Loss (Rs. in lakhs)\n"
                "Summary Cash Flow  FY26  FY25\n"
                "Operating cash flow  500.00  400.00\n"
                "Particulars  FY26  FY25  FY24\n"
                "Revenue from operations  134,614.73  135,944.79  66,604.88\n"
                "XI. Profit (after tax) for the Year  3,235.11  4,276.11  1,447.87\n",
                fontsize=10,
            )
            doc.save(str(pdf_big))
            doc.close()
            ev, summ = verify_report_evidence(
                {
                    "snapshot": {},
                    "financials": {
                        "periods": [{
                            "label": "FY26",
                            "is_stub": False,
                            "revenue_cr": 1346.15,
                            "pat_cr": 32.35,
                            "ebitda_cr": 57.18,
                            "pbt_cr": 42.10,
                            "other_income_cr": 0.0,
                            "finance_cost_cr": 12.02,
                            "da_cr": 3.05,
                        }]
                    },
                },
                str(pdf_big),
                unit_hint="lakhs",
            )
            by_f = {x["field"]: x for x in ev}
            self.assertTrue(by_f["FY26.revenue_cr"]["verified"])
            self.assertTrue(by_f["FY26.pat_cr"]["verified"])
            self.assertEqual(by_f["FY26.ebitda_cr"]["source"], "derived_from_pnl")
            self.assertEqual(summ["verified"], 2)
            self.assertEqual(summ["derived"], 1)
            self.assertEqual(summ["unverified"], 0)

        # 3. Fixed-share low_mcap_cr, zero tax rate, pre_sum > 105%, residual GCP, zero CAGR H2H, Valuation NA
        d = get_oswal_seed_data()
        d["verdict"]["tax_rate_pct"] = 0.0
        d["snapshot"]["fresh_shares_cr"] = 2.8302
        d["business"]["shareholding"] = {"promoter_pre_pct": 95.0, "pg_pre_pct": 0.0, "public_pre_pct": 12.0}
        d["business"]["objects"] = [
            {"title": "Debt Repayment", "amount_cr": 70.0, "share_pct": 100.0},
            {"title": "General Corporate Purposes", "amount_cr": 0.0, "share_pct": 0.0},
        ]
        d["snapshot"]["fresh_issue_cr"] = 120.84
        d["peers"]["head_to_head"] = None
        for p in d["financials"]["periods"]:
            if not p["is_stub"]:
                p["revenue_cr"] = 500.0
                p["pat_cr"] = 50.0
        o = compute_all_metrics(IPOReportData.model_validate(d))
        self.assertEqual(o.computed["debt_saving"]["tax_rate_pct"], 0.0)
        self.assertAlmostEqual(o.computed["ipo"]["low_mcap_cr"], round((18.90 + 2.8302) * 100.0, 2), places=1)
        self.assertLessEqual(o.business.shareholding.promoter_pre_pct + o.business.shareholding.public_pre_pct, 100.01)
        self.assertAlmostEqual(o.business.objects[1].amount_cr or 0.0, 50.84, places=2)
        self.assertIn("0.0% / 0.0%", o.peers.head_to_head.oswal_lines[1])

        # 4. Valuation scorecard stays NA when P/E is missing even if OFS=0%
        d_nope = get_oswal_seed_data()
        d_nope["snapshot"]["price_band_low"] = None
        d_nope["snapshot"]["price_band_high"] = None
        d_nope["snapshot"]["ofs_shares_cr"] = 0.0
        d_nope["snapshot"]["ofs_amount_cr"] = 0.0
        o_nope = compute_all_metrics(IPOReportData.model_validate(d_nope))
        val_sc = next(x for x in o_nope.computed["scorecard"]["items"] if x["label"] == "વેલ્યુએશન")
        self.assertEqual(val_sc["score"], "NA")

        # 5. Accounting check accepts total_liabilities_cr == 0.0
        ac0 = run_accounting_checks({"financials": {"periods": [{"label": "FY26", "net_worth_cr": 100.0, "total_liabilities_cr": 0.0, "total_assets_cr": 100.0, "pbt_cr": 20.0, "tax_cr": 5.0, "pat_cr": 15.0}]}})
        self.assertEqual(ac0["status"], "ok")


if __name__ == "__main__":
    unittest.main(verbosity=2)
