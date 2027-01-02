"""HIGH-DEPTH, ULTRA-FAST Multi-Packet Parallel IPO Research Pipeline (~40–75s!).
Architecture matching Oswal Cables 10-page Blue/White/Black Blueprint depth:
  • Step 0 (~2.5s): PyMuPDF extracts 4 laser-focused packets (Biz / Fin / Risk / BRLM).
  • Step 1 (4 parallel Gemini Flash-Lite calls + Screener.in live peer fetcher!):
      - Worker A: Snapshot + Business + Mix + Capacity + Objects + Shareholding + Industry
      - Worker B: Restated P&L + BS + CF + KPIs + RHP Peers + Debt Repayments + Red Flags
      - Worker C: 5 Real Moats + 7 Company-Specific Risks + Liabilities + Promoter Check
      - Worker D: BRLM Past 10 Equity IPOs (Issue, Open, 30d/90d/180d %)
      - Worker E: Free Live Screener.in Market Cap / P/E / P/B / ROE / ROCE (+ optional Gemini Search if quota available)
  • Step 2 (~0.1s): Deterministic Python calculations (CAGRs, Margins, CCC, Valuation, Interest Saving, BRLM avg).
  • Step 3 (~4s): Verdict Synthesizer (quotes EXACT Python-verified numbers!) -> 10-page HTML/SVG -> Chrome PDF.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import re
import threading
import time
from datetime import datetime
from typing import Any

import httpx
from google import genai

from .calculations import compute_all_metrics
from .config import DEFAULT_MODEL, REPORTS_DIR
from .database import get_report, get_setting, update_report
from .drhp_regex_facts import extract_deterministic_facts
from .drhp_training_examples import format_training_block
from .accounting_checks import run_accounting_checks
from .deep_pdf_extractor import extract_drhp_packets_v2
from .live_ipo_fetcher import fetch_all_live_ipo_info
from .live_peers import _hit_matches_query, fetch_peers_live
from .live_web_enricher import fetch_ipomaster_gmp, fetch_transique_anchor_book, fetch_web_rss_snippets, fill_missing_via_internet_ai
from .pdf_exporter import render_html_to_pdf
from .pipeline.clean import extract_json as _extract_json, to_float as _to_float
from .pipeline.stages import save_stage
from .provenance import verify_report_evidence
from .qa_validator import apply_deterministic_facts, audit_report_quality
from .report_renderer import render_report_html
from .schema import IPOReportData


_CANCEL_LOCK = threading.Lock()
_CANCELLED_REPORTS: set[str] = set()


def request_cancel(report_id: str) -> None:
    with _CANCEL_LOCK:
        _CANCELLED_REPORTS.add(report_id)


def clear_cancel(report_id: str) -> None:
    with _CANCEL_LOCK:
        _CANCELLED_REPORTS.discard(report_id)


def _is_cancelled(report_id: str) -> bool:
    with _CANCEL_LOCK:
        if report_id in _CANCELLED_REPORTS:
            return True
    # Also stop cleanly if user deleted the report while it was processing!
    return get_report(report_id) is None


def _get_api_key() -> str:
    return get_setting("gemini_api_key") or os.getenv("GEMINI_API_KEY", "")


def _log(msg: str) -> None:
    print(f"[IPO-DEEP {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def _slugify(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", (name or "ipo").lower()).strip("_")[:60] or "ipo_report"


def _model_candidates(preferred: str) -> list[str]:
    out: list[str] = []
    for m in (preferred, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
        if m and m not in out:
            out.append(m)
    return out


def _call_gemini_json(api_key: str, model: str, prompt: str, tag: str, timeout_s: float = 75.0) -> dict[str, Any]:
    client = genai.Client(api_key=api_key, http_options={"timeout": int(timeout_s * 1000)})
    last_err: Exception | None = None
    for cand in _model_candidates(model):
        t0 = time.time()
        try:
            resp = client.interactions.create(
                model=cand,
                input=prompt,
                response_format={"type": "text", "mime_type": "application/json"},
                store=False,
                timeout=httpx.Timeout(timeout_s, connect=12.0, read=timeout_s),
            )
            data = _extract_json(resp.output_text or "")
            _log(f"Worker {tag} ({cand}) OK in {time.time() - t0:.1f}s")
            return data
        except Exception as err:
            last_err = err
            _log(f"Worker {tag} ({cand}) ERR in {time.time() - t0:.1f}s: {str(err)[:140]}")
    raise RuntimeError(f"Worker {tag} failed: {last_err}")


def _sanitize_for_pydantic(data: dict[str, Any]) -> dict[str, Any]:
    snap = data.setdefault("snapshot", {})
    if not snap.get("company_name_en"):
        snap["company_name_en"] = snap.get("company_name_gu") or "IPO Company"
    if not snap.get("company_name_gu"):
        snap["company_name_gu"] = snap["company_name_en"]

    for k in ("face_value", "qib_pct", "nib_pct", "retail_pct", "price_band_low", "price_band_high", "pre_ipo_shares_cr", "fresh_shares_cr", "fresh_issue_cr", "ofs_shares_cr", "ofs_amount_cr", "total_shares_cr", "total_issue_cr", "paid_up_capital_cr", "gmp_value"):
        snap[k] = _to_float(snap.get(k), None)
    if snap.get("lot_size") is not None:
        lv = _to_float(snap.get("lot_size"), None)
        snap["lot_size"] = int(lv) if lv is not None else None
    # Sanity check: if company has e.g. debt repayment ₹70 Cr but fresh_issue_cr=2.12, it confused shares with ₹ Cr!
    # Strip generic Gujarati section headings mistaken as BRLM / Registrar names!
    for bad_k, bad_pat in (("brlm_name", r"બુક રનિંગ|લીડ મેનેજર"), ("registrar_name", r"રજસ્ટ્રાર|રજીસ્ટ્રાર|ટુ ધ ઓફર")):
        if snap.get(bad_k) and re.search(bad_pat, str(snap[bad_k])):
            snap[bad_k] = "NA"
    if snap.get("brlm_name") in (None, "", "NA") and (data.get("brlm") or {}).get("name") not in (None, "", "NA"):
        snap["brlm_name"] = data["brlm"]["name"]

    # Normalize Bengali/Gujarati digits in scoreboard
    digit_trans = str.maketrans("০১২৩৪৫৬৭৮৯૦૧૨૩૪૫૬૭૮૯", "01234567890123456789")
    for sc in (data.get("verdict") or {}).get("scoreboard") or []:
        if isinstance(sc, dict) and sc.get("score"):
            sc["score"] = str(sc["score"]).translate(digit_trans)

    snap["timeline"] = [t for t in (snap.get("timeline") or []) if isinstance(t, dict)]

    # Business
    biz = data.setdefault("business", {})
    biz["verticals"] = [
        {**v, "share_pct": _to_float(v.get("share_pct"), None), "revenue_cr": _to_float(v.get("revenue_cr"), None)}
        for v in (biz.get("verticals") or []) if isinstance(v, dict)
    ]
    biz["rev_mix_rows"] = [
        {**r, "vals": [str(x) for x in (r.get("vals") or [])], "is_total": bool(r.get("is_total", False))}
        for r in (biz.get("rev_mix_rows") or []) if isinstance(r, dict)
    ]
    biz["geo_mix"] = [
        {**g, "export_pct": _to_float(g.get("export_pct"), 0.0) or 0.0, "domestic_pct": _to_float(g.get("domestic_pct"), 0.0) or 0.0, "export_cr": _to_float(g.get("export_cr"), None), "domestic_cr": _to_float(g.get("domestic_cr"), None)}
        for g in (biz.get("geo_mix") or []) if isinstance(g, dict)
    ]
    biz["capacity_rows"] = [
        {**cp, "prev_fy_pct": _to_float(cp.get("prev_fy_pct"), None), "latest_pct": _to_float(cp.get("latest_pct"), None)}
        for cp in (biz.get("capacity_rows") or []) if isinstance(cp, dict)
    ]
    biz["objects"] = [
        {"title": str(ob.get("title") or "અન્ય / GCP"), "amount_cr": _to_float(ob.get("amount_cr"), 0.0) or 0.0, "share_pct": _to_float(ob.get("share_pct"), None), "detail": str(ob.get("detail") or ""), "color": str(ob.get("color") or "#1D4ED8"), "source_page": str(ob.get("source_page") or "")}
        for ob in (biz.get("objects") or []) if isinstance(ob, dict)
    ]
    for k in ("top1_customer_pct", "top5_customer_pct", "top10_customer_pct", "repeat_customer_pct", "top10_supplier_pct", "imported_rm_pct"):
        biz[k] = _to_float(biz.get(k), None)
    sh = biz.setdefault("shareholding", {})
    if isinstance(sh, dict):
        for k in ("promoter_pre_pct", "pg_pre_pct", "public_pre_pct"):
            sh[k] = _to_float(sh.get(k), 0.0) or 0.0
        for k in ("promoter_post_pct", "pg_post_pct", "public_post_pct"):
            sh[k] = _to_float(sh.get(k), None)
        sh["promoters_summary"] = [str(x) for x in (sh.get("promoters_summary") or [])]

    # Financials
    fin = data.setdefault("financials", {})
    clean_p = []
    for p in fin.get("periods") or []:
        if not isinstance(p, dict):
            continue
        p["label"] = str(p.get("label") or "FY")
        p["days"] = int(_to_float(p.get("days"), 365) or 365)
        p["is_stub"] = bool(p.get("is_stub", False))
        for k in ("revenue_cr", "other_income_cr", "cogs_cr", "employee_cr", "other_exp_cr", "excise_duty_cr", "ebitda_cr", "da_cr", "finance_cost_cr", "share_of_associates_cr", "pbt_cr", "tax_cr", "pat_cr", "net_worth_cr", "total_debt_cr", "total_liabilities_cr", "cash_and_bank_cr", "total_assets_cr", "inventories_cr", "receivables_cr", "payables_cr", "lc_acceptances_cr", "cfo_cr", "capex_cr"):
            # IMPORTANT: Keep missing financial values as None (-> "NA"), NEVER coerce missing debt/CFO to fake 0.0!
            p[k] = _to_float(p.get(k), None)
        p["page_ref"] = str(p.get("page_ref") or "")
        for k in ("roe_reported_pct", "roce_reported_pct", "fixed_asset_turnover", "current_ratio", "dscr"):
            p[k] = _to_float(p.get(k), None)
        clean_p.append(p)
    fin["periods"] = clean_p
    fin["red_flags"] = [rf for rf in (fin.get("red_flags") or []) if isinstance(rf, dict) and rf.get("title")]

    # Industry
    ind = data.setdefault("industry", {})
    ind["tam_bars"] = [
        {**tb, "base_val": _to_float(tb.get("base_val"), 0.0) or 0.0, "forecast_val": _to_float(tb.get("forecast_val"), 0.0) or 0.0, "cagr_pct": _to_float(tb.get("cagr_pct"), 0.0) or 0.0}
        for tb in (ind.get("tam_bars") or []) if isinstance(tb, dict)
    ]
    for k in ("rhp_peer_pe_low", "rhp_peer_pe_high", "rhp_peer_pe_avg", "live_peer_pe_avg"):
        ind[k] = _to_float(ind.get(k), None)

    # Peers
    peers = data.setdefault("peers", {})
    clean_peers = []
    for pr in peers.get("peers") or []:
        if not isinstance(pr, dict) or not pr.get("name"):
            continue
        pr["live_pe"] = _to_float(pr.get("live_pe"), None)
        pr["is_outlier"] = bool(pr.get("is_outlier", False))
        pr["is_closest"] = bool(pr.get("is_closest", False))
        clean_peers.append(pr)
    peers["peers"] = clean_peers

    # Moat & Risks
    mr = data.setdefault("moat_risks", {})
    mr["moats"] = [m for m in (mr.get("moats") or []) if isinstance(m, dict) and m.get("title")]
    mr["risks"] = [r for r in (mr.get("risks") or []) if isinstance(r, dict) and r.get("title")]
    mr["liabilities"] = [
        {**lb, "amount_cr": _to_float(lb.get("amount_cr"), 0.0) or 0.0, "pct_of_nw": _to_float(lb.get("pct_of_nw"), None), "color": str(lb.get("color") or "#1D4ED8")}
        for lb in (mr.get("liabilities") or []) if isinstance(lb, dict) and lb.get("label")
    ]

    # Anchor
    anch = data.setdefault("anchor", {})
    if isinstance(anch, dict):
        anch["investors"] = [
            {**iv, "shares": int(_to_float(iv.get("shares"), 0) or 0), "amount_cr": _to_float(iv.get("amount_cr"), 0.0) or 0.0, "share_pct": _to_float(iv.get("share_pct"), None), "category": str(iv.get("category") or "Domestic Fund")}
            for iv in (anch.get("investors") or []) if isinstance(iv, dict) and iv.get("name")
        ]
        for k in ("total_amount_cr", "anchor_price", "domestic_mf_pct", "aif_pct", "fii_sovereign_pct", "corp_nbfc_pct"):
            anch[k] = _to_float(anch.get(k), None)
        if anch.get("total_shares") is not None:
            ts = _to_float(anch.get("total_shares"), None)
            anch["total_shares"] = int(ts) if ts is not None else None
        if anch.get("investor_count") is not None:
            ic = _to_float(anch.get("investor_count"), None)
            anch["investor_count"] = int(ic) if ic is not None else None

    # BRLM
    brlm = data.setdefault("brlm", {})
    clean_ipos = []
    for ip in brlm.get("ipos") or []:
        if not isinstance(ip, dict) or not ip.get("name"):
            continue
        iss = _to_float(ip.get("issue_price"), None)
        opn = _to_float(ip.get("open_price"), None)
        if iss is None or opn is None or iss <= 0:
            continue
        clean_ipos.append({**ip, "issue_price": iss, "open_price": opn, "d30_pct": _to_float(ip.get("d30_pct"), None), "d90_pct": _to_float(ip.get("d90_pct"), None), "d180_pct": _to_float(ip.get("d180_pct"), None), "highlight": bool(ip.get("highlight", False))})
    brlm["ipos"] = clean_ipos
    if brlm.get("total_3yr_ipos") is not None:
        ti = _to_float(brlm.get("total_3yr_ipos"), None)
        brlm["total_3yr_ipos"] = int(ti) if ti is not None else None

    # Verdict
    ver = data.setdefault("verdict", {})
    ver["debt_repayments"] = [
        {**dr, "amount_cr": _to_float(dr.get("amount_cr"), 0.0) or 0.0, "interest_rate_pct": _to_float(dr.get("interest_rate_pct"), 8.5) or 8.5, "is_capitalized_cwip": bool(dr.get("is_capitalized_cwip", False))}
        for dr in (ver.get("debt_repayments") or []) if isinstance(dr, dict) and (_to_float(dr.get("amount_cr"), 0.0) or 0.0) > 0
    ]
    ver["tax_rate_pct"] = _to_float(ver.get("tax_rate_pct"), 25.168) or 25.168
    ver["reasons"] = [rs for rs in (ver.get("reasons") or []) if isinstance(rs, dict) and rs.get("title")]
    ver["scoreboard"] = [sc for sc in (ver.get("scoreboard") or []) if isinstance(sc, dict) and sc.get("label")]

    return data


# ===================== 4 FOCUSED DEEP-EXTRACTION PROMPTS =====================

PROMPT_A = """તમે સિનિયર IPO Equity Research વિશ્લેષક છો. આ {doc_type} ({total_pages} પાનાં, {category}) ના **Snapshot + Business + Objects + Shareholding + Industry** પાનાં વાંચીને **ફક્ત માન્ય JSON** આપો.
નિયમો:
- બધું વર્ણન શુદ્ધ **ગુજરાતી લિપિ** માં.
- **યુનિટ ચેક (ખૂબ મહત્વનું!):**
  * `fresh_issue_cr`, `ofs_amount_cr`, `total_issue_cr`, `amount_cr` = **₹ કરોડમાં રકમ (RUPEES CRORES, ક્યારેય શેર સંખ્યા નહીં!)** (`₹ Mn ÷ 10`, `₹ Lakh ÷ 100`).
  * `pre_ipo_shares_cr`, `ofs_shares_cr` = **શેરની સંખ્યા કરોડમાં** (`10 million = 1.0 Cr shares`). Capital Structure અથવા Offer Summary માંથી `pre_ipo_shares_cr` અને `paid_up_capital_cr` અચૂક કાઢો!
  * `isin`: ક્યારેય `INE000000000` જેવો નકલી ISIN ન મૂકો — ન મળે તો `"NA"` મૂકો!
  * જો RHP માં Fresh Issue ની રકમ ન હોય પણ `[●]` હોય, તો `null` મૂકો — શેર સંખ્યાને ₹ Cr ન ગણો!
- `business.verticals` માં **3–4** મુખ્ય બિઝનેસ વર્ટિકલ્સ, `business.geo_mix` માં **FY24..FY26..H1** (બધા ઉપલબ્ધ વર્ષો), `business.capacity_rows` માં બધા પ્લાન્ટ્સ, `business.objects` માં **બધા** Objects (Capex, Debt Repayment, Working Capital, GCP — Fresh Issue નો સરવાળો match થાય તે રીતે!) અને `industry.tam_bars` માં **2–3** TAM બાર્સ + `drivers` માં **4** ગ્રોથ ડ્રાઈવર્સ ભરો!
- જો RHP માં OFS (Selling Shareholders) હોય, તો કોણ (Promoter / PG / Public Investor) કેટલા શેર વેચે છે તે ગણીને `shareholding.promoter_post_pct`, `pg_post_pct`, `public_post_pct` આપો; ન મળે તો `null` રાખો!
- તારીખ: {today_str}

JSON Schema:
{{
  "snapshot": {{
    "company_name_gu": "...", "company_name_en": "...", "subtitle_gu": "બિઝનેસ • શહેર • સ્થાપના વર્ષ",
    "category": "{category}", "document_type": "{doc_type}", "report_date_gu": "રિપોર્ટ તારીખ: {today_gu}",
    "doc_ref_note": "{doc_type}: date ({total_pages} પાનાં)", "cin": "...", "isin": "...", "exchange": "NSE & BSE",
    "face_value": null, "price_band_low": null, "price_band_high": null, "lot_size": null,
    "pre_ipo_shares_cr": null, "fresh_issue_cr": null, "ofs_shares_cr": null, "ofs_amount_cr": null, "total_issue_cr": null,
    "paid_up_capital_cr": null, "qib_pct": null, "nib_pct": null, "retail_pct": null,
    "brlm_name": "...", "registrar_name": "...", "auditor_name": "...", "monitoring_agency": "...",
    "industry_consultant": "...", "credit_rating": "...", "pre_ipo_secondary_note": "...",
    "timeline": [{{"date": "...", "label": "ઓપન", "active": true}}], "allotment_date_iso": null
  }},
  "business": {{
    "verticals": [{{"title": "...", "share_pct": 0.0, "revenue_cr": 0.0, "description": "...", "tone": "blue"}}],
    "rev_mix_headers": ["H1", "FY26", "FY25", "FY24"],
    "rev_mix_rows": [{{"label": "...", "vals": ["...", "...", "...", "..."], "badge": "...", "badge_tone": "blue", "is_total": false}}],
    "rev_mix_ref": "RHP p...", "geo_note": "...",
    "geo_mix": [{{"period": "FY24", "export_pct": 0.0, "domestic_pct": 100.0}}],
    "top1_customer_pct": null, "top5_customer_pct": null, "top10_customer_pct": null,
    "repeat_customer_pct": null, "top10_supplier_pct": null, "imported_rm_pct": null,
    "capacity_note": "ડૅશ્ડ લાઈન = 85% બેન્ચમાર્ક",
    "capacity_rows": [{{"unit_name": "...", "capacity_label": "...", "prev_fy_label": "FY25", "prev_fy_pct": 0.0, "latest_label": "FY26", "latest_pct": 0.0}}],
    "objects": [{{"title": "...", "amount_cr": 0.0, "share_pct": 0.0, "detail": "...", "color": "#0A0F1C"}}],
    "shareholding": {{"promoter_pre_pct": 0.0, "pg_pre_pct": 0.0, "public_pre_pct": 0.0, "promoter_post_pct": null, "pg_post_pct": null, "public_post_pct": null, "promoters_summary": ["નામ (હોદ્દો, ઉંમર) — અનુભવ"]}},
    "order_book_note": "..."
  }},
  "industry": {{
    "source_note": "...", "unit_label": "₹ હજાર કરોડ", "global_note": "...",
    "tam_bars": [{{"name": "...", "base_label": "...", "base_val": 0.0, "forecast_label": "...", "forecast_val": 0.0, "cagr_pct": 0.0, "highlight": true}}],
    "drivers": [{{"headline": "...", "detail": "...", "tint": "blue"}}],
    "rhp_peer_pe_low": null, "rhp_peer_pe_high": null, "rhp_peer_pe_avg": null, "seasonality_warning": "..."
  }}
}}"""

PROMPT_FORENSIC_DEEP = """તમે SEBI IPO Forensic Investigator છો (Step 2 — Deep Audit).
નીચે તમને બે વસ્તુ આપી છે:
1. Step 1 માંથી Python-વેરિફાઈડ આંકડા અને Accounting Cross-Check પરિણામો:
{facts_json}

2. RHP ના Related Party, Auditor EoM, CARO, Bank Stock Statements, Contingent Liabilities અને Receivables Ageing પાનાંઓ (`[PAGE X]` સાથે!):
{forensic_text}

**3 ઊંડા ફોરેન્સિક પ્રશ્નોના પુરાવા-આધારિત જવાબો** ગુજરાતીમાં આપો (દરેક સાથે exact **`source_page`** દા.ત. `"p.214"` મૂકો!):
1. નફો (PAT) સામે રોકડ પ્રવાહ (CFO) કેમ ઓછો/વધુ છે? (Receivables/Inventory/LC કારણો!)
2. IPO પહેલાં આવક કે માર્જિનમાં અચાનક ઉછાળો / અન્ય આવક / Forex / One-off આઈટમ છે?
3. Related Party (RPT) નિર્ભરતા, બેંક સ્ટોક-સ્ટેટમેન્ટ તફાવત, CARO ખામી કે લોન/પ્લેજ જોખમ શું છે?

ફક્ત માન્ય JSON આપો:
{{
  "red_flags": [
    {{"badge": "FORENSIC 1", "title": "...", "body": "...", "tone": "red", "source_page": "p.XX"}},
    {{"badge": "FORENSIC 2", "title": "...", "body": "...", "tone": "red", "source_page": "p.XX"}},
    {{"badge": "FORENSIC 3", "title": "...", "body": "...", "tone": "amber", "source_page": "p.XX"}}
  ]
}}"""

PROMPT_B = """તમે સિનિયર ફોરેન્સિક ચાર્ટર્ડ એકાઉન્ટન્ટ છો. આ {doc_type} ના **Restated Financials + Balance Sheet + Cash Flow + KPIs + Listed Peers + Debt Schedule** પાનાં (`[EXTRACTED TABLES]` Markdown કોષ્ટક સહિત!) વાંચીને **ફક્ત માન્ય JSON** આપો.
નિયમો (અત્યંત સખત!):
- બધા આંકડા **₹ કરોડ (Cr)** માં કન્વર્ટ કરો (`₹ Mn ÷ 10`, `₹ Lakh ÷ 100`). **એક પણ લાઈન આઈટમ (`total_liabilities_cr` સહિત!) છોડશો નહીં અને જો કોઈ આંકડો PDF માં ન મળે તો `null` મૂકો (`0.0` ફક્ત ત્યારે જ મૂકો જ્યારે PDF માં ખરેખર શૂન્ય/ડૅશ હોય!).**
- `cogs_cr` = Cost of materials + **Purchases of stock-in-trade** + **Changes in inventories** (બધા 3 ઉમેરો, ચિહ્ન સાથે! Trading/Food/Agri કંપનીઓમાં Purchases of stock-in-trade ક્યારેય ભૂલશો નહીં!).
- `ebitda_cr` = **Operating EBITDA (Other Income વગર!)** = `PBT − Other Income + Finance Cost + D&A`.
- જો કંપનીમાં **Excise duty and fees** હોય (દા.ત. breweries/liquor), તો **`excise_duty_cr`** માં મૂકો.
- જો **Share of profit/(loss) in Associates / JV** હોય, તો **`share_of_associates_cr`** માં મૂકો (profit = positive, loss = negative).
- `total_debt_cr` = **Non-current Borrowings + Current Borrowings** (દરેક વર્ષ — Stub, FY26, FY25, FY24 — માટે અચૂક બંનેનો સરવાળો કાઢો! ફક્ત તાજા વર્ષ માટે જ નહીં!).
- કૌંસમાં `(12.3)` = **`-12.3`** (નેગેટિવ)!
- દરેક `periods` row માં **`page_ref`** (`"p.97"`) અને દરેક `red_flags` માં **`source_page`** (`"p.129"`) લખો!
- `periods` સૌથી નવો સમયગાળો **પ્રથમ** રાખો (Q1 Stub `is_stub=true, days=91`; H1 Stub `is_stub=true, days=183`; પૂર્ણ FY `is_stub=false, days=365`).
- `capex_cr` = Purchase of PPE/CWIP હકારાત્મક સંખ્યા.
- `financials.red_flags` માં **બરાબર 3** ઊંડા ફોરેન્સિક પોઈન્ટ્સ ગુજરાતીમાં (CFO vs PAT, Pre-IPO જમ્પ / વર્કિંગ કેપિટલ, Other Income/Forex/LC/Bank stock mismatch).
- `kpis.sector_kpis` માં **4** સેક્ટર-સ્પેસિફિક KPI કાર્ડ્સ.
- `peers.peers` માં RHP ના **બધા લિસ્ટેડ પીયર્સ** (`name`, `ticker_note`, `fy_rev_cr`, `cagr_text`, `margins_text`, `roe_roce_text`, `de_ratio`, `rhp_pe`, `is_closest`, `is_outlier`).
- `debt_repayments` માં Object 2 / Bridge loan ચૂકવણીની exact `amount_cr` અને `interest_rate_pct`!

JSON Schema:
{{
  "financials": {{
    "basis_note": "Consolidated / Standalone • RHP",
    "periods": [{{"label": "FY26", "days": 365, "is_stub": false, "revenue_cr": null, "other_income_cr": null, "cogs_cr": null, "employee_cr": null, "other_exp_cr": null, "excise_duty_cr": null, "ebitda_cr": null, "da_cr": null, "finance_cost_cr": null, "share_of_associates_cr": null, "pbt_cr": null, "tax_cr": null, "pat_cr": null, "net_worth_cr": null, "total_debt_cr": null, "total_liabilities_cr": null, "cash_and_bank_cr": null, "total_assets_cr": null, "inventories_cr": null, "receivables_cr": null, "payables_cr": null, "lc_acceptances_cr": null, "cfo_cr": null, "capex_cr": null, "roe_reported_pct": null, "roce_reported_pct": null, "fixed_asset_turnover": null, "current_ratio": null, "dscr": null, "page_ref": "p.XX"}}],
    "footnote": "...", "nov_debt_note": "...",
    "red_flags": [{{"badge": "RED FLAG 1", "title": "...", "body": "...", "tone": "red", "source_page": "p.XX"}}]
  }},
  "kpis": {{"sector_kpis": [{{"label": "...", "value": "...", "note": "...", "tint": "blue"}}], "wc_note": "...", "kpi_footnote": "..."}},
  "peers": {{"rhp_ref": "RHP p...", "peers": [{{"name": "...", "ticker_note": "...", "fy_rev_cr": "₹... Cr", "cagr_text": "...% / ...%", "margins_text": "...% / ...%", "roe_roce_text": "...% / ...%", "de_ratio": "0.00x", "de_tone": "plain", "rhp_pe": "00.0x", "is_outlier": false, "is_closest": false}}], "transparency_note": "..."}},
  "debt_repayments": [{{"source": "...", "amount_cr": 0.0, "interest_rate_pct": 8.5, "note": "...", "is_capitalized_cwip": false}}]
}}"""

PROMPT_C = """તમે SEBI IPO Risk & Governance Auditor છો. આ {doc_type} ના **Risk Factors + Litigation + Contingent Liabilities + RPT + Audit Notes** વાંચીને **ફક્ત માન્ય JSON** આપો.
નિયમો (ગુજરાતીમાં ઊંડું વિશ્લેષણ!):
- `moats`: **બરાબર 5** વાસ્તવિક બિઝનેસ તાકાત (`M1`..`M5`, `tone`: blue/black/green) — માર્કેટિંગ વાક્યો નહીં, નક્કર આંકડા/લાયસન્સ/અનુભવ સાથે!
- `risks`: **બરાબર 7** કંપની-સ્પેસિફિક જોખમો (`R1`..`R7`, `tone`: red/amber/slate) — exact ₹ Cr / % / Risk Factor નંબર / બેંક સ્ટોક તફાવત / ટેક્સ/DRI/લીઝ/RPT/કોન્સન્ટ્રેશન સાથે!
- `liabilities`: **3–4** બાર્સ (`Contingent Liabilities`, `Direct + Indirect Tax કેસ`, `Capital Commitments`, `BGs / LCs`) **₹ કરોડમાં** (`₹ Mn ÷ 10`, `₹ Lakh ÷ 100`).
- `promoter_check_note`: ક્રિમિનલ / SEBI / struck-off કંપનીઓનું સ્પષ્ટ સ્ટેટસ.

JSON Schema:
{{
  "moats": [{{"code": "M1", "title": "...", "body": "...", "tone": "blue"}}],
  "risks": [{{"code": "R1", "title": "...", "body": "...", "tone": "red"}}],
  "liabilities": [{{"label": "Contingent Liabilities", "amount_cr": 0.0, "pct_of_nw": null, "note": "...", "color": "#059669"}}],
  "promoter_check_note": "..."
}}"""

PROMPT_D = """તમે BRLM (Lead Manager) Track Record વિશ્લેષક છો. આ {doc_type} ના **"Price Information of Past Issues" / "Summary Statement of Disclosure"** પાનાંઓમાંથી **છેલ્લા 10 (અથવા બધા ઉપલબ્ધ) IPOs** કાઢીને **ફક્ત માન્ય JSON** આપો.
નિયમો:
- `ipos` માં દરેક કંપનીનું `name`, `issue_price` (float ₹), `open_price` (**Listing Day Open Price** float ₹), `d30_pct` (30th day % change, float or null), `d90_pct` (90th day %), `d180_pct` (180th day %).
- જો % કૌંસમાં `(28.90)%` કે `-28.90%` હોય તો `-28.90` મૂકો!
- `pricing_habit_body` અને `case_study_body` ગુજરાતીમાં.

JSON Schema:
{{
  "name": "BRLM Company Name",
  "total_3yr_ipos": null,
  "yearly_breakdown": "FY25: X | FY26: Y | FY27: Z",
  "ipos": [{{"name": "...", "issue_price": 100.0, "open_price": 105.0, "d30_pct": 0.0, "d90_pct": null, "d180_pct": null, "highlight": false, "note": ""}}],
  "pricing_habit_title": "પ્રાઈસિંગ ટેવ (Pricing Habit)",
  "pricing_habit_body": "...",
  "case_study_title": "રસપ્રદ સરખામણી",
  "case_study_body": "..."
}}"""

PROMPT_A2_IND = """તમે સિનિયર સેક્ટર & ક્રેડિટ રિસર્ચ વિશ્લેષક છો. આ {doc_type} ના **Industry Overview / Market Size / Growth Drivers / Credit Rating** પાનાં વાંચીને **ફક્ત માન્ય JSON** આપો.
નિયમો:
- બધું વર્ણન શુદ્ધ **ગુજરાતી લિપિ** માં.
- `industry.tam_bars` માં **2 થી 3** મુખ્ય માર્કેટ સેગમેન્ટના TAM/CAGR બાર્સ (દા.ત. ગ્લોબલ માર્કેટ, ઇન્ડિયા માર્કેટ, કંપનીનું મુખ્ય ફોકસ સેગમેન્ટ — exact Base & Forecast value, unit_label, અને exact CAGR %!).
- `industry.drivers` માં **બરાબર 4** નક્કર ગ્રોથ ડ્રાઈવર્સ (આંકડા/નીતિ/PLI/એક્સપોર્ટ માંગ સાથે!).
- જો પાનાંમાં **Credit Rating** (CRISIL/CARE/ICRA/ACUITE) હોય તો `credit_rating` માં exact રેટિંગ આપો (દા.ત. `CARE BBB+; Stable / CARE A2`), નહીંતર `null`.
- જો **Industry Consultant** (CareEdge / Frost & Sullivan / CRISIL / Technopak / D&B) હોય તો `industry_consultant` માં આપો.

JSON Schema:
{{
  "credit_rating": null,
  "industry_consultant": null,
  "industry": {{
    "source_note": "દા.ત. CareEdge Research (RHP)",
    "unit_label": "USD અબજ અથવા ₹ હજાર કરોડ",
    "global_note": "2030F",
    "tam_bars": [{{"name": "ગ્લોબલ / ઇન્ડિયા / સેગમેન્ટ", "base_label": "FY25: $X Bn", "base_val": 100.0, "forecast_label": "2030F: $Y Bn", "forecast_val": 140.0, "cagr_pct": 6.5, "highlight": true}}],
    "drivers": [{{"headline": "ડ્રાઈવર 1", "detail": "આંકડાકીય વિગત", "tint": "blue"}}],
    "rhp_peer_pe_low": null,
    "rhp_peer_pe_high": null,
    "rhp_peer_pe_avg": null,
    "seasonality_warning": "સીઝનાલિટી / સરકારી નીતિ / કાચા માલના ભાવની ચેતવણી"
  }}
}}"""

PROMPT_VERDICT = """તમે સિનિયર Indian IPO Equity Strategist છો. નીચેના **Python દ્વારા 100% વેરિફાઈ થયેલા આંકડા** વાંચીને **ફક્ત માન્ય JSON** માં ગુજરાતી **Final Verdict** બનાવો.
કડક નિયમો:
- કોઈ આંકડો જાતે બદલશો નહીં — જે નીચે આપ્યો છે એ જ ટાંકો!
- **ક્યારેય** `cum_cfo_cr`, `cum_cfo_pat_pct`, `pe_fy_post`, `post_mcap_cr` જેવા અંદરના અંગ્રેજી JSON કી-નામ ન લખો — શુદ્ધ ગુજરાતીમાં ("સંચિત CFO", "સંચિત CFO/PAT", "FY26 Post P/E") લખો!
- **ફક્ત શુદ્ધ ગુજરાતી લિપિ** (હિન્દી/બંગાળી/અરબી અક્ષરો બિલકુલ નહીં!) અને સ્કોરમાં ફક્ત અંગ્રેજી આંકડા (`7.5 / 10`, `4.0 / 10` — ક્યારેય `৭.૫` નહીં!).
- `tone` સ્કોર મુજબ આપો: `>= 7.5` → `"green"`, `5.0–7.4` → `"amber"`, `< 5.0` → `"red"`.

કંપની અને ચકાસેલા આંકડા:
{facts_json}

JSON Schema:
{{
  "short_term_badge": "ઓછો પોપ / સારો પોપ / વોચ કરો",
  "short_term_bullets": ["GMP & સબસ્ક્રિપ્શન", "પીયર વેલ્યુએશન & BRLM", "ટૂંકા ગાળાની વ્યૂહરચના"],
  "long_term_badge": "Execution / આકર્ષક / સાવચેતી",
  "long_term_bullets": ["મુખ્ય ગ્રોથ ટ્રિગર", "ઓવરહેંગ / લોક-ઈન", "મુખ્ય શરત / જોખમ"],
  "debt_footnote": "વ્યાજ-બચત અંગે સ્પષ્ટ નોંધ",
  "verdict_headline": "સ્પષ્ટ ચુકાદો (ગુજરાતીમાં)",
  "verdict_sub": "ટૂંકા ગાળા vs લાંબા ગાળા માટે 1-લાઈન માર્ગદર્શન",
  "verdict_pill": "🟡 CAUTIOUS / SELECTIVE",
  "verdict_tone": "amber",
  "reasons": [
    {{"title": "કારણ 1", "body": "...", "color": "#FCA5A5"}},
    {{"title": "કારણ 2", "body": "...", "color": "#FCD34D"}},
    {{"title": "કારણ 3", "body": "...", "color": "#6EE7B7"}}
  ],
  "scoreboard": [
    {{"label": "બિઝનેસ & ગ્રોથ", "score": "7.5 / 10", "tone": "green"}},
    {{"label": "કેશ & ફોરેન્સિક", "score": "4.0 / 10", "tone": "red"}},
    {{"label": "વેલ્યુએશન", "score": "6.0 / 10", "tone": "amber"}},
    {{"label": "એન્કર બુક", "score": "4.5 / 10", "tone": "red"}},
    {{"label": "BRLM & લિસ્ટિંગ", "score": "6.0 / 10", "tone": "dark"}}
  ]
}}"""


def _apply_overrides(data: dict[str, Any], overrides: dict[str, Any], det_facts: dict[str, Any] | None = None) -> None:
    snap = data.setdefault("snapshot", {})
    det_facts = det_facts or {}
    for k in ("price_band_low", "price_band_high", "lot_size", "fresh_issue_cr", "ofs_amount_cr", "total_issue_cr", "allotment_date_iso"):
        val = overrides.get(k)
        if val not in (None, "", 0):
            snap[k] = val
    if overrides.get("gmp_text"):
        snap["gmp_text"] = overrides["gmp_text"]
        # Clear any old auto-parsed gmp_value so calculations.py re-parses the manual gmp_text accurately
        snap["gmp_value"] = None
    # Never let the UI dropdown's default "DRHP" / "Mainboard" overwrite a deterministically detected "RHP" / "SME"!
    if overrides.get("category") and not det_facts.get("category"):
        snap["category"] = overrides["category"]
    if overrides.get("document_type") and not det_facts.get("document_type"):
        snap["document_type"] = overrides["document_type"]
    if overrides.get("company_name"):
        snap.setdefault("company_name_en", overrides["company_name"])


def _merge_screener_peers(data: dict[str, Any], live_rows: list[dict[str, Any]]) -> None:
    if not live_rows:
        return
    peers = data.setdefault("peers", {}).setdefault("peers", [])
    pe_vals: list[float] = []
    pb_vals: list[float] = []
    ev_vals: list[float] = []
    for pr in peers:
        pn = str(pr.get("name") or "")
        if not pn:
            continue
        matched_lr = None
        for lr in live_rows:
            q = str(lr.get("query_name") or "")
            m = str(lr.get("matched_name") or "")
            if _hit_matches_query(pn, m) or _hit_matches_query(pn, q):
                matched_lr = lr
                break
        if matched_lr:
            if matched_lr.get("mcap_cr") is not None:
                pr["live_mcap_cr"] = f"₹{matched_lr['mcap_cr']:,.0f} Cr"
            if matched_lr.get("pe") is not None and matched_lr["pe"] > 0:
                pr["live_pe"] = round(matched_lr["pe"], 1)
                pr["live_pe_text"] = f"~{matched_lr['pe']:.1f}x"
                pr["live_pe_tone"] = "green" if matched_lr["pe"] < 20 else ("red" if matched_lr["pe"] > 50 else "plain")
            if matched_lr.get("pb") is not None:
                pr["pb_ratio"] = f"~{matched_lr['pb']:.1f}x"
            if matched_lr.get("ev_ebitda") is not None and matched_lr["ev_ebitda"] > 0:
                pr["ev_ebitda"] = f"~{matched_lr['ev_ebitda']:.1f}x"
            if matched_lr.get("sales_cagr_3y") is not None or matched_lr.get("pat_cagr_3y") is not None:
                sc = f"{matched_lr['sales_cagr_3y']:.0f}%" if matched_lr.get("sales_cagr_3y") is not None else "NA"
                pc = f"{matched_lr['pat_cagr_3y']:.0f}%" if matched_lr.get("pat_cagr_3y") is not None else "NA"
                cur_cagr = str(pr.get("cagr_text") or "").upper()
                if not cur_cagr or "N/A" in cur_cagr or "N.A" in cur_cagr or cur_cagr.strip() in ("NA", "-", "—"):
                    pr["cagr_text"] = f"{sc} / {pc} (3Y)"
            if matched_lr.get("de_ratio") is not None and (not pr.get("de_ratio") or pr.get("de_ratio") in ("NA", "N/A")):
                pr["de_ratio"] = f"{matched_lr['de_ratio']:.2f}x"
                pr["de_tone"] = "green" if matched_lr["de_ratio"] <= 0.25 else ("red" if matched_lr["de_ratio"] >= 1.5 else "plain")
            if matched_lr.get("symbol") and not pr.get("ticker_note"):
                pr["ticker_note"] = f"NSE: {matched_lr['symbol']}"
        # Recompute averages cleanly across ALL updated non-outlier peers
        if not pr.get("is_outlier"):
            if pr.get("live_pe") and pr["live_pe"] > 0:
                pe_vals.append(float(pr["live_pe"]))
            m_pb = re.search(r"(\d+(?:\.\d+)?)", str(pr.get("pb_ratio") or ""))
            if m_pb:
                pb_vals.append(float(m_pb.group(1)))
            m_ev = re.search(r"(\d+(?:\.\d+)?)", str(pr.get("ev_ebitda") or ""))
            if m_ev:
                ev_vals.append(float(m_ev.group(1)))
    ind = data.setdefault("industry", {})
    if pe_vals:
        ind["live_peer_pe_avg"] = round(sum(pe_vals) / len(pe_vals), 1)
    if pb_vals:
        ind["live_pb_range"] = f"~{min(pb_vals):.1f}x – {max(pb_vals):.1f}x"
    if ev_vals:
        ind["live_ev_ebitda_range"] = f"~{min(ev_vals):.1f}x – {max(ev_vals):.1f}x"


def enrich_missing_from_internet(data: dict[str, Any], api_key: str, model: str, pdf_path: str | None = None) -> dict[str, Any]:
    """Universal free internet gap-filler: fills ANY field missing after DRHP/RHP extraction."""
    snap = data.setdefault("snapshot", {})
    co_name = snap.get("company_name_en") or ""
    sector_hint = snap.get("subtitle_gu") or ""

    # Apply deterministic SEBI facts FIRST (overrides fake ISIN, wrong QIB %, missing pre-IPO shares, wrong unit/share count!)
    if pdf_path:
        det_extra = extract_deterministic_facts(pdf_path)
        apply_deterministic_facts(data, det_extra)
        if det_extra.get("pre_ipo_shares_cr") and not snap.get("pre_ipo_shares_cr"):
            snap["pre_ipo_shares_cr"] = det_extra["pre_ipo_shares_cr"]
        biz_sec = data.setdefault("business", {})
        for ck in ("top10_customer_pct", "top5_customer_pct"):
            if det_extra.get(ck) and biz_sec.get(ck) is None:
                biz_sec[ck] = det_extra[ck]

    # 1. Groww + RHP Cover Regex + IPOMaster GMP
    live_ipo = fetch_all_live_ipo_info(co_name, pdf_path)
    gmp_info = fetch_ipomaster_gmp(co_name)
    if gmp_info:
        live_ipo.update(gmp_info)
    bad_gmp_pat = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|202\d)\b", re.I)
    for fk in (
        "document_type", "category", "cin", "isin", "face_value",
        "price_band_low", "price_band_high", "lot_size",
        "fresh_shares_cr", "ofs_shares_cr", "total_shares_cr",
        "total_issue_cr", "allotment_date_iso",
        "gmp_value", "gmp_text", "subscription_status_gu", "timeline",
    ):
        if live_ipo.get(fk) not in (None, "", []):
            if fk == "gmp_text":
                existing_g = str(snap.get("gmp_text") or "")
                # Keep user-provided/clean GMP unless empty, NA, or corrupted with a date!
                if existing_g and "NA" not in existing_g and not bad_gmp_pat.search(existing_g) and not gmp_info.get("gmp_text"):
                    continue
            snap[fk] = live_ipo[fk]
    if live_ipo.get("fresh_shares_cr"):
        snap["fresh_issue_cr"] = None
    if live_ipo.get("ofs_shares_cr"):
        snap["ofs_amount_cr"] = None
    if live_ipo.get("registrar_name") and (not snap.get("registrar_name") or snap.get("registrar_name") == "NA"):
        snap["registrar_name"] = live_ipo["registrar_name"]

    # 1.5 Fetch REAL T-1 Anchor Book automatically from Transique Advisors when missing!
    if not (data.get("anchor") or {}).get("investors"):
        anch_live = fetch_transique_anchor_book(co_name, snap.get("price_band_high"))
        if anch_live.get("investors"):
            prev_anch = data.get("anchor") or {}
            # Preserve existing unlock dates (computed from allotment_date_iso) if already populated
            for keep_k in ("unlock_30d_date", "unlock_90d_date"):
                if prev_anch.get(keep_k) and "TBD" not in str(prev_anch[keep_k]):
                    anch_live[keep_k] = prev_anch[keep_k]
            anch_live.pop("source", None)
            data["anchor"] = anch_live

    # 2. Enrich existing RHP peers via Screener.in (MCap, P/E, P/B, EV/EBITDA, 3Y CAGR, D/E)
    peers_sec = data.setdefault("peers", {})
    rhp_peer_names = [p.get("name", "") for p in peers_sec.get("peers", []) if p.get("name")]
    if rhp_peer_names:
        scr_rows = fetch_peers_live(rhp_peer_names, 6)
        _merge_screener_peers(data, scr_rows)

    # 3. Collect missing fields + fetch Google News RSS / Bing RSS + Missing True Listed Peers!
    missing_fields: list[str] = []
    if not snap.get("credit_rating") or snap.get("credit_rating") in ("NA", "N/A"):
        missing_fields.append("credit_rating")
    if not snap.get("industry_consultant") or snap.get("industry_consultant") in ("NA", "N/A"):
        missing_fields.append("industry_consultant")
    if not (peers_sec.get("missing_peers") or []):
        missing_fields.append("missing_peers")
    if not (data.get("anchor") or {}).get("investors") and not (data.get("anchor") or {}).get("quality_notes"):
        missing_fields.append("anchor_note")

    if missing_fields and api_key:
        snippets = fetch_web_rss_snippets(co_name, sector_hint)
        filled = fill_missing_via_internet_ai(
            api_key, model, co_name, sector_hint, rhp_peer_names, missing_fields, snippets
        )
        if filled.get("credit_rating") and (not snap.get("credit_rating") or snap.get("credit_rating") == "NA"):
            snap["credit_rating"] = str(filled["credit_rating"])
        if filled.get("industry_consultant") and (not snap.get("industry_consultant") or snap.get("industry_consultant") == "NA"):
            snap["industry_consultant"] = str(filled["industry_consultant"])
        if filled.get("anchor_note"):
            anch = data.setdefault("anchor", {})
            notes = anch.setdefault("quality_notes", [])
            if filled["anchor_note"] not in notes:
                notes.append(str(filled["anchor_note"]))
        # Fetch REAL live Screener.in stats for missing true peers!
        mp_names = [str(x).strip() for x in (filled.get("missing_peer_names") or []) if str(x).strip()]
        # Exclude peers already in RHP table
        existing_low = [n.lower() for n in rhp_peer_names] + [co_name.lower()]
        mp_filtered = [m for m in mp_names if not any(m.lower().split()[0] in ex for ex in existing_low)]
        if mp_filtered:
            mp_live = fetch_peers_live(mp_filtered, 4)
            profiles = filled.get("missing_peer_profiles") or {}
            mp_rows = []
            for lr in mp_live:
                nm = lr.get("matched_name") or lr.get("query_name")
                prof = ""
                nm_l = nm.lower()
                # Exact full match first, then distinctive first word (avoids Kohinoor copying L T Foods!)
                for pk, pv in profiles.items():
                    pk_l = pk.lower().strip()
                    if pk_l and (pk_l in nm_l or nm_l in pk_l):
                        prof = str(pv)
                        break
                if not prof:
                    for pk, pv in profiles.items():
                        tok = pk.lower().split()[0]
                        if tok and len(tok) >= 4 and tok == nm_l.split()[0]:
                            prof = str(pv)
                            break
                mp_rows.append({
                    "name": nm,
                    "live_mcap": f"₹{lr['mcap_cr']:,.0f} Cr" if lr.get("mcap_cr") is not None else "NA",
                    "live_pe": f"~{lr['pe']:.1f}x" if lr.get("pe") is not None else "NA",
                    "ev_ebitda": f"~{lr['ev_ebitda']:.1f}x" if lr.get("ev_ebitda") is not None else "NA",
                    "pb_ratio": f"~{lr['pb']:.1f}x" if lr.get("pb") is not None else "NA",
                    "profile": prof or f"3Y CAGR: {lr.get('sales_cagr_3y', 'NA')}% / {lr.get('pat_cagr_3y', 'NA')}%",
                })
            if mp_rows:
                peers_sec["missing_peers"] = mp_rows

    if gmp_info.get("no_anchor_confirmed"):
        snap["qib_pct"] = min(float(snap.get("qib_pct") or 1.0), 1.0)
    return data


def synthesize_verdict(report_obj: IPOReportData, api_key: str, model: str) -> dict[str, Any]:
    """Synthesizes Page 10 Verdict, Short/Long-term bullets & Scoreboard from EXACT Python-computed + live facts."""
    anch = report_obj.anchor
    anchor_summary = {
        "available": anch.available,
        "total_amount_cr": anch.total_amount_cr,
        "investor_count": anch.investor_count,
        "domestic_mf_pct": anch.domestic_mf_pct,
        "fii_fpi_pct": anch.fii_sovereign_pct,
        "aif_pct": anch.aif_pct,
        "quality_notes": anch.quality_notes,
    }
    facts = {
        "company": report_obj.snapshot.company_name_en,
        "category": report_obj.snapshot.category,
        "price_band": f"{report_obj.snapshot.price_band_low}-{report_obj.snapshot.price_band_high}",
        "total_issue_cr": report_obj.snapshot.total_issue_cr,
        "fresh_cr": report_obj.snapshot.fresh_issue_cr,
        "ofs_cr": report_obj.snapshot.ofs_amount_cr,
        "post_mcap_cr": report_obj.computed.get("ipo", {}).get("post_mcap_cr"),
        "valuation": report_obj.computed.get("valuation"),
        "cagr": report_obj.computed.get("cagr"),
        "debt_saving": report_obj.computed.get("debt_saving"),
        "brlm_stats": report_obj.computed.get("brlm"),
        "live_peer_pe_avg": report_obj.industry.live_peer_pe_avg,
        "rhp_peer_pe_avg": report_obj.industry.rhp_peer_pe_avg,
        "moat_titles": [m.title for m in report_obj.moat_risks.moats],
        "risk_titles": [r.title for r in report_obj.moat_risks.risks],
        "gmp": report_obj.snapshot.gmp_text,
        "subscription_and_listing": report_obj.snapshot.subscription_status_gu,
        "anchor_book": anchor_summary,
        "fixed_python_scorecard": report_obj.computed.get("scorecard"),
    }
    return _call_gemini_json(
        api_key, model, PROMPT_VERDICT.format(facts_json=json.dumps(facts, ensure_ascii=False)), "Verdict", 35.0
    )


def run_analysis_job(
    report_id: str,
    pdf_path: str,
    category: str,
    doc_type: str,
    company_hint: str,
    model_name: str,
    overrides: dict[str, Any],
) -> None:
    job_start = time.time()
    clear_cancel(report_id)
    try:
        api_key = _get_api_key()
        if not api_key:
            raise RuntimeError("Gemini API Key સેટ નથી! 'સેટિંગ્સ' માં GEMINI_API_KEY સેવ કરો.")
        model = model_name or get_setting("default_model") or DEFAULT_MODEL
        today = datetime.now()
        today_str = today.strftime("%B %d, %Y")
        months_gu = {1:"જાન્યુઆરી",2:"ફેબ્રુઆરી",3:"માર્ચ",4:"એપ્રિલ",5:"મે",6:"જૂન",7:"જુલાઈ",8:"ઓગસ્ટ",9:"સપ્ટેમ્બર",10:"ઓક્ટોબર",11:"નવેમ્બર",12:"ડિસેમ્બર"}
        today_gu = f"{today.day} {months_gu[today.month]} {today.year}"

        # STEP 0: TOC-Aware Table-Enriched PyMuPDF Extraction + Deterministic SEBI Fact Detection
        t0 = time.time()
        analysis_mode = str(overrides.get("analysis_mode") or "fast").lower()
        if analysis_mode not in ("fast", "deep"):
            analysis_mode = "fast"
        mode_lbl = "DEEP (TOC + Tables + Forensic)" if analysis_mode == "deep" else "FAST (Tables + Cross-Check)"
        update_report(report_id, status="processing", progress=10, stage_message=f"⚡ {mode_lbl}: TOC + Tables + SEBI ફેક્ટ્સ કઢાઈ રહ્યા છે...")
        det_facts = extract_deterministic_facts(pdf_path)
        pk = extract_drhp_packets_v2(pdf_path, mode=analysis_mode)
        training_rules = format_training_block(det_facts)
        # Auto-respect detected category (SME vs Mainboard) & doc type (DRHP vs RHP) if clear
        if det_facts.get("category") == "SME":
            category = "SME"
        if det_facts.get("document_type") in ("DRHP", "RHP"):
            doc_type = det_facts["document_type"]
        _log(
            f"[{report_id}] Mode={analysis_mode} TOC={list(pk.toc_map.keys())} Tables={pk.table_pages_parsed} | "
            f"DetFacts={ {k:v for k,v in det_facts.items() if k not in ('doc_date',)} } | "
            f"Packets in {time.time()-t0:.2f}s | A={len(pk.packet_biz):,} B={len(pk.packet_fin):,} C={len(pk.packet_risk):,} D={len(pk.packet_brlm):,}"
        )
        if pk.is_scanned:
            raise RuntimeError("આ PDF scanned image છે (searchable text નથી). હાલમાં text-based DRHP/RHP PDF સપોર્ટેડ છે.")

        update_report(
            report_id,
            progress=22,
            stage_message=f"⚡ 6 સમાંતર AI + Live Workers (unit={det_facts.get('financial_unit')}) ચાલુ...",
        )

        # Build 5 focused PDF prompts (A1-Biz + A2-Ind split!) WITH universal training rules + exact detected unit!
        pa = training_rules + "\n" + PROMPT_A.format(doc_type=doc_type, total_pages=pk.total_pages, category=category, today_str=today_str, today_gu=today_gu) + "\n\n" + pk.packet_biz
        pa2 = training_rules + "\n" + PROMPT_A2_IND.format(doc_type=doc_type) + "\n\n" + pk.packet_ind
        pb = training_rules + "\n" + PROMPT_B.format(doc_type=doc_type) + "\n\n" + pk.packet_fin
        pc = training_rules + "\n" + PROMPT_C.format(doc_type=doc_type) + "\n\n" + pk.packet_risk
        pd = PROMPT_D.format(doc_type=doc_type) + "\n\n" + pk.packet_brlm

        peer_list_guess = [x.strip() for x in pk.peer_hint.split(",") if x.strip() and (pk.company_hint.split()[0].lower() not in x.lower() if pk.company_hint else True)]

        # STEP 1: RUN ALL 7 WORKERS IN PARALLEL (5 Gemini PDF Workers + Live Screener Peers + Live Groww/GMP IPO Fetcher!)
        res_a: dict[str, Any] = {}
        res_a2: dict[str, Any] = {}
        res_b: dict[str, Any] = {}
        res_c: dict[str, Any] = {}
        res_d: dict[str, Any] = {}
        live_screener: list[dict[str, Any]] = []
        live_ipo: dict[str, Any] = {}

        with concurrent.futures.ThreadPoolExecutor(max_workers=7) as ex:
            fa = ex.submit(_call_gemini_json, api_key, model, pa, "A-Biz", 90.0)
            fa2 = ex.submit(_call_gemini_json, api_key, model, pa2, "A2-Ind", 65.0)
            fb = ex.submit(_call_gemini_json, api_key, model, pb, "B-Fin", 95.0)
            fc = ex.submit(_call_gemini_json, api_key, model, pc, "C-Risk", 80.0)
            fd = ex.submit(_call_gemini_json, api_key, model, pd, "D-BRLM", 70.0)
            fe = ex.submit(fetch_peers_live, peer_list_guess, 6)
            ff = ex.submit(fetch_all_live_ipo_info, pk.company_hint or company_hint, pdf_path)

            for name, fut in (("A-Biz", fa), ("A2-Ind", fa2), ("B-Fin", fb), ("C-Risk", fc), ("D-BRLM", fd), ("E-Live", fe), ("F-IPO", ff)):
                try:
                    val = fut.result(timeout=105)
                    if name == "A-Biz":
                        res_a = val
                    elif name == "A2-Ind":
                        res_a2 = val
                    elif name == "B-Fin":
                        res_b = val
                    elif name == "C-Risk":
                        res_c = val
                    elif name == "D-BRLM":
                        res_d = val
                    elif name == "E-Live":
                        live_screener = val or []
                        _log(f"Worker E-Live (Screener.in) fetched {len(live_screener)} peers!")
                    elif name == "F-IPO":
                        live_ipo = val or {}
                        _log(f"Worker F-IPO (Groww/GMP/Cover) fetched keys: {list(live_ipo.keys())}")
                except Exception as err:
                    _log(f"Worker {name} error (non-fatal if others OK): {err}")

        if not res_a and not res_b:
            raise RuntimeError("મુખ્ય PDF વિભાગો (Business & Financials) વાંચવામાં નિષ્ફળતા — ફરી પ્રયાસ કરો.")

        if _is_cancelled(report_id):
            _log(f"[{report_id}] Cancelled after Step 1 workers.")
            return

        update_report(report_id, progress=72, stage_message="બધા 7 Workers પૂર્ણ! લાઈવ પીયર આંકડા & Python ગણતરી ચાલુ...")

        # Assemble combined IPOReportData dict (prefer rich dedicated A2-Ind for industry!)
        ind_a2 = res_a2.get("industry") or {}
        ind_a1 = res_a.get("industry") or {}
        best_ind = ind_a2 if len(ind_a2.get("tam_bars") or []) >= len(ind_a1.get("tam_bars") or []) else ind_a1
        snap_init = res_a.get("snapshot") or {"company_name_en": pk.company_hint or company_hint, "company_name_gu": pk.company_hint or company_hint, "category": category, "document_type": doc_type}
        if res_a2.get("credit_rating") and (not snap_init.get("credit_rating") or snap_init.get("credit_rating") in ("NA", "N/A")):
            snap_init["credit_rating"] = res_a2["credit_rating"]
        if res_a2.get("industry_consultant") and (not snap_init.get("industry_consultant") or snap_init.get("industry_consultant") in ("NA", "N/A")):
            snap_init["industry_consultant"] = res_a2["industry_consultant"]

        merged: dict[str, Any] = {
            "analysis_mode": analysis_mode,
            "snapshot": snap_init,
            "business": res_a.get("business") or {},
            "industry": best_ind,
            "financials": res_b.get("financials") or {},
            "kpis": res_b.get("kpis") or {},
            "peers": res_b.get("peers") or {},
            "moat_risks": res_c or {},
            "anchor": {"available": False, "date_label": "T-1 Anchor Book"},
            "brlm": res_d or {"name": snap_init.get("brlm_name", "NA")},
            "verdict": {
                "debt_repayments": res_b.get("debt_repayments") or [],
                "tax_rate_pct": 25.168,
            },
        }

        # Re-fetch Screener.in for any RHP peer missed by initial guess
        rhp_peer_names = [p.get("name", "") for p in merged["peers"].get("peers", []) if p.get("name")]
        if rhp_peer_names and len(live_screener) < 2:
            live_screener = fetch_peers_live(rhp_peer_names, 6)
        _merge_screener_peers(merged, live_screener)

        # Merge Worker F-IPO (exact Cover Share Counts + Groww live Price Band/Lot/IssueSize/Timeline/GMP!)
        if live_ipo:
            snap_m = merged.setdefault("snapshot", {})
            for fk in (
                "document_type", "category", "cin", "isin", "face_value",
                "price_band_low", "price_band_high", "lot_size",
                "fresh_shares_cr", "ofs_shares_cr", "total_shares_cr",
                "total_issue_cr", "allotment_date_iso",
                "gmp_value", "gmp_text", "subscription_status_gu", "timeline",
            ):
                if live_ipo.get(fk) not in (None, "", []):
                    snap_m[fk] = live_ipo[fk]
            if live_ipo.get("registrar_name") and (not snap_m.get("registrar_name") or snap_m.get("registrar_name") == "NA"):
                snap_m["registrar_name"] = live_ipo["registrar_name"]
            # Clear bogus share-count values masquerading as ₹ Cr so calculations.py recomputes exact ₹ Cr!
            if live_ipo.get("fresh_shares_cr"):
                snap_m["fresh_issue_cr"] = None
            if live_ipo.get("ofs_shares_cr"):
                snap_m["ofs_amount_cr"] = None

        # Apply deterministic SEBI facts FIRST (overrides fake ISIN, wrong QIB %, wrong unit/share count!)
        apply_deterministic_facts(merged, det_facts)
        _apply_overrides(merged, overrides, det_facts)

        # STEP 1.5: Universal Internet Gap-Filler (IPOMaster GMP, Transique Anchor, Screener EV/EBITDA & CAGR, RSS Credit Rating, Missing True Listed Peers!)
        update_report(report_id, progress=76, stage_message="ખૂટતા આંકડા ઇન્ટરનેટ (Anchor / GMP / Screener / Missing Peers) માંથી શોધાઈ રહ્યા છે...")
        merged = enrich_missing_from_internet(merged, api_key, model, pdf_path)
        apply_deterministic_facts(merged, det_facts)
        _apply_overrides(merged, overrides, det_facts)
        merged = _sanitize_for_pydantic(merged)
        save_stage(report_id, "extract", {"det_facts": det_facts, "live_screener_count": len(live_screener), "raw": merged})

        # STEP 1.6: QA Self-Verification & Single-Worker Auto-Repair Loop!
        qa = audit_report_quality(merged)
        _log(f"[{report_id}] Initial QA score={qa['score']}/100 | gaps={qa['gaps']}")
        repair_map = {
            "retry_A_biz": (pa, lambda d: merged.update({"business": d.get("business") or merged["business"]})),
            "retry_A2_ind": (pa2, lambda d: merged.update({"industry": d.get("industry") or merged["industry"]})),
            "retry_B_fin": (pb, lambda d: merged.update({"financials": d.get("financials") or merged["financials"], "kpis": d.get("kpis") or merged["kpis"]})),
            "retry_C_risk": (pc, lambda d: merged.update({"moat_risks": d or merged["moat_risks"]})),
            "retry_D_brlm": (pd, lambda d: merged.update({"brlm": d or merged["brlm"]})),
        }
        for gap_key in qa["gaps"]:
            if _is_cancelled(report_id):
                _log(f"[{report_id}] Cancelled during QA auto-repair.")
                return
            if gap_key in repair_map:
                r_prompt, apply_fn = repair_map[gap_key]
                try:
                    update_report(report_id, progress=80, stage_message=f"QA ઓટો-રિપેર ({gap_key}) ચાલી રહ્યું છે...")
                    fixed = _call_gemini_json(api_key, model, r_prompt + "\n\nખાસ સૂચના: પહેલાંના પ્રયાસમાં આ વિભાગ ખાલી/અધૂરો રહ્યો હતો. બધી array/tables સંપૂર્ણ ભરો!", gap_key, 65.0)
                    apply_fn(fixed)
                except Exception as rep_err:
                    _log(f"[{report_id}] Auto-repair {gap_key} skipped: {rep_err}")
        merged = _sanitize_for_pydantic(merged)
        save_stage(report_id, "clean", merged)
        qa_final = audit_report_quality(merged)
        _log(f"[{report_id}] Final QA score={qa_final['score']}/100 | gaps={qa_final['gaps']}")

        # STEP 2: Deterministic Python Math + Accounting Cross-Checks!
        report_obj = compute_all_metrics(IPOReportData.model_validate(merged))
        save_stage(report_id, "validate", {"qa": qa_final, "accounting_checks": report_obj.accounting_checks})
        ac = report_obj.accounting_checks or {}
        severe_warnings = [
            w for w in (ac.get("warnings") or [])
            if "Rev" in w and "EBITDA" in w and "તફાવત" in w
        ]
        if (not ac.get("ok") and ac.get("errors")) or severe_warnings:
            issues_to_fix = (ac.get("errors") or []) + severe_warnings
            _log(f"[{report_id}] Accounting check issues -> targeted re-read: {issues_to_fix[:3]}")
            try:
                update_report(report_id, progress=81, stage_message="🧮 Accounting Cross-Check ભૂલ સુધારવા Financials ફરી વંચાઈ રહ્યા છે...")
                err_hint = "\n".join(f"- {e}" for e in issues_to_fix[:5])
                fixed_fin = _call_gemini_json(
                    api_key, model,
                    pb + f"\n\n🚨 અગાઉના પ્રયાસમાં આ Accounting Cross-Check ભૂલો/મોટા તફાવત મળ્યા હતા — `[EXTRACTED TABLES]` જોઈને `Purchases of stock-in-trade`, `Changes in inventories`, અને દરેક વર્ષના `total_debt_cr` સહિત exact ₹ Cr આંકડા આપો (અને `null` જો ન મળે):\n{err_hint}",
                    "B-Fin-Fix", 80.0,
                )
                if fixed_fin.get("financials"):
                    merged["financials"] = fixed_fin["financials"]
                    merged = _sanitize_for_pydantic(merged)
                    report_obj = compute_all_metrics(IPOReportData.model_validate(merged))
                    _log(f"[{report_id}] Post-repair accounting OK={report_obj.accounting_checks.get('ok')}")
            except Exception as ac_err:
                _log(f"[{report_id}] Accounting re-read skipped: {ac_err}")

        if _is_cancelled(report_id):
            _log(f"[{report_id}] Cancelled before Deep Forensic / Verdict.")
            return

        # STEP 2.5 (DEEP MODE ONLY): 2nd-step Forensic Auditor Pass with page citations!
        if analysis_mode == "deep" and pk.forensic_dossier:
            update_report(report_id, progress=84, stage_message="🔬 Deep Forensic Step-2: CFO/PAT, Pre-IPO જમ્પ & RPT તપાસ...")
            try:
                f_summary = {
                    "company": report_obj.snapshot.company_name_en,
                    "cagr": report_obj.computed.get("cagr"),
                    "accounting_checks": report_obj.accounting_checks,
                    "periods": [
                        {"label": p.label, "rev": p.revenue_cr, "ebitda": p.ebitda_cr, "pat": p.pat_cr, "cfo": p.cfo_cr, "nw": p.net_worth_cr, "debt": p.total_debt_cr, "assets": p.total_assets_cr}
                        for p in report_obj.financials.periods
                    ],
                }
                deep_res = _call_gemini_json(
                    api_key, model,
                    PROMPT_FORENSIC_DEEP.format(
                        facts_json=json.dumps(f_summary, ensure_ascii=False),
                        forensic_text=pk.forensic_dossier[:95_000],
                    ),
                    "Forensic-Deep", 65.0,
                )
                if isinstance(deep_res.get("red_flags"), list) and len(deep_res["red_flags"]) >= 2:
                    merged.setdefault("financials", {})["red_flags"] = deep_res["red_flags"][:3]
                    merged = _sanitize_for_pydantic(merged)
                    report_obj = compute_all_metrics(IPOReportData.model_validate(merged))
            except Exception as fe_err:
                _log(f"[{report_id}] Deep forensic pass skipped: {fe_err}")

        # STEP 3: Final Verdict Synthesizer (~3s, uses EXACT Python-computed figures + deterministic scorecard!)
        update_report(report_id, progress=87, stage_message="Python-વેરિફાઈડ આંકડાઓથી અંતિમ ચુકાદો લખાઈ રહ્યો છે...")
        try:
            verdict_json = synthesize_verdict(report_obj, api_key, model)
            merged["verdict"].update(verdict_json)
            merged = _sanitize_for_pydantic(merged)
            report_obj = compute_all_metrics(IPOReportData.model_validate(merged))
        except Exception as ve:
            _log(f"Verdict synth fallback: {ve}")

        # Always lock scoreboard to deterministic Python Scorecard (reproducible across runs!)
        det_sc = (report_obj.computed.get("scorecard") or {}).get("items") or []
        if det_sc:
            from .schema import ScoreItem
            report_obj.verdict.scoreboard = [ScoreItem(**it) for it in det_sc]

        # Verify key numbers & IDs against the cited PDF page(s) (marks unmatched values 'unverified'!)
        ev_items, ev_summary = verify_report_evidence(
            report_obj.model_dump(),
            pdf_path,
            unit_hint=det_facts.get("financial_unit"),
        )
        from .schema import FieldEvidence
        report_obj.evidence = [FieldEvidence(**x) for x in ev_items]
        report_obj.provenance_summary = ev_summary

        if not live_screener:
            report_obj.verdict.disclaimer_extra = "લાઈવ માર્કેટ પીયર ડેટા ઉપલબ્ધ ન થતાં RHP/DRHP ના આંકડા વપરાયા છે."
        else:
            report_obj.verdict.disclaimer_extra = f"લાઈવ પીયર MCap/P/E/P/B Screener.in ({len(live_screener)} કંપનીઓ) પરથી અપડેટ કરેલ છે."

        save_stage(report_id, "calculate", report_obj.model_dump())

        # Re-run QA on the ACTUAL final report (after B-Fin-Fix, Forensic-Deep & Verdict synthesis!)
        qa_final = audit_report_quality(report_obj.model_dump())
        gap_labels = {
            "retry_A_biz": "Business",
            "retry_A2_ind": "Industry",
            "retry_B_fin": "Financials",
            "retry_C_risk": "Moats/Risks",
            "retry_D_brlm": "BRLM",
        }
        missing_readable = [gap_labels.get(g, g) for g in qa_final.get("gaps", [])]
        gap_note = f" | ખૂટતું: {', '.join(missing_readable)}" if missing_readable else ""

        if _is_cancelled(report_id):
            _log(f"[{report_id}] Cancelled before final HTML/PDF save.")
            return

        # STEP 4: Render EXACT 10-page Blue/White/Black HTML + Chrome PDF
        slug = _slugify(report_obj.snapshot.company_name_en)
        html_path = REPORTS_DIR / f"{report_id}_{slug}.html"
        pdf_out_path = REPORTS_DIR / f"{report_id}_{slug}.pdf"
        update_report(report_id, progress=92, stage_message="Blue / White / Black 10-પાનાંનો HTML & PDF બની રહ્યો છે...")
        html_path.write_text(render_report_html(report_obj), encoding="utf-8")

        pdf_saved = ""
        try:
            render_html_to_pdf(html_path, pdf_out_path)
            pdf_saved = str(pdf_out_path)
        except Exception as pdf_err:
            _log(f"[{report_id}] PDF export err: {pdf_err}")

        elapsed = time.time() - job_start
        save_stage(report_id, "render", {"html_path": str(html_path), "pdf_path": pdf_saved or None, "qa": qa_final, "elapsed_s": round(elapsed, 1)})
        _log(f"[{report_id}] ⚡ DEEP 10-PG COMPLETE in {elapsed:.1f}s! FinalQA={qa_final['score']}/100 gaps={qa_final['gaps']} Moats={len(report_obj.moat_risks.moats)} Risks={len(report_obj.moat_risks.risks)} BRLM={len(report_obj.brlm.ipos)} LivePeers={len(live_screener)}")
        update_report(
            report_id,
            company_name=report_obj.snapshot.company_name_en,
            slug=slug,
            category=report_obj.snapshot.category,
            document_type=report_obj.snapshot.document_type,
            status="completed",
            progress=100,
            stage_message=f"⚡ {analysis_mode.upper()} • QA {qa_final['score']}/100 • {elapsed:.0f}s | Tables:{pk.table_pages_parsed} | {len(report_obj.moat_risks.moats)}M/{len(report_obj.moat_risks.risks)}R/{len(report_obj.brlm.ipos)} BRLM{gap_note}",
            verdict_label=report_obj.verdict.verdict_headline,
            verdict_badge=report_obj.verdict.verdict_pill,
            price_band_low=report_obj.snapshot.price_band_low,
            price_band_high=report_obj.snapshot.price_band_high,
            issue_size_cr=report_obj.snapshot.total_issue_cr,
            gmp_text=report_obj.snapshot.gmp_text,
            html_path=str(html_path),
            pdf_path=pdf_saved or None,
            report_json=report_obj.model_dump_json(),
            model_used=model,
        )
    except Exception as exc:
        if _is_cancelled(report_id):
            _log(f"[{report_id}] Stopped after cancellation.")
            return
        _log(f"[{report_id}] FAILED after {time.time() - job_start:.1f}s: {exc}")
        update_report(
            report_id,
            status="failed",
            progress=100,
            stage_message="વિશ્લેષણ દરમિયાન ભૂલ આવી.",
            error_message=str(exc),
        )
    finally:
        clear_cancel(report_id)
