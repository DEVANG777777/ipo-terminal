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
from app.database import get_report, init_db
from app.deep_pdf_extractor import extract_drhp_packets_v2
from app.drhp_regex_facts import extract_deterministic_facts
from app.gemini_pipeline import _to_float
from app.main import serve_spa
from app.schema import (
    AnchorInvestor,
    AnchorSection,
    BusinessSection,
    FinancialPeriod,
    FinancialsSection,
    IPOReportData,
    LiabilityBar,
    MoatRisksSection,
    PeerRow,
    PeersSection,
    ShareholdingRow,
    Snapshot,
)
from app.seed_oswal import DEMO_ID, ensure_all_seed_reports, get_seed_report_ids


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
        "fy26_nw_cr": 177.45,
        "fy26_assets_cr": 637.25,
        "require_ac_status": "ok",
        "pe_min": 16.0,
        "pe_max": 22.0,
    },
    "13080665-1654-43de-ad0c-eded39a8c268": {
        "name": "Carlsberg India Limited",
        "unit": "millions",
        "divisor": 10.0,
        "fy26_rev_cr": 8708.79,
        "fy26_pat_cr": 534.51,
        "fy26_nw_cr": 2225.82,
        "fy26_assets_cr": 3350.55,
        "require_ac_status": "ok",
    },
}


def approx(a: float | None, b: float, tol: float = 0.25) -> bool:
    return a is not None and abs(float(a) - float(b)) <= tol


def main() -> None:
    failures: list[str] = []

    # 0. Ensure DB schema & all 6 seed reports exist (works cleanly on fresh clone!)
    init_db()
    ensure_all_seed_reports()

    # 1. _to_float parser tests (incl. Claude Round 2 negative edge cases!)
    float_cases = [
        ("(12.3)", -12.3),
        ("(28.90)%", -28.9),
        ("(₹12.3) Cr", -12.3),
        ("-₹12.5", -12.5),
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
    skipped_rhps = 0
    for rid, exp in GOLDEN_FACTS.items():
        rep = get_report(rid)
        if not rep:
            skipped_rhps += 1
            print(f"[SKIP] {exp['name']} not in DB")
            continue
        src = rep.get("source_pdf_path")
        if not (src and Path(src).exists()):
            failures.append(f"{exp['name']}: source PDF missing ({src!r}) — PDF checks could not run")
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
        if "pe_min" in exp and "pe_max" in exp:
            pe = (obj.computed.get("valuation") or {}).get("pe_fy_post")
            if pe is None or not (exp["pe_min"] <= pe <= exp["pe_max"]):
                failures.append(f"{exp['name']}: P/E {pe} not in [{exp['pe_min']}, {exp['pe_max']}]")
        else:
            pe = (obj.computed.get("valuation") or {}).get("pe_fy_post")

        ac = run_accounting_checks(obj.model_dump())
        if exp.get("require_ac_status") and ac.get("status") != exp["require_ac_status"]:
            failures.append(f"{exp['name']}: AC status {ac.get('status')} != {exp['require_ac_status']} (errs={ac['errors']} warn={ac['warnings']})")
        if not ac["ok"]:
            failures.append(f"{exp['name']}: AC ok=False (errs={ac['errors']})")
        pe_s = f"{pe:.1f}x" if pe is not None else "NA"
        print(f"[CHECK] {exp['name']}: FY26 Rev=₹{fy26.revenue_cr} PAT=₹{fy26.pat_cr} P/E={pe_s} | AC status={ac['status']} ok={ac['ok']} checked={ac['checked_count']} errs={ac['errors']}")

    # 4. Missing=None stays None (NOT fake 0.0 debt-free!), CCC=None, net_worth_cr=None never crashes,
    #    and empty accounting_checks reports ok=False / status='unchecked' (NOT false 'OK'!).
    mp = FinancialPeriod(label="FY26", revenue_cr=100.0, pat_cr=10.0)
    assert mp.total_debt_cr is None and mp.cfo_cr is None, "Missing financial fields must default to None!"

    empty_rep = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="Test Co"),
        financials=FinancialsSection(periods=[FinancialPeriod(label="FY26")]),
        moat_risks=MoatRisksSection(liabilities=[LiabilityBar(label="Tax", amount_cr=5.0)]),
    )
    empty_obj = compute_all_metrics(empty_rep)
    pm0 = empty_obj.computed["period_metrics"][0]
    if pm0["deb_days"] is not None or pm0["inv_days"] is not None or pm0["pay_days"] is not None or pm0["ccc_days"] is not None:
        failures.append(f"Expected None CCC days on missing data, got {pm0}")
    if empty_obj.accounting_checks.get("ok") is not False or empty_obj.accounting_checks.get("status") != "unchecked":
        failures.append(f"Expected unchecked/False AC on empty data, got {empty_obj.accounting_checks}")
    # Also ensure HTML renderer handles all-None CCC & unchecked AC without crashing
    from app.report_renderer import render_report_html
    html_empty = render_report_html(empty_obj)
    if "CCC: NA" not in html_empty and "અપ્રાપ્ય" not in html_empty:
        failures.append("Expected NA working capital message in rendered empty report")
    print("[PASS] Missing financial values stay None, net_worth_cr=None safe, CCC=NA, empty AC=unchecked/False")

    # 5. Round-3 regression tests (peer w/ rev=None, paired CFO/PAT, OFS promoter %, LIC Insurance, seed is_demo/rel, overrides, cross-platform Chrome)
    # Bug 1: peer present while fy_p.revenue_cr is None -> must NOT crash!
    peer_no_rev = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="NoRev Co", price_band_high=100.0, pre_ipo_shares_cr=10.0),
        financials=FinancialsSection(periods=[FinancialPeriod(label="FY26", revenue_cr=None, pat_cr=10.0)]),
        peers=PeersSection(peers=[PeerRow(name="Peer A", live_pe=20.0, live_pe_text="20.0x")]),
    )
    pnr_obj = compute_all_metrics(peer_no_rev)
    if not pnr_obj.peers.head_to_head or "NA" not in pnr_obj.peers.head_to_head.oswal_lines[0]:
        failures.append("Bug 1 regression: expected FY આવક: NA without crash")

    # Bug 2: missing CFO in one year must NOT include that year's PAT in cum_cfo_pat_pct!
    cfo_pair = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="CfoPair Co"),
        financials=FinancialsSection(periods=[
            FinancialPeriod(label="FY26", cfo_cr=10.0, pat_cr=10.0),
            FinancialPeriod(label="FY25", cfo_cr=None, pat_cr=10.0),
        ]),
    )
    cp_pct = compute_all_metrics(cfo_pair).computed["cagr"]["cum_cfo_pat_pct"]
    if cp_pct is None or abs(cp_pct - 100.0) > 0.01:
        failures.append(f"Bug 2 regression: cum_cfo_pat_pct={cp_pct} != 100.0")

    # Bug 3: Promoter 100%, PG 0%, sells 2 Cr out of 10 Cr in OFS -> post_pct must be 80%!
    ofs_rep = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="Ofs Co", pre_ipo_shares_cr=10.0, ofs_shares_cr=2.0),
        business=BusinessSection(shareholding=ShareholdingRow(promoter_pre_pct=100.0, pg_pre_pct=0.0, public_pre_pct=0.0)),
    )
    ofs_sh = compute_all_metrics(ofs_rep).business.shareholding
    if ofs_sh.promoter_post_pct != 80.0 or ofs_sh.public_post_pct != 20.0:
        failures.append(f"Bug 3 regression: promoter_post={ofs_sh.promoter_post_pct} public_post={ofs_sh.public_post_pct}")

    # Bug 4: LIC / Insurance anchor goes into insurance_pct, NOT corp_nbfc_pct!
    ins_rep = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="Ins Co", qib_pct=50.0),
        anchor=AnchorSection(investors=[AnchorInvestor(name="LIC of India", category="Insurance / Pension", shares=1000, amount_cr=10.0)]),
    )
    ins_a = compute_all_metrics(ins_rep).anchor
    if ins_a.insurance_pct != 100.0 or (ins_a.corp_nbfc_pct or 0.0) != 0.0:
        failures.append(f"Bug 4 regression: insurance_pct={ins_a.insurance_pct} corp_nbfc_pct={ins_a.corp_nbfc_pct}")

    # Bug 5 & 6: seed_reports.json preserves is_demo on Oswal + rel paths + seed IDs protected
    import json as _json
    seed_p = BACKEND_DIR / "data" / "seed_reports.json"
    seed_items = _json.loads(seed_p.read_text(encoding="utf-8"))
    demo_item = next((x for x in seed_items if x.get("id") == DEMO_ID), None)
    if not demo_item or demo_item.get("is_demo") is not True or not demo_item.get("html_rel"):
        failures.append(f"Bug 5 regression: Oswal seed missing is_demo=True or html_rel: {demo_item and {k: demo_item.get(k) for k in ('is_demo','html_rel','pdf_rel')}}")
    if DEMO_ID not in get_seed_report_ids():
        failures.append("Bug 6 regression: DEMO_ID missing from get_seed_report_ids()")

    # Bug 8 & 9: unfiltered stats + manual overrides survive _apply_overrides
    from app.database import get_report_stats
    from app.gemini_pipeline import _apply_overrides
    st = get_report_stats()
    if st["total"] < 1:
        failures.append(f"Bug 8 regression: unexpected stats {st}")
    mock_data = {"snapshot": {"price_band_high": 99.0, "lot_size": 100, "gmp_text": "auto"}}
    _apply_overrides(mock_data, {"price_band_high": 120.0, "lot_size": 150, "gmp_text": "₹25"})
    if mock_data["snapshot"]["price_band_high"] != 120.0 or mock_data["snapshot"]["lot_size"] != 150 or mock_data["snapshot"]["gmp_text"] != "₹25":
        failures.append(f"Bug 9 regression: overrides not preserved: {mock_data['snapshot']}")

    # Bug 10: cross-platform browser discovery includes macOS/Linux paths
    from app.config import CHROME_CANDIDATES
    if not any("/Applications/" in c for c in CHROME_CANDIDATES) or not any("/usr/bin/" in c for c in CHROME_CANDIDATES):
        failures.append("Bug 10 regression: macOS/Linux Chrome paths missing")

    print("[PASS] Round-3 regression suite (Bugs 1-6, 8-10)")

    # 6. Round-4 regression tests (GMP premium math, manual gmp_text clears stale gmp_value, Page 1 render)
    from app.calculations import _parse_gmp_value
    for raw_g, exp_g in [
        ("~₹15 (+12%)", 15.0),
        ("₹5.47 (+5.2%)", 5.47),
        ("-₹8", -8.0),
        ("₹-5.5", -5.5),
        ("₹15 (Final)", 15.0),
        ("₹15 nominal", 15.0),
        ("Rs. 20", 20.0),
        ("NA (બિનસત્તાવાર)", None),
        ("28 Dec 2026", None),
    ]:
        got_g = _parse_gmp_value(raw_g)
        if got_g != exp_g:
            failures.append(f"Round-4 GMP parse({raw_g!r}) = {got_g!r} != {exp_g!r}")

    gmp_rep = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="Gmp Co", price_band_high=100.0, gmp_text="~₹15 (+12%)"),
    )
    gmp_obj = compute_all_metrics(gmp_rep)
    g_ipo = gmp_obj.computed["ipo"]
    if g_ipo["est_listing_price"] != 115.0 or g_ipo["gmp_premium_pct"] != 15.0:
        failures.append(f"Round-4 GMP math failed: {g_ipo}")
    gmp_html = render_report_html(gmp_obj)
    if "અંદાજિત લિસ્ટિંગ: ₹115 (+15.0%)" not in gmp_html:
        failures.append("Round-4 GMP estimated listing not rendered on Page 1")

    gmp_neg = compute_all_metrics(IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="GmpNeg Co", price_band_high=100.0, gmp_text="-₹8"),
    )).computed["ipo"]
    if gmp_neg["est_listing_price"] != 92.0 or gmp_neg["gmp_premium_pct"] != -8.0:
        failures.append(f"Round-4 negative GMP math failed: {gmp_neg}")

    mock_gmp = {"snapshot": {"gmp_text": "₹5", "gmp_value": 5.0}}
    _apply_overrides(mock_gmp, {"gmp_text": "₹25"})
    if mock_gmp["snapshot"]["gmp_value"] is not None or mock_gmp["snapshot"]["gmp_text"] != "₹25":
        failures.append(f"Round-4 stale gmp_value not cleared: {mock_gmp['snapshot']}")

    print("[PASS] Round-4 regression suite (GMP listing price/premium %, stale gmp_value clear)")

    # 6b. Round-5 regression tests (ambiguous OFS seller -> NA, missing shareholding != Public 100%)
    ambig_ofs = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="AmbigOfs Co", pre_ipo_shares_cr=10.0, ofs_shares_cr=2.0),
        business=BusinessSection(shareholding=ShareholdingRow(promoter_pre_pct=50.0, pg_pre_pct=0.0, public_pre_pct=50.0)),
    )
    amb_sh = compute_all_metrics(ambig_ofs).business.shareholding
    if amb_sh.promoter_post_pct is not None or amb_sh.public_post_pct is not None:
        failures.append(f"Round-5 ambiguous OFS guessed seller: prom={amb_sh.promoter_post_pct} pub={amb_sh.public_post_pct}")

    empty_sh = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="EmptySh Co", pre_ipo_shares_cr=10.0),
        business=BusinessSection(shareholding=ShareholdingRow(promoter_pre_pct=0.0, pg_pre_pct=0.0, public_pre_pct=0.0)),
    )
    esh = compute_all_metrics(empty_sh).business.shareholding
    if esh.public_post_pct is not None or esh.promoter_post_pct is not None:
        failures.append(f"Round-5 empty shareholding faked post-IPO %: prom={esh.promoter_post_pct} pub={esh.public_post_pct}")

    print("[PASS] Round-5 regression suite (Final/nominal GMP, ambiguous OFS=NA, empty shareholding=NA)")

    # 6c. Round-6 regression tests (OFS in ₹ Cr without share count, missing public_pre_pct w/ promoter<99.5% -> NA)
    ofs_amt_only = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="OfsAmt Co", pre_ipo_shares_cr=10.0, price_band_high=100.0, ofs_amount_cr=200.0),
        business=BusinessSection(shareholding=ShareholdingRow(promoter_pre_pct=100.0, pg_pre_pct=0.0, public_pre_pct=0.0)),
    )
    oa_sh = compute_all_metrics(ofs_amt_only).business.shareholding
    if oa_sh.promoter_post_pct != 80.0 or oa_sh.public_post_pct != 20.0:
        failures.append(f"Round-6 OFS ₹ Cr only failed: prom={oa_sh.promoter_post_pct} pub={oa_sh.public_post_pct}")

    missing_pub = IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="MissPub Co", pre_ipo_shares_cr=10.0, ofs_shares_cr=2.0),
        business=BusinessSection(shareholding=ShareholdingRow(promoter_pre_pct=50.0, pg_pre_pct=0.0, public_pre_pct=0.0)),
    )
    mp_sh = compute_all_metrics(missing_pub).business.shareholding
    if mp_sh.promoter_post_pct is not None or mp_sh.public_post_pct is not None:
        failures.append(f"Round-6 missing public_pre guessed seller: prom={mp_sh.promoter_post_pct} pub={mp_sh.public_post_pct}")

    print("[PASS] Round-6 regression suite (OFS ₹ Cr -> 80%/20%, promoter<99.5% missing public -> NA)")

    # 6d. Round-7 regression tests (SME 2-lot min, null/"NA" quota & FV, loss-making CFO/PAT, 10x Assets w/o Liab)
    from app.gemini_pipeline import _sanitize_for_pydantic

    # 7.1 SME minimum 2 lots vs Mainboard 1 lot
    sme_rep = compute_all_metrics(IPOReportData(
        snapshot=Snapshot(company_name_gu="SME", company_name_en="Sme Co", category="SME", lot_size=1200, price_band_high=95.0),
    ))
    if sme_rep.computed["ipo"]["min_lots"] != 2 or sme_rep.computed["ipo"]["retail_min_amt"] != 228000:
        failures.append(f"Round-7 SME min failed: {sme_rep.computed['ipo']}")
    sme_html = render_report_html(sme_rep)
    if "228,000" not in sme_html or "2 લોટ મિનિ." not in sme_html:
        failures.append("Round-7 SME 2-lot min not rendered on Page 1")
    mb_rep = compute_all_metrics(IPOReportData(
        snapshot=Snapshot(company_name_gu="MB", company_name_en="Mb Co", category="Mainboard", lot_size=141, price_band_high=106.0),
    ))
    if mb_rep.computed["ipo"]["min_lots"] != 1 or mb_rep.computed["ipo"]["retail_min_amt"] != 14946:
        failures.append(f"Round-7 Mainboard min failed: {mb_rep.computed['ipo']}")

    # 7.2 qib_pct/nib_pct/retail_pct/face_value = None/"NA"/omitted -> no crash, stays None (not 50/15/35!)
    raw_na = _sanitize_for_pydantic({"snapshot": {"company_name_en": "NullQuota Co", "company_name_gu": "ટેસ્ટ", "qib_pct": "NA", "nib_pct": None, "retail_pct": "NA", "face_value": "NA"}})
    nq_obj = compute_all_metrics(IPOReportData.model_validate(raw_na))
    if any(getattr(nq_obj.snapshot, k) is not None for k in ("qib_pct", "nib_pct", "retail_pct", "face_value")):
        failures.append(f"Round-7 quota/FV defaulted instead of None: {nq_obj.snapshot}")
    nq_omitted = IPOReportData(snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="Omit Co"))
    if any(getattr(nq_omitted.snapshot, k) is not None for k in ("qib_pct", "nib_pct", "retail_pct", "face_value")):
        failures.append("Round-7 omitted quota/FV silently defaulted instead of None")
    nq_html = render_report_html(nq_obj)
    if "FV NA" not in nq_html or "NA / NA / NA" not in nq_html or "No Anchor Round" in nq_html:
        failures.append("Round-7 null quota HTML rendered wrong fallback or entered No Anchor mode")

    # 7.3 Loss-making company CFO -50 / PAT -10 must NOT produce +500% CFO/PAT!
    loss_rep = compute_all_metrics(IPOReportData(
        snapshot=Snapshot(company_name_gu="લોસ", company_name_en="Loss Co"),
        financials=FinancialsSection(periods=[
            FinancialPeriod(label="FY26", cfo_cr=-50.0, pat_cr=-10.0),
            FinancialPeriod(label="FY25", cfo_cr=-50.0, pat_cr=-10.0),
        ]),
    ))
    if loss_rep.computed["cagr"]["cum_cfo_pat_pct"] is not None:
        failures.append(f"Round-7 loss CFO/PAT should be None, got {loss_rep.computed['cagr']['cum_cfo_pat_pct']}")

    # 7.4 Balance Sheet w/o total_liabilities_cr and 10x inflated Total Assets must NOT get ✓ ok!
    bs10x = compute_all_metrics(IPOReportData(
        snapshot=Snapshot(company_name_gu="ટેસ્ટ", company_name_en="Bs10x Co"),
        financials=FinancialsSection(periods=[
            FinancialPeriod(label="FY26", revenue_cr=100.0, ebitda_cr=20.0, da_cr=5.0, finance_cost_cr=2.0, pbt_cr=13.0, tax_cr=3.0, pat_cr=10.0, net_worth_cr=50.0, total_debt_cr=10.0, total_liabilities_cr=None, total_assets_cr=600.0),
        ]),
    ))
    b_ac = bs10x.accounting_checks
    if b_ac["status"] == "ok" or any("Balance Sheet (" in b.get("label", "") for b in b_ac["badges"]) or not any("BS અપૂર્ણ" in b.get("label", "") for b in b_ac["badges"]):
        failures.append(f"Round-7 BS 10x w/o liab falsely passed ok: {b_ac}")

    print("[PASS] Round-7 regression suite (SME 2-lot, null/NA quota+FV, loss CFO/PAT=NA, BS w/o liab != ok)")

    # 7. ALWAYS-RUN Real PDF & Available Sample Checks (works even when the 5 large RHPs are removed!)
    import pymupdf
    import tempfile

    # 7a. Oswal Cables verified demo report + real 10-page generated PDF smoke check
    oswal_rep = get_report(DEMO_ID)
    if not oswal_rep or not oswal_rep.get("report_data"):
        failures.append("Oswal demo report missing from DB")
    else:
        oswal_obj = compute_all_metrics(IPOReportData.model_validate(oswal_rep["report_data"]))
        o_ac = run_accounting_checks(oswal_obj.model_dump())
        if not o_ac["ok"] or o_ac["status"] not in ("ok", "warning"):
            failures.append(f"Oswal demo AC failed: {o_ac}")
        o_ipo = oswal_obj.computed.get("ipo", {})
        if o_ipo.get("est_listing_price") is None or o_ipo.get("gmp_premium_pct") is None:
            failures.append(f"Oswal demo missing GMP est_listing_price/premium: {o_ipo}")
        o_pdf = oswal_rep.get("pdf_path")
        if o_pdf and Path(o_pdf).exists():
            d_o = pymupdf.open(o_pdf)
            o_pages = len(d_o)
            o_chars = sum(len(pg.get_text("text") or "") for pg in d_o)
            d_o.close()
            if o_pages != 10 or o_chars < 5000:
                failures.append(f"Oswal demo PDF unexpected: pages={o_pages} chars={o_chars}")
            else:
                print(f"[PASS] Oswal demo verified: PDF {o_pages} pages ({o_chars:,} chars) | AC={o_ac['status']} | Est Listing=₹{o_ipo['est_listing_price']}")
        else:
            failures.append(f"Oswal demo PDF missing on disk: {o_pdf}")

    # 7b. Synthetic 3-page RHP PDF with bordered table -> ALWAYS exercises extract_deterministic_facts() + extract_drhp_packets_v2()!
    with tempfile.TemporaryDirectory(prefix="ipo_synth_rhp_") as tmpdir:
        synth_pdf = Path(tmpdir) / "sample_rhp.pdf"
        doc = pymupdf.open()
        # Page 1: Cover sheet
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((50, 60), "RED HERRING PROSPECTUS\nACME WIDGETS LIMITED\nCIN: U29100GJ2020PLC123456\nISIN: INE123A01018\n"
                                 "Book Built Offer | NSE & BSE\nFace Value of Rs. 10 each\n"
                                 "Not more than 50% of the Offer shall be available for allocation to Qualified Institutional Buyers (QIB Portion).\n"
                                 "Not less than 15% of the Offer shall be available for allocation to Non-Institutional Bidders (NIB Portion).\n"
                                 "Not less than 35% of the Offer shall be available for allocation to Retail Individual Bidders (RIB Portion).\n"
                                 "Pre-Offer Equity Shares: 100,000,000 Equity Shares of face value Rs. 10 each\n"
                                 "Fresh Issue Up to 2,00,00,000 Equity Shares of face value Rs. 10 each\n"
                                 "Credit Rating: CARE BBB+; Stable\nMonitoring Agency: CARE Ratings Limited\n", fontsize=10)
        # Page 2: Restated Balance Sheet & P&L with real vector grid lines so find_tables() detects it!
        p2 = doc.new_page(width=595, height=842)
        p2.insert_text((45, 45), "RESTATED SUMMARY STATEMENT OF PROFIT AND LOSS (Rs. in lakhs)", fontsize=11)
        rows = [
            ["Particulars", "Fiscal 2026", "Fiscal 2025", "Fiscal 2024"],
            ["Revenue from Operations", "12,500.00", "10,000.00", "8,000.00"],
            ["Cost of Materials Consumed", "8,000.00", "6,500.00", "5,200.00"],
            ["Employee Benefits Expense", "1,000.00", "800.00", "650.00"],
            ["Other Expenses", "1,200.00", "950.00", "750.00"],
            ["EBITDA", "2,300.00", "1,750.00", "1,400.00"],
            ["Profit Before Tax", "1,800.00", "1,300.00", "1,000.00"],
            ["Total Tax Expense", "450.00", "325.00", "250.00"],
            ["Profit After Tax", "1,350.00", "975.00", "750.00"],
        ]
        x_cols = [45, 255, 355, 455, 550]
        y0, rh = 70, 26
        for r_idx, row in enumerate(rows):
            y = y0 + r_idx * rh
            for c_idx, cell in enumerate(row):
                rect = pymupdf.Rect(x_cols[c_idx], y, x_cols[c_idx + 1], y + rh)
                p2.draw_rect(rect, color=(0, 0, 0), width=0.6)
                p2.insert_text((x_cols[c_idx] + 6, y + 17), cell, fontsize=9)
        p2.insert_text((45, 340), "Restated Statement of Assets and Liabilities (Rs. in lakhs)\nTotal Assets: 15,000.00 | Total Equity: 8,000.00 | Borrowings: 2,500.00\n", fontsize=10)
        # Page 3: Listed peers & risk text
        p3 = doc.new_page(width=595, height=842)
        p3.insert_text((45, 60), "BASIS FOR OFFER PRICE — COMPARISON WITH LISTED INDUSTRY PEERS\nPeer Alpha Limited | P/E: 25.4x\nRISK FACTORS\nContingent Liabilities: Rs. 250.00 lakhs\nRelated Party Transactions as per Ind AS 24.\n", fontsize=10)
        doc.save(str(synth_pdf))
        doc.close()

        s_facts = extract_deterministic_facts(str(synth_pdf))
        if s_facts.get("document_type") != "RHP" or s_facts.get("financial_unit") != "lakhs" or s_facts.get("financial_unit_divisor") != 100.0:
            failures.append(f"Synthetic RHP regex facts mismatch: {s_facts}")
        if s_facts.get("qib_pct") != 50.0 or s_facts.get("isin") != "INE123A01018":
            failures.append(f"Synthetic RHP QIB/ISIN mismatch: {s_facts}")
        s_pk = extract_drhp_packets_v2(str(synth_pdf), mode="fast")
        if "[EXTRACTED TABLES" not in s_pk.packet_fin or s_pk.table_pages_parsed < 1:
            failures.append(f"Synthetic RHP find_tables() failed: parsed={s_pk.table_pages_parsed}")
        else:
            print(f"[PASS] Synthetic RHP PDF extraction: unit={s_facts.get('financial_unit')}, doc={s_facts.get('document_type')}, tables={s_pk.table_pages_parsed}")

    if failures:
        print("\n[FAILED] Golden test failures:")
        for fl in failures:
            print("  -", fl)
        sys.exit(1)
    if skipped_rhps:
        print(f"\n=== ALL ACTIVE GOLDEN TESTS PASSED! ({skipped_rhps} removed optional RHP checks skipped) ===")
    else:
        print("\n=== ALL GOLDEN TESTS PASSED! ===")


if __name__ == "__main__":
    main()
