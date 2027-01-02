"""Offline fixture tests for ALL live internet parsers + FastAPI manual input validation.
Verifies:
  1. Groww (__NEXT_DATA__ list/dict subscriptionRates, listing, timeline, broken HTML)
  2. IPOWatch (header-matched GMP, rejects date-corrupted cells, changed headers)
  3. IPOMaster (<title> GMP, Estimated Listing, no-anchor flag, broken HTML)
  4. Transique Anchor Book (MF / LIC Insurance / FPI VCC / AIF / Corp, changed table)
  5. Screener.in (_parse_screener_full, _hit_matches_query, broken HTML)
  6. POST /api/reports/analyze validation (non-PDF, bad model, <=0 / non-numeric / reversed price band, <=0 / fractional / non-numeric lot size)

Run:
    cd backend
    python tests/test_parsers_and_api.py
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import app.config  # noqa: F401 (IPv4 socket patch)
from fastapi.testclient import TestClient

from app.config import UPLOADS_DIR
from app.live_ipo_fetcher import fetch_groww_ipo, fetch_ipowatch_gmp
from app.live_peers import _hit_matches_query, _parse_screener_full
from app.live_web_enricher import classify_anchor_investor, fetch_ipomaster_gmp, fetch_transique_anchor_book
from app.main import app


def _mock_client(text: str, status_code: int = 200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    client = MagicMock()
    client.get.return_value = resp
    cm = MagicMock()
    cm.__enter__.return_value = client
    cm.__exit__.return_value = False
    return cm


class LiveParserFixtureTests(unittest.TestCase):
    def test_groww_valid_next_data_and_broken_html(self) -> None:
        payload = {
            "props": {
                "pageProps": {
                    "ipoData": {
                        "companyName": "Acme Widgets Limited",
                        "symbol": "ACME",
                        "isSme": False,
                        "minPrice": 100,
                        "maxPrice": 106,
                        "lotSize": 141,
                        "issueSize": 4350000000,
                        "faceValue": 5,
                        "isin": "INE123A01018",
                        "registrar": "MUFG Intime",
                        "startDate": "2026-12-28",
                        "endDate": "2026-12-30",
                        "allotmentDate": "2026-12-31",
                        "listingDate": "2027-01-02",
                        "subscriptionRates": [
                            {"category": "QIB", "subscriptionRate": 12.5},
                            {"category": "RETAIL", "subscriptionRate": 3.4},
                        ],
                        "listing": {"listingPrice": 127.2, "listedOn": ["NSE", "BSE"]},
                        "peerList": [{"name": "Peer One Ltd"}],
                    }
                }
            }
        }
        html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></html>'
        with patch("app.live_ipo_fetcher.httpx.Client", return_value=_mock_client(html)):
            res = fetch_groww_ipo("Acme Widgets Limited")
        self.assertEqual(res["price_band_low"], 100.0)
        self.assertEqual(res["price_band_high"], 106.0)
        self.assertEqual(res["lot_size"], 141)
        self.assertEqual(res["total_issue_cr"], 435.0)
        self.assertEqual(res["allotment_date_iso"], "2026-12-31")
        self.assertEqual(len(res["timeline"]), 4)
        self.assertIn("QIB: 12.50x", res["subscription_status_gu"])
        self.assertIn("+20.0%", res["subscription_status_gu"])

        # Changed/broken layout must fail softly returning {}
        with patch("app.live_ipo_fetcher.httpx.Client", return_value=_mock_client("<html><body>Layout changed</body></html>")):
            self.assertEqual(fetch_groww_ipo("Acme Widgets Limited"), {})

    def test_ipowatch_valid_rejects_dates_and_changed_headers(self) -> None:
        valid_html = """
        <table>
          <tr><th>IPO Name</th><th>Price</th><th>GMP</th><th>Est Gain</th></tr>
          <tr><td>Acme Widgets IPO</td><td>₹106</td><td>₹18</td><td>16.98%</td></tr>
        </table>
        """
        with patch("app.live_ipo_fetcher.httpx.Client", return_value=_mock_client(valid_html)):
            res = fetch_ipowatch_gmp("Acme Widgets Limited")
        self.assertEqual(res.get("gmp_value"), 18.0)

        date_corrupt_html = """
        <table>
          <tr><th>IPO Name</th><th>Price</th><th>GMP</th><th>Est Gain</th></tr>
          <tr><td>Acme Widgets IPO</td><td>₹106</td><td>28 Dec 2026</td><td>NA</td></tr>
        </table>
        """
        with patch("app.live_ipo_fetcher.httpx.Client", return_value=_mock_client(date_corrupt_html)):
            self.assertEqual(fetch_ipowatch_gmp("Acme Widgets Limited"), {})

        changed_hdr_html = """
        <table>
          <tr><th>Company</th><th>Offer</th><th>Premium</th></tr>
          <tr><td>Acme Widgets IPO</td><td>₹106</td><td>₹18</td></tr>
        </table>
        """
        with patch("app.live_ipo_fetcher.httpx.Client", return_value=_mock_client(changed_hdr_html)):
            self.assertEqual(fetch_ipowatch_gmp("Acme Widgets Limited"), {})

    def test_ipomaster_valid_no_anchor_and_broken_title(self) -> None:
        ok_html = """
        <html><head><title>Acme Widgets IPO GMP Today: ₹18 (+16.98%) - IPOMaster</title></head>
        <body>Estimated Listing Price: ₹124. Note: QIB 1% No anchor round applicable.</body></html>
        """
        with patch("app.live_web_enricher.httpx.Client", return_value=_mock_client(ok_html)):
            res = fetch_ipomaster_gmp("Acme Widgets Limited")
        self.assertEqual(res["gmp_value"], 18.0)
        self.assertIn("Est. ₹124", res["gmp_text"])
        self.assertTrue(res.get("no_anchor_confirmed"))

        bad_html = "<html><head><title>Acme Widgets IPO Details</title></head><body>Changed</body></html>"
        with patch("app.live_web_enricher.httpx.Client", return_value=_mock_client(bad_html)):
            self.assertEqual(fetch_ipomaster_gmp("Acme Widgets Limited"), {})

    def test_transique_anchor_classification_and_changed_table(self) -> None:
        self.assertEqual(classify_anchor_investor("SBI Mutual Fund - Small Cap Fund"), "Domestic MF")
        self.assertEqual(classify_anchor_investor("LIC of India"), "Insurance / Pension")
        self.assertEqual(classify_anchor_investor("Abu Dhabi Investment Authority"), "FPI")
        self.assertEqual(classify_anchor_investor("Malabar India Fund AIF"), "Domestic AIF")

        tbl_html = """
        <html><body>
        <p>Anchor bidding 24 Dec 2026</p>
        <table>
          <tr><th>Anchor Investor Name</th><th>Shares Allotted</th><th>% of Portion</th><th>Amount (₹ Crore)</th></tr>
          <tr><td>LIC of India</td><td>500,000</td><td>50.0%</td><td>5.00</td></tr>
          <tr><td>Alpha Global VCC</td><td>500,000</td><td>50.0%</td><td>5.00</td></tr>
          <tr><td>Total</td><td>1,000,000</td><td>100.0%</td><td>10.00</td></tr>
        </table>
        </body></html>
        """
        with patch("app.live_web_enricher.httpx.Client", return_value=_mock_client(tbl_html)):
            res = fetch_transique_anchor_book("Acme Widgets Limited", price_band_high=100.0)
        self.assertEqual(res["investor_count"], 2)
        self.assertEqual(res["total_shares"], 1000000)
        self.assertEqual(res["total_amount_cr"], 10.0)
        cats = {inv["name"]: inv["category"] for inv in res["investors"]}
        self.assertEqual(cats["LIC of India"], "Insurance / Pension")
        self.assertEqual(cats["Alpha Global VCC"], "FPI")

        broken_tbl = "<table><tr><th>Fund</th><th>Units</th></tr><tr><td>X</td><td>10</td></tr></table>"
        with patch("app.live_web_enricher.httpx.Client", return_value=_mock_client(broken_tbl)):
            self.assertEqual(fetch_transique_anchor_book("Acme Widgets Limited"), {})

    def test_screener_full_parse_and_hit_matching(self) -> None:
        self.assertTrue(_hit_matches_query("Chaman Lal Setia Exports Limited", "Chamanlal Setia"))
        self.assertFalse(_hit_matches_query("Acme Foods Limited", "L T Foods Limited"))

        sc_html = """
        <html><body>
          <ul id="top-ratios">
            <li><span class="name">Market Cap</span><span class="number">2,500</span></li>
            <li><span class="name">Current Price</span><span class="number">500</span></li>
            <li><span class="name">Stock P/E</span><span class="number">25.0</span></li>
            <li><span class="name">Book Value</span><span class="number">100</span></li>
            <li><span class="name">ROCE</span><span class="number">18.5</span></li>
            <li><span class="name">ROE</span><span class="number">15.2</span></li>
          </ul>
          <table><th>Compounded Sales Growth</th><tr><td>3 Years:</td><td>22%</td></tr></table>
          <table><th>Compounded Profit Growth</th><tr><td>3 Years:</td><td>30%</td></tr></table>
          <section id="profit-loss">
            <table>
              <tr><td class="text">Sales +</td><td>1,000</td></tr>
              <tr><td class="text">Operating Profit</td><td>200</td></tr>
              <tr><td class="text">OPM %</td><td>20%</td></tr>
              <tr><td class="text">Net Profit +</td><td>100</td></tr>
            </table>
          </section>
          <section id="balance-sheet">
            <table>
              <tr><td class="text">Equity Capital</td><td>50</td></tr>
              <tr><td class="text">Reserves</td><td>450</td></tr>
              <tr><td class="text">Borrowings +</td><td>100</td></tr>
            </table>
          </section>
        </body></html>
        """
        parsed = _parse_screener_full(sc_html)
        self.assertEqual(parsed["mcap_cr"], 2500.0)
        self.assertEqual(parsed["pe"], 25.0)
        self.assertEqual(parsed["pb"], 5.0)
        self.assertEqual(parsed["sales_cagr_3y"], 22.0)
        self.assertEqual(parsed["pat_cagr_3y"], 30.0)
        self.assertEqual(parsed["de_ratio"], 0.2)
        self.assertEqual(parsed["ev_ebitda"], 13.0)
        self.assertEqual(_parse_screener_full("<html>broken</html>"), {})

        # Real 2027 Screener expandable row button markup with &nbsp; + <span class="blue-icon">+</span>
        sc_btn_html = sc_html.replace(
            '<td class="text">Borrowings +</td>',
            '<td><button onclick="showSchedule(\'Borrowings\')">Borrowings&nbsp;<span class="blue-icon">+</span></button></td>',
        ).replace(
            '<td class="text">Sales +</td>',
            '<td><button onclick="showSchedule(\'Sales\')">Sales&nbsp;<span class="blue-icon">+</span></button></td>',
        ).replace(
            '<td class="text">Net Profit +</td>',
            '<td><button onclick="showSchedule(\'Net Profit\')">Net Profit&nbsp;<span class="blue-icon">+</span></button></td>',
        )
        p_btn = _parse_screener_full(sc_btn_html)
        self.assertEqual(p_btn["debt_cr"], 100.0)
        self.assertEqual(p_btn["sales_cr"], 1000.0)
        self.assertEqual(p_btn["de_ratio"], 0.2)
        self.assertEqual(p_btn["ev_ebitda"], 13.0)

        # Missing Borrowings row MUST NOT fabricate debt=0 for EV/EBITDA!
        sc_nodebt = sc_html.replace('<tr><td class="text">Borrowings +</td><td>100</td></tr>', "")
        p_nd = _parse_screener_full(sc_nodebt)
        self.assertIsNone(p_nd.get("de_ratio"))
        self.assertIsNone(p_nd.get("ev_ebitda"))


class ManualInputValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_analyze_rejects_invalid_inputs_without_saving_file(self) -> None:
        before_files = set(p.name for p in UPLOADS_DIR.glob("*"))

        bad_cases = [
            ("non_pdf", ("notes.txt", b"hello", "text/plain"), {}),
            ("bad_model", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"model": "unknown-model-99"}),
            ("zero_low", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"price_band_low": "0"}),
            ("neg_low", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"price_band_low": "-12"}),
            ("alpha_low", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"price_band_low": "abc"}),
            ("zero_high", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"price_band_high": "0"}),
            ("neg_high", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"price_band_high": "-50"}),
            ("alpha_high", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"price_band_high": "xyz"}),
            ("reversed_band", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"price_band_low": "150", "price_band_high": "100"}),
            ("zero_lot", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"lot_size": "0"}),
            ("neg_lot", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"lot_size": "-5"}),
            ("frac_lot", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"lot_size": "1.5"}),
            ("alpha_lot", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"lot_size": "ten"}),
            ("fake_pdf_magic", ("fake.pdf", b"NOT A REAL PDF FILE", "application/pdf"), {}),
            ("inf_low", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"price_band_low": "inf"}),
            ("nan_low", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"price_band_low": "nan"}),
            ("bad_allot_date", ("a.pdf", b"%PDF-1.4", "application/pdf"), {"allotment_date_iso": "not-a-date"}),
        ]

        # Even if local API key isn't set (e.g. fresh clone), mock get_setting so validation runs!
        with patch("app.main.get_setting", side_effect=lambda k, d="": "test-key" if k == "gemini_api_key" else d):
            for label, file_tuple, data in bad_cases:
                resp = self.client.post("/api/reports/analyze", files={"file": file_tuple}, data=data)
                self.assertEqual(resp.status_code, 400, f"{label} returned {resp.status_code}: {resp.text}")

        after_files = set(p.name for p in UPLOADS_DIR.glob("*"))
        self.assertEqual(before_files, after_files, "Validation failure must never leave files in uploads/!")

    def test_enrich_web_does_not_overwrite_rhp_or_sme_with_dropdown_defaults(self) -> None:
        fake_report = {
            "id": "test-sme-rhp",
            "slug": "test_sme_rhp",
            "is_demo": False,
            "model_used": "gemini-3.5-flash-lite",
            "source_pdf_path": "",
            "overrides": {
                "category": "Mainboard",   # default UI dropdown at upload time
                "document_type": "DRHP",   # default UI dropdown at upload time
                "price_band_high": 120.0,  # actual manual override -> MUST stay!
            },
            "report_data": {
                "snapshot": {
                    "company_name_gu": "ટેસ્ટ SME",
                    "company_name_en": "Test SME Limited",
                    "category": "SME",
                    "document_type": "RHP",
                    "price_band_high": 100.0,
                }
            },
        }
        saved_payload = {}

        def _fake_update(rid, **kwargs):
            saved_payload.update(kwargs)

        with patch("app.main.get_report", return_value=fake_report), \
             patch("app.main.get_setting", return_value=""), \
             patch("app.main.os.getenv", return_value=""), \
             patch("app.gemini_pipeline.enrich_missing_from_internet", side_effect=lambda d, *_: d), \
             patch("app.main.render_html_to_pdf", return_value=Path("x.pdf")), \
             patch("app.main.update_report", side_effect=_fake_update), \
             patch("pathlib.Path.write_text", return_value=10):
            resp = self.client.post("/api/reports/test-sme-rhp/enrich-web")

        self.assertEqual(resp.status_code, 200, resp.text)
        updated = json.loads(saved_payload["report_json"])
        self.assertEqual(updated["snapshot"]["category"], "SME")
        self.assertEqual(updated["snapshot"]["document_type"], "RHP")
        self.assertEqual(updated["snapshot"]["price_band_high"], 120.0)

    def test_settings_empty_key_guard_stage_cleanup_dup_cancel_compare_and_safe_backup(self) -> None:
        import io
        import shutil
        import tempfile
        import zipfile
        import app.database as db_mod
        import app.main as main_mod
        import app.seed_oswal as seed_mod

        with tempfile.TemporaryDirectory(prefix="ipo_api_e2e_") as tmp:
            tp = Path(tmp)
            t_db = tp / "test.db"
            t_up = tp / "uploads"
            t_rep = tp / "reports"
            t_data = tp / "data"
            t_up.mkdir(); t_rep.mkdir(); t_data.mkdir()
            with patch.object(db_mod, "DB_PATH", t_db), \
                 patch.object(db_mod, "DATA_DIR", t_data), \
                 patch.object(main_mod, "DATA_DIR", t_data), \
                 patch.object(main_mod, "UPLOADS_DIR", t_up), \
                 patch.object(main_mod, "REPORTS_DIR", t_rep), \
                 patch.object(seed_mod, "REPORTS_DIR", t_rep):
                with TestClient(main_mod.app) as c:
                    # 1. Settings exposes sebi_rules & empty api_key never wipes saved key!
                    db_mod.set_setting("gemini_api_key", "AIzaDUMMY_UNIT_TEST_KEY_123456")
                    s_get = c.get("/api/settings").json()
                    self.assertIn("sebi_rules", s_get)
                    s_noop = c.post("/api/settings", json={"gemini_api_key": ""}).json()
                    self.assertTrue(s_noop["has_api_key"])
                    s_clr = c.post("/api/settings", json={"clear_api_key": True}).json()
                    self.assertFalse(s_clr["has_api_key"])

                    # 2. Duplicate active upload guard + cancel + stage cleanup on delete
                    db_mod.create_report_job("DupCo", "dupco", "Mainboard", "DRHP", "dup.pdf", "", "gemini-3.5-flash-lite", report_id="dup-job-1")
                    db_mod.set_setting("gemini_api_key", "AIzaDUMMY_UNIT_TEST_KEY_123456")
                    st_dir = t_data / "stages" / "dup-job-1"
                    st_dir.mkdir(parents=True, exist_ok=True)
                    (st_dir / "calculate.json").write_text("{}", encoding="utf-8")
                    r_dup = c.post("/api/reports/analyze", files={"file": ("dup.pdf", b"%PDF-1.4\n", "application/pdf")})
                    self.assertEqual(r_dup.status_code, 409)
                    self.assertEqual(c.post("/api/reports/dup-job-1/cancel").status_code, 200)
                    self.assertEqual(c.get("/api/reports/dup-job-1").json()["status"], "failed")
                    self.assertEqual(c.delete("/api/reports/dup-job-1").status_code, 200)
                    self.assertFalse(st_dir.exists())

                    # 3. Compare endpoint with 2 completed reports
                    d2 = seed_mod.get_oswal_seed_data()
                    d2["snapshot"]["company_name_en"] = "Peer Demo Co"
                    db_mod.create_report_job("Peer Demo Co", "peer_demo", "SME", "RHP", "p.pdf", "", "gemini-3.5-flash-lite", report_id="cmp-2")
                    db_mod.update_report("cmp-2", status="completed", progress=100, report_json=json.dumps(d2, ensure_ascii=False))
                    r_cmp = c.get(f"/api/reports/compare?ids={seed_mod.DEMO_ID},cmp-2")
                    self.assertEqual(r_cmp.status_code, 200)
                    self.assertEqual(len(r_cmp.json()["items"]), 2)

                    # 4. Safe backup ZIP excludes API keys, .env, SQLite DB!
                    r_zip = c.get("/api/backup/export")
                    self.assertEqual(r_zip.status_code, 200)
                    zf = zipfile.ZipFile(io.BytesIO(r_zip.content))
                    names = zf.namelist()
                    self.assertIn("reports_backup.json", names)
                    self.assertFalse(any(n.endswith(".db") or ".env" in n for n in names))
                    self.assertNotIn("AIzaDUMMY_UNIT_TEST_KEY_123456", zf.read("reports_backup.json").decode("utf-8"))
                    shutil.rmtree(t_data / "stages", ignore_errors=True)

    def test_update_report_rejects_disallowed_column(self) -> None:
        from app.database import update_report
        with self.assertRaises(ValueError):
            update_report("nonexistent", bad_sql_col="x")


if __name__ == "__main__":
    unittest.main(verbosity=2)
