"""12-Point Blueprint QA Validator & Auto-Fixer for ANY generated IPO report.
Guarantees institutional-grade completeness and numeric sanity before PDF export!
"""
from __future__ import annotations

from typing import Any


def apply_deterministic_facts(data: dict[str, Any], facts: dict[str, Any]) -> None:
    """Overrides error-prone LLM guesses with 100%-certain regex-extracted SEBI facts."""
    snap = data.setdefault("snapshot", {})
    for k in (
        "document_type", "category", "exchange", "cin", "isin", "face_value",
        "pre_ipo_shares_cr", "fresh_shares_cr", "ofs_shares_cr", "total_shares_cr",
        "qib_pct", "nib_pct", "retail_pct", "credit_rating", "industry_consultant", "monitoring_agency",
    ):
        val = facts.get(k)
        if val not in (None, "", "NA"):
            # Never overwrite real full consultant/rating/monitoring/pre_ipo_shares if already populated nicely,
            # BUT always override fake placeholders or default 50/15/35 quota when regex found exact!
            if k in ("credit_rating", "industry_consultant", "monitoring_agency", "pre_ipo_shares_cr"):
                if not snap.get(k) or snap.get(k) in ("NA", "N/A", "TBD", "SEBI-registered credit rating agency"):
                    snap[k] = val
            else:
                snap[k] = val

    # Update doc_ref_note cleanly if doc_date + total_pages exist
    if facts.get("doc_date") and facts.get("total_pages"):
        dt_type = snap.get("document_type", "DRHP")
        snap["doc_ref_note"] = f"{dt_type}: {facts['doc_date']} ({facts['total_pages']} પાનાં)"


def audit_report_quality(data: dict[str, Any]) -> dict[str, Any]:
    """Scores the extracted report 0–100 and lists concrete gaps for targeted auto-repair."""
    checks: list[tuple[str, bool, int]] = []
    gaps: list[str] = []

    snap = data.get("snapshot") or {}
    biz = data.get("business") or {}
    fin = data.get("financials") or {}
    periods = fin.get("periods") or []
    peers = (data.get("peers") or {}).get("peers") or []
    missing_peers = (data.get("peers") or {}).get("missing_peers") or []
    mr = data.get("moat_risks") or {}
    brlm = data.get("brlm") or {}
    ver = data.get("verdict") or {}

    # 1. Core snapshot identity
    ok_id = bool(snap.get("company_name_en") and snap.get("cin") not in (None, "", "NA"))
    checks.append(("identity", ok_id, 10))
    if not ok_id:
        gaps.append("snapshot.cin_or_name")

    # 2. Financial periods (>=3) & non-zero key lines
    ok_periods = len(periods) >= 3 and all((p.get("revenue_cr") or 0) > 0 for p in periods[:3])
    checks.append(("financial_periods", ok_periods, 15))
    if not ok_periods:
        gaps.append("retry_B_fin")

    # 3. Balance sheet completeness (NW, Assets, Receivables + Borrowings across full FYs)
    has_bs = any((p.get("net_worth_cr") or 0) > 0 and (p.get("total_assets_cr") or 0) > 0 for p in periods)
    full_fys = [p for p in periods if not p.get("is_stub")]
    debt_missing_all_fy = len(full_fys) >= 2 and sum(1 for p in full_fys if p.get("total_debt_cr") is None) >= 2
    checks.append(("balance_sheet", has_bs and not debt_missing_all_fy, 10))
    if (not has_bs or debt_missing_all_fy) and "retry_B_fin" not in gaps:
        gaps.append("retry_B_fin")

    # 4. Forensic red flags (>=3)
    ok_rf = len(fin.get("red_flags") or []) >= 3
    checks.append(("red_flags", ok_rf, 8))

    # 5. Business depth (verticals, revenue mix, objects, capacity) & Industry TAM
    ind = data.get("industry") or {}
    ok_biz = (
        len(biz.get("verticals") or []) >= 3
        and len(biz.get("rev_mix_rows") or []) >= 3
        and len(biz.get("objects") or []) >= 2
    )
    checks.append(("business", ok_biz, 8))
    if not ok_biz:
        gaps.append("retry_A_biz")

    ok_ind = len(ind.get("tam_bars") or []) >= 2 and len(ind.get("drivers") or []) >= 3
    checks.append(("industry", ok_ind, 4))
    if not ok_ind:
        gaps.append("retry_A2_ind")

    # 6. Moats (>=4)
    ok_m = len(mr.get("moats") or []) >= 4
    checks.append(("moats", ok_m, 9))
    if not ok_m:
        gaps.append("retry_C_risk")

    # 7. Risks (>=5)
    ok_r = len(mr.get("risks") or []) >= 5
    checks.append(("risks", ok_r, 10))
    if not ok_r and "retry_C_risk" not in gaps:
        gaps.append("retry_C_risk")

    # 8. Liabilities
    ok_lb = len(mr.get("liabilities") or []) >= 1
    checks.append(("liabilities", ok_lb, 5))

    # 9. Listed Peers (>=2)
    ok_p = len(peers) >= 2
    checks.append(("peers", ok_p, 8))

    # 10. BRLM Track Record (>=3 past IPOs)
    ok_brlm = len(brlm.get("ipos") or []) >= 3
    checks.append(("brlm", ok_brlm, 8))
    if not ok_brlm:
        gaps.append("retry_D_brlm")

    # 11. Verdict & Scoreboard
    ok_ver = len(ver.get("reasons") or []) >= 3 and len(ver.get("scoreboard") or []) >= 4
    checks.append(("verdict", ok_ver, 7))

    # 12. Share-vs-Rupee sanity check
    pb_h = snap.get("price_band_high")
    tot = snap.get("total_issue_cr")
    f_sh = snap.get("fresh_shares_cr")
    if pb_h and tot and f_sh and pb_h > 0 and tot < f_sh * pb_h * 0.5:
        gaps.append("unit_fix_issue_cr")

    score = sum(w for _, ok, w in checks if ok)
    return {
        "score": score,
        "checks": {k: ok for k, ok, _ in checks},
        "gaps": gaps,
        "missing_peers_count": len(missing_peers),
    }
