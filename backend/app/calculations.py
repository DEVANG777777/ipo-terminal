"""Deterministic Python financial ratio & valuation calculation engine.
Guarantees ZERO mental math errors for ANY Mainboard or SME IPO report.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .schema import IPOReportData
from .scorecard import compute_deterministic_scorecard
from .sebi_rules import (
    get_anchor_lockin_days,
    get_anchor_min_qib_pct,
    get_corporate_tax_rate_pct,
    get_min_lots,
)


def _safe_div(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0:
        return None
    return num / den


def _cagr(start: float | None, end: float | None, years: int) -> float | None:
    if start is None or end is None or years <= 0 or start <= 0 or end <= 0:
        return None
    return ((end / start) ** (1.0 / years) - 1.0) * 100.0


def _parse_gmp_value(text: str | None) -> float | None:
    """Extracts numeric ₹ GMP value from strings like '~₹15 (+12%)', '-₹8', '₹-5.5', 'Rs. 20', '15'."""
    import re as _re
    if not text:
        return None
    s = str(text).strip()
    # Whole-word check only so words containing 'na' like "Final" or "nominal" still parse!
    if not s or _re.search(r"(?<![a-z])(?:n/?a|tbd|nil|none)(?![a-z])", s, _re.I):
        return None
    # Strip percentage annotations like "(+12%)" or "-5.2%" so we never mistake % for ₹ GMP
    s = _re.sub(r"\([^)]*%[^)]*\)", " ", s)
    s = _re.sub(r"[+-]?\s*\d+(?:\.\d+)?\s*%", " ", s)
    # Ignore obvious dates/years masquerading as GMP
    if _re.search(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|20\d{2})\b", s, _re.I):
        return None
    s = s.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    s = _re.sub(r"(?i)(?<![a-z])(?:rs\.?|inr)(?![a-z])", " ", s)
    s = s.replace("₹", " ").replace("~", " ").replace(",", "")
    s = _re.sub(r"([+-])\s+(?=[\d.])", r"\1", s)
    m = _re.search(r"[-+]?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _format_gu_date(d: date) -> str:
    months_gu = {
        1: "જાન્યુ", 2: "ફેબ્રુ", 3: "માર્ચ", 4: "એપ્રિલ",
        5: "મે", 6: "જૂન", 7: "જુલાઈ", 8: "ઓગસ્ટ",
        9: "સપ્ટે", 10: "ઓક્ટો", 11: "નવે", 12: "ડિસે",
    }
    return f"{d.day} {months_gu[d.month]} {d.year}"


def compute_all_metrics(report: IPOReportData) -> IPOReportData:
    snap = report.snapshot
    periods = report.financials.periods  # newest first: [stub/latest, FY26, FY25, FY24]
    calc: dict[str, Any] = {}

    # 1. IPO Structure & Post-IPO Shareholding
    cap_price = snap.price_band_high or snap.price_band_low
    pre_shares_cr = snap.pre_ipo_shares_cr
    if (not pre_shares_cr or pre_shares_cr <= 0) and snap.paid_up_capital_cr and snap.face_value:
        # e.g. Paid-up ₹94.50 Cr / FV ₹5 = 18.90 Cr shares
        pre_shares_cr = round(snap.paid_up_capital_cr / snap.face_value, 4)
        snap.pre_ipo_shares_cr = pre_shares_cr

    # Exact share-count -> ₹ Cr conversion whenever Price Band is known (fixes ₹2.64 Cr share-vs-rupee bugs!)
    if cap_price and cap_price > 0:
        if snap.fresh_shares_cr and snap.fresh_shares_cr > 0:
            computed_fresh_cr = round(snap.fresh_shares_cr * cap_price, 2)
            # Replace if missing or obviously a mistaken share-count (e.g. 2.12 instead of 120.84)
            if not snap.fresh_issue_cr or abs(snap.fresh_issue_cr - snap.fresh_shares_cr) < 0.05:
                snap.fresh_issue_cr = computed_fresh_cr
        if snap.ofs_shares_cr and snap.ofs_shares_cr > 0:
            computed_ofs_cr = round(snap.ofs_shares_cr * cap_price, 2)
            if not snap.ofs_amount_cr or abs(snap.ofs_amount_cr - snap.ofs_shares_cr) < 0.05:
                snap.ofs_amount_cr = computed_ofs_cr
        if snap.total_shares_cr and snap.total_shares_cr > 0:
            computed_tot_cr = round(snap.total_shares_cr * cap_price, 2)
            if not snap.total_issue_cr or abs(snap.total_issue_cr - snap.total_shares_cr) < 0.05:
                snap.total_issue_cr = computed_tot_cr
        # Guard: if fresh + ofs shares known and total_issue_cr equals tiny share count, recompute!
        if snap.fresh_issue_cr and snap.ofs_amount_cr and (not snap.total_issue_cr or snap.total_issue_cr < max(snap.fresh_issue_cr, snap.ofs_amount_cr)):
            snap.total_issue_cr = round(snap.fresh_issue_cr + snap.ofs_amount_cr, 2)
        elif snap.total_issue_cr and snap.fresh_issue_cr and not snap.ofs_amount_cr and snap.total_issue_cr > snap.fresh_issue_cr:
            snap.ofs_amount_cr = round(snap.total_issue_cr - snap.fresh_issue_cr, 2)
        elif snap.total_issue_cr and snap.ofs_amount_cr and not snap.fresh_issue_cr and snap.total_issue_cr > snap.ofs_amount_cr:
            snap.fresh_issue_cr = round(snap.total_issue_cr - snap.ofs_amount_cr, 2)

    fresh_cr = snap.fresh_issue_cr or 0.0
    ofs_amt_cr = snap.ofs_amount_cr
    if ofs_amt_cr is None and snap.ofs_shares_cr and cap_price:
        ofs_amt_cr = round(snap.ofs_shares_cr * cap_price, 2)
    total_issue_cr = snap.total_issue_cr or (
        round(fresh_cr + (ofs_amt_cr or 0.0), 2) if (fresh_cr or ofs_amt_cr) else None
    )
    fresh_shares_cr = snap.fresh_shares_cr or (_safe_div(fresh_cr, cap_price) if (fresh_cr and cap_price) else None)
    post_shares_cr = (
        round(pre_shares_cr + (fresh_shares_cr or 0.0), 4)
        if pre_shares_cr is not None
        else None
    )
    post_mcap_cr = round(post_shares_cr * cap_price, 2) if (post_shares_cr and cap_price) else None
    low_mcap_cr = None
    if pre_shares_cr and snap.price_band_low:
        # Use exact fixed fresh_shares_cr when known; otherwise fallback to fresh_cr / price_band_low
        low_fresh_sh = (
            snap.fresh_shares_cr
            if (snap.fresh_shares_cr and snap.fresh_shares_cr > 0)
            else ((fresh_cr / snap.price_band_low) if fresh_cr else 0.0)
        )
        low_mcap_cr = round((pre_shares_cr + low_fresh_sh) * snap.price_band_low, 2)

    # Read dated active SEBI application lot rule from backend/config/sebi_rules.yaml
    min_lots = get_min_lots(snap.category)
    retail_min_amt = (
        round(snap.lot_size * cap_price * min_lots)
        if (snap.lot_size and cap_price)
        else None
    )
    fresh_pct = round(fresh_cr / total_issue_cr * 100, 1) if total_issue_cr else None
    ofs_pct = round((ofs_amt_cr or 0.0) / total_issue_cr * 100, 1) if (total_issue_cr and ofs_amt_cr is not None) else None

    if total_issue_cr is not None and snap.total_issue_cr is None:
        snap.total_issue_cr = total_issue_cr
    if ofs_amt_cr is not None and snap.ofs_amount_cr is None:
        snap.ofs_amount_cr = ofs_amt_cr

    gmp_val = snap.gmp_value if snap.gmp_value is not None else _parse_gmp_value(snap.gmp_text)
    if gmp_val is not None and snap.gmp_value is None:
        snap.gmp_value = gmp_val
    est_listing_price = (
        round(cap_price + gmp_val, 2) if (cap_price and cap_price > 0 and gmp_val is not None) else None
    )
    gmp_premium_pct = (
        round(gmp_val / cap_price * 100.0, 2) if (cap_price and cap_price > 0 and gmp_val is not None) else None
    )

    calc["ipo"] = {
        "cap_price": cap_price,
        "fresh_shares_cr": fresh_shares_cr,
        "post_shares_cr": post_shares_cr,
        "post_mcap_cr": post_mcap_cr,
        "low_mcap_cr": low_mcap_cr,
        "retail_min_amt": retail_min_amt,
        "min_lots": min_lots,
        "fresh_pct": fresh_pct,
        "ofs_pct": ofs_pct,
        "gmp_value": gmp_val,
        "est_listing_price": est_listing_price,
        "gmp_premium_pct": gmp_premium_pct,
    }

    # Post-IPO shareholding sanity guard (fixes double-counting like 95% + 95% + 5% = 195%!)
    sh = report.business.shareholding
    pre_sum = (sh.promoter_pre_pct or 0.0) + (sh.pg_pre_pct or 0.0) + (sh.public_pre_pct or 0.0)
    if pre_sum > 105.0 and abs((sh.promoter_pre_pct or 0.0) - (sh.pg_pre_pct or 0.0)) < 1.0:
        sh.pg_pre_pct = 0.0
        sh.public_pre_pct = round(max(0.0, 100.0 - (sh.promoter_pre_pct or 0.0)), 2)
        sh.promoter_post_pct = None
        sh.pg_post_pct = None
        sh.public_post_pct = None
    elif pre_sum > 105.0 and (sh.promoter_pre_pct or 0.0) > 0:
        rem_pg = round(max(0.0, 100.0 - sh.promoter_pre_pct - (sh.public_pre_pct or 0.0)), 2)
        sh.pg_pre_pct = rem_pg
        if (sh.promoter_pre_pct + sh.pg_pre_pct + (sh.public_pre_pct or 0.0)) > 105.0:
            sh.public_pre_pct = round(max(0.0, 100.0 - sh.promoter_pre_pct), 2)
        sh.promoter_post_pct = None
        sh.pg_post_pct = None
        sh.public_post_pct = None
    if pre_sum <= 0.0:
        # Missing shareholding data must stay None/TBD — never invent Public 100%!
        sh.promoter_post_pct = None if sh.promoter_post_pct == 0 else sh.promoter_post_pct
        sh.pg_post_pct = None if sh.pg_post_pct == 0 else sh.pg_post_pct
        sh.public_post_pct = None if sh.public_post_pct == 0 else sh.public_post_pct
    elif (sh.promoter_post_pct is None or sh.pg_post_pct is None) and pre_shares_cr and post_shares_cr:
        # Derive OFS share count from ₹ amount / cap_price when ofs_shares_cr wasn't explicitly extracted!
        ofs_sh = max(0.0, snap.ofs_shares_cr or (_safe_div(ofs_amt_cr, cap_price) if (ofs_amt_cr and cap_price and cap_price > 0) else 0.0))
        prom_pg_pre = (sh.promoter_pre_pct or 0.0) + (sh.pg_pre_pct or 0.0)
        if ofs_sh > 0 and prom_pg_pre < 99.5:
            # Seller is ambiguous whenever non-promoter shareholders exist OR public % wasn't extracted -> keep NA!
            pass
        else:
            # Exact math: either pure Fresh Issue (ofs_sh == 0) OR ~100% Promoter+PG pre-IPO (seller must be Promoter/PG!)
            prom_sh = pre_shares_cr * (sh.promoter_pre_pct or 0.0) / 100.0
            pg_sh = pre_shares_cr * (sh.pg_pre_pct or 0.0) / 100.0
            ofs_from_pg = min(pg_sh, ofs_sh)
            ofs_from_prom = min(prom_sh, max(0.0, ofs_sh - ofs_from_pg))
            if sh.pg_post_pct is None:
                sh.pg_post_pct = round(max(0.0, pg_sh - ofs_from_pg) / post_shares_cr * 100.0, 2)
            if sh.promoter_post_pct is None:
                sh.promoter_post_pct = round(max(0.0, prom_sh - ofs_from_prom) / post_shares_cr * 100.0, 2)
    if pre_sum > 0.0 and sh.public_post_pct is None and sh.promoter_post_pct is not None and sh.pg_post_pct is not None:
        sh.public_post_pct = round(max(0.0, 100.0 - sh.promoter_post_pct - sh.pg_post_pct), 2)
    elif pre_sum > 0.0 and sh.promoter_post_pct is not None and sh.pg_post_pct is not None and (sh.promoter_post_pct + sh.pg_post_pct + (sh.public_post_pct or 0.0)) > 105.0:
        sh.pg_post_pct = 0.0
        sh.public_post_pct = round(max(0.0, 100.0 - sh.promoter_post_pct), 2)

    # 2. Per-period financial ratios & CAGRs
    period_metrics = []
    full_fys = [p for p in periods if not p.is_stub]
    cagr_rev = cagr_ebitda = cagr_pat = None
    cagr_label = "2Y CAGR"
    if len(full_fys) >= 2:
        newest_fy = full_fys[0]
        oldest_fy = full_fys[-1]
        n_years = len(full_fys) - 1
        cagr_label = f"{n_years}Y CAGR ({oldest_fy.label}–{newest_fy.label})"
        cagr_rev = _cagr(oldest_fy.revenue_cr, newest_fy.revenue_cr, n_years)
        cagr_ebitda = _cagr(oldest_fy.ebitda_cr, newest_fy.ebitda_cr, n_years)
        cagr_pat = _cagr(oldest_fy.pat_cr, newest_fy.pat_cr, n_years)

    # Only pair periods where BOTH CFO and PAT exist, and only compute CFO/PAT % when cumulative PAT > 0
    # (otherwise -50 / -10 misleadingly gives +500%!).
    paired_cfo_pat = [(p.cfo_cr, p.pat_cr) for p in periods if p.cfo_cr is not None and p.pat_cr is not None]
    cum_cfo = sum(x for x, _ in paired_cfo_pat) if paired_cfo_pat else None
    cum_pat = sum(y for _, y in paired_cfo_pat) if paired_cfo_pat else None
    cum_cfo_pat_pct = (_safe_div(cum_cfo, cum_pat) * 100.0) if (cum_cfo is not None and cum_pat is not None and cum_pat > 0) else None

    for p in periods:
        rev = p.revenue_cr
        oi = p.other_income_cr
        cogs = p.cogs_cr
        ebitda = p.ebitda_cr
        da = p.da_cr
        fc = p.finance_cost_cr
        pbt = p.pbt_cr
        tax = p.tax_cr
        pat = p.pat_cr
        nw = p.net_worth_cr
        debt = p.total_debt_cr
        cash = p.cash_and_bank_cr
        assets = p.total_assets_cr
        rec = p.receivables_cr
        inv = p.inventories_cr
        pay = p.payables_cr
        lc = p.lc_acceptances_cr
        cfo = p.cfo_cr
        capex = p.capex_cr

        tot_inc = (rev + (oi or 0.0)) if rev is not None else None
        # Gross margin is on revenue net of excise duty (breweries/spirits report gross revenue)
        net_rev = (rev - (p.excise_duty_cr or 0.0)) if rev is not None else None
        gross_margin = (_safe_div(net_rev - cogs, net_rev) * 100.0) if (net_rev and cogs is not None) else None
        ebitda_margin = (_safe_div(ebitda, rev) * 100.0) if (rev and ebitda is not None) else None
        pat_margin_ti = (_safe_div(pat, tot_inc) * 100.0) if (tot_inc and pat is not None) else None
        pat_margin_rev = (_safe_div(pat, rev) * 100.0) if (rev and pat is not None) else None
        eff_tax = (_safe_div(tax, pbt) * 100.0) if (pbt is not None and pbt > 0 and tax is not None) else None
        net_debt = round(debt - (cash or 0.0), 2) if debt is not None else None
        de = _safe_div(debt, nw) if (debt is not None and nw is not None and nw > 0) else None
        ebit = (ebitda - (da or 0.0)) if ebitda is not None else None
        icr = _safe_div(ebit, fc) if (ebit is not None and fc is not None and fc > 0) else None
        fcf = round(cfo - abs(capex or 0.0), 2) if cfo is not None else None
        cfo_pat = (_safe_div(cfo, pat) * 100.0) if (cfo is not None and pat is not None and pat > 0) else None
        roe = p.roe_reported_pct if p.roe_reported_pct is not None else (
            (_safe_div(pat, nw) * 100.0) if (pat is not None and nw is not None and nw > 0) else None
        )
        cap_emp = (nw + debt - (cash or 0.0)) if (nw is not None and debt is not None) else None
        roce = p.roce_reported_pct if p.roce_reported_pct is not None else (
            (_safe_div(ebit, cap_emp) * 100.0) if (ebit is not None and cap_emp is not None and cap_emp > 0) else None
        )
        ann_mult = (365.0 / p.days) if (p.is_stub and p.days > 0) else 1.0
        asset_turn = _safe_div(rev * ann_mult, assets) if (rev is not None and assets is not None and assets > 0) else None
        eps_pre = _safe_div(pat, pre_shares_cr) if (pat is not None and pre_shares_cr) else None
        nav_pre = _safe_div(nw, pre_shares_cr) if (nw is not None and pre_shares_cr) else None

        deb_days = (_safe_div(rec, rev) * p.days) if (rec is not None and rev is not None and rev > 0) else None
        inv_days = (_safe_div(inv, cogs) * p.days) if (inv is not None and cogs is not None and cogs > 0) else None
        pay_days = (_safe_div(pay, cogs) * p.days) if (pay is not None and cogs is not None and cogs > 0) else None
        ccc = (deb_days + inv_days - pay_days) if (deb_days is not None and inv_days is not None and pay_days is not None) else None
        lc_pct = (_safe_div(lc, pay) * 100.0) if (lc is not None and pay is not None and pay > 0) else None

        period_metrics.append({
            "label": p.label,
            "is_stub": p.is_stub,
            "days": p.days,
            "total_income_cr": round(tot_inc, 2) if tot_inc is not None else None,
            "gross_margin": gross_margin,
            "ebitda_margin": ebitda_margin,
            "pat_margin_ti": pat_margin_ti,
            "pat_margin_rev": pat_margin_rev,
            "eff_tax_pct": eff_tax,
            "net_debt_cr": net_debt,
            "de_ratio": de,
            "icr": icr,
            "fcf_cr": fcf,
            "cfo_pat_pct": cfo_pat,
            "roe_pct": roe,
            "roce_pct": roce,
            "asset_turnover": asset_turn,
            "eps_pre": eps_pre,
            "eps_pre_ann": (eps_pre * ann_mult) if eps_pre is not None else None,
            "nav_pre": nav_pre,
            "deb_days": deb_days,
            "inv_days": inv_days,
            "pay_days": pay_days,
            "ccc_days": ccc,
            "lc_pct": lc_pct,
        })

    calc["period_metrics"] = period_metrics
    calc["cagr"] = {
        "label": cagr_label,
        "rev_pct": cagr_rev,
        "ebitda_pct": cagr_ebitda,
        "pat_pct": cagr_pat,
        "cum_cfo_cr": round(cum_cfo, 2) if cum_cfo is not None else None,
        "cum_pat_cr": round(cum_pat, 2) if cum_pat is not None else None,
        "cum_cfo_pat_pct": cum_cfo_pat_pct,
    }

    # Reconcile Objects of the Issue % against fresh_issue_cr when residual GCP row is 0.0
    objs = report.business.objects
    if fresh_cr > 0 and objs:
        known_sum = sum((o.amount_cr or 0.0) for o in objs if (o.amount_cr or 0.0) > 0)
        gcp_zeros = [
            o for o in objs
            if (o.amount_cr or 0.0) == 0.0
            and any(k in (o.title or "").lower() for k in ("gcp", "general corporate", "સામાન્ય કોર્પોરેટ", "offer exp", "ઓફર ખર્ચ"))
        ]
        if known_sum > 0 and known_sum < fresh_cr - 0.5 and len(gcp_zeros) == 1:
            residual = round(fresh_cr - known_sum, 2)
            gcp_zeros[0].amount_cr = residual
            if "અંદાજિત બાકી" not in (gcp_zeros[0].detail or ""):
                gcp_zeros[0].detail = ((gcp_zeros[0].detail or "").strip() + " (Fresh Issue માંથી અંદાજિત બાકી GCP + Offer ખર્ચ)").strip()
        # Ensure share_pct sums sensibly against Fresh Issue total instead of showing 100% on partial objects
        total_obj_amt = sum((o.amount_cr or 0.0) for o in objs)
        if total_obj_amt > 0 and abs(total_obj_amt - fresh_cr) <= max(2.0, fresh_cr * 0.08):
            for o in objs:
                if (o.amount_cr or 0.0) > 0:
                    o.share_pct = round((o.amount_cr or 0.0) / fresh_cr * 100.0, 1)

    # 3. Debt Repayment Interest Saving Impact (tax rate from sebi_rules.yaml if None — preserve explicit 0.0%!)
    tax_rate = (
        report.verdict.tax_rate_pct
        if report.verdict.tax_rate_pct is not None
        else get_corporate_tax_rate_pct()
    ) / 100.0
    total_repay_cr = 0.0
    total_pretax_save = 0.0
    repay_rows = []
    latest_fy_pat = full_fys[0].pat_cr if (full_fys and full_fys[0].pat_cr is not None) else None
    stub_period = periods[0] if (periods and periods[0].is_stub) else None
    ann_stub_pat = (stub_period.pat_cr * (365.0 / stub_period.days)) if (stub_period and stub_period.pat_cr is not None and stub_period.days > 0) else None

    for dr in report.verdict.debt_repayments:
        pretax = dr.amount_cr * dr.interest_rate_pct / 100.0
        posttax = pretax * (1.0 - tax_rate)
        total_repay_cr += dr.amount_cr
        total_pretax_save += pretax
        repay_rows.append({
            "source": dr.source,
            "amount_cr": dr.amount_cr,
            "rate_pct": dr.interest_rate_pct,
            "pretax_cr": round(pretax, 2),
            "posttax_cr": round(posttax, 2),
            "fy_pat_impact_pct": _safe_div(posttax, latest_fy_pat) * 100.0 if (latest_fy_pat and latest_fy_pat > 0) else None,
            "stub_ann_pat_impact_pct": _safe_div(posttax, ann_stub_pat) * 100.0 if (ann_stub_pat and ann_stub_pat > 0) else None,
            "is_capitalized_cwip": dr.is_capitalized_cwip,
            "note": dr.note,
        })

    total_posttax_save = total_pretax_save * (1.0 - tax_rate)
    calc["debt_saving"] = {
        "tax_rate_pct": round(tax_rate * 100.0, 3),
        "rows": repay_rows,
        "total_repay_cr": round(total_repay_cr, 2),
        "wt_avg_rate_pct": (_safe_div(total_pretax_save, total_repay_cr) * 100.0) if total_repay_cr > 0 else None,
        "total_pretax_cr": round(total_pretax_save, 2),
        "total_posttax_cr": round(total_posttax_save, 2),
        "fy_pat_impact_pct": _safe_div(total_posttax_save, latest_fy_pat) * 100.0 if (latest_fy_pat and latest_fy_pat > 0) else None,
        "stub_ann_pat_impact_pct": _safe_div(total_posttax_save, ann_stub_pat) * 100.0 if (ann_stub_pat and ann_stub_pat > 0) else None,
    }

    # 4. Post-IPO Valuation Multiples (@ Cap Price)
    latest_p = periods[0] if periods else None
    fy_p = full_fys[0] if full_fys else latest_p
    post_nw_cr = (latest_p.net_worth_cr + fresh_cr) if (latest_p and latest_p.net_worth_cr is not None) else None
    post_nav = _safe_div(post_nw_cr, post_shares_cr) if (post_nw_cr and post_shares_cr) else None
    post_debt_cr = max(0.0, latest_p.total_debt_cr - total_repay_cr) if (latest_p and latest_p.total_debt_cr is not None) else None
    post_de = _safe_div(post_debt_cr, post_nw_cr) if (post_debt_cr is not None and post_nw_cr and post_nw_cr > 0) else None
    post_net_debt_cr = (post_debt_cr - (latest_p.cash_and_bank_cr or 0.0)) if (post_debt_cr is not None and latest_p) else None
    post_ev_cr = (post_mcap_cr + post_net_debt_cr) if (post_mcap_cr is not None and post_net_debt_cr is not None) else None

    pe_fy_post = _safe_div(post_mcap_cr, fy_p.pat_cr) if (post_mcap_cr and fy_p and fy_p.pat_cr is not None and fy_p.pat_cr > 0) else None
    pe_fy_pre = _safe_div(cap_price, _safe_div(fy_p.pat_cr, pre_shares_cr)) if (cap_price and fy_p and fy_p.pat_cr is not None and fy_p.pat_cr > 0 and pre_shares_cr) else None
    ev_ebitda_fy = _safe_div(post_ev_cr, fy_p.ebitda_cr) if (post_ev_cr and fy_p and fy_p.ebitda_cr is not None and fy_p.ebitda_cr > 0) else None
    mcap_sales_fy = _safe_div(post_mcap_cr, fy_p.revenue_cr) if (post_mcap_cr and fy_p and fy_p.revenue_cr is not None and fy_p.revenue_cr > 0) else None

    ann_stub_rev = ann_stub_ebitda = pe_stub_post = pe_stub_pre = ev_ebitda_stub = mcap_sales_stub = None
    if stub_period and stub_period.days > 0:
        mult = 365.0 / stub_period.days
        ann_stub_rev = (stub_period.revenue_cr * mult) if stub_period.revenue_cr is not None else None
        ann_stub_ebitda = (stub_period.ebitda_cr * mult) if stub_period.ebitda_cr is not None else None
        pe_stub_post = _safe_div(post_mcap_cr, ann_stub_pat) if (post_mcap_cr and ann_stub_pat and ann_stub_pat > 0) else None
        pre_eps_ann = _safe_div(ann_stub_pat, pre_shares_cr) if (ann_stub_pat and pre_shares_cr) else None
        pe_stub_pre = _safe_div(cap_price, pre_eps_ann) if (cap_price and pre_eps_ann and pre_eps_ann > 0) else None
        ev_ebitda_stub = _safe_div(post_ev_cr, ann_stub_ebitda) if (post_ev_cr and ann_stub_ebitda and ann_stub_ebitda > 0) else None
        mcap_sales_stub = _safe_div(post_mcap_cr, ann_stub_rev) if (post_mcap_cr and ann_stub_rev and ann_stub_rev > 0) else None

    pb_pre = _safe_div(cap_price, _safe_div(latest_p.net_worth_cr, pre_shares_cr)) if (cap_price and latest_p and pre_shares_cr and latest_p.net_worth_cr is not None and latest_p.net_worth_cr > 0) else None
    pb_post = _safe_div(cap_price, post_nav) if (cap_price and post_nav and post_nav > 0) else None

    calc["valuation"] = {
        "latest_fy_label": fy_p.label if fy_p else "FY",
        "stub_label": stub_period.label if stub_period else None,
        "post_nw_cr": round(post_nw_cr, 2) if post_nw_cr is not None else None,
        "post_nav": round(post_nav, 2) if post_nav is not None else None,
        "post_debt_cr": round(post_debt_cr, 2) if post_debt_cr is not None else None,
        "post_de": round(post_de, 2) if post_de is not None else None,
        "post_ev_cr": round(post_ev_cr, 2) if post_ev_cr is not None else None,
        "pe_fy_post": pe_fy_post,
        "pe_fy_pre": pe_fy_pre,
        "ev_ebitda_fy": ev_ebitda_fy,
        "mcap_sales_fy": mcap_sales_fy,
        "pe_stub_post": pe_stub_post,
        "pe_stub_pre": pe_stub_pre,
        "ev_ebitda_stub": ev_ebitda_stub,
        "mcap_sales_stub": mcap_sales_stub,
        "pb_pre": pb_pre,
        "pb_post": pb_post,
    }

    # 5. Contingent Liabilities % of Latest Net Worth
    latest_nw = latest_p.net_worth_cr if (latest_p and (latest_p.net_worth_cr or 0) > 0) else None
    for lb in report.moat_risks.liabilities:
        if lb.pct_of_nw is None and latest_nw:
            lb.pct_of_nw = round(lb.amount_cr / latest_nw * 100.0, 2)
    calc["latest_nw_cr"] = latest_nw

    # 6. Anchor Book totals, honest QIB<=5% rule & 30/90d unlock dates
    anch = report.anchor
    if not anch.investors and snap.qib_pct is not None and snap.qib_pct <= get_anchor_min_qib_pct():
        if not anch.quality_notes:
            anch.quality_notes = [
                f"આ IPO માં QIB ક્વોટા માત્ર {snap.qib_pct:g}% હોવાથી SEBI નિયમ મુજબ Anchor Investor Portion લાગુ નથી (No Anchor Round)."
            ]
        anch.lockin_note = "Anchor Portion લાગુ ન હોવાથી 30/90-દિવસનો Anchor લોક-ઈન લાગુ પડતો નથી."
        anch.unlock_30d_date = "લાગુ નથી"
        anch.unlock_90d_date = "લાગુ નથી"
    elif anch.investors:
        anch.available = True
        tot_sh = sum(i.shares for i in anch.investors)
        tot_amt = sum(i.amount_cr for i in anch.investors)
        if not anch.total_amount_cr and tot_amt > 0:
            anch.total_amount_cr = round(tot_amt, 2)
        if not anch.total_shares and tot_sh > 0:
            anch.total_shares = tot_sh
        if not anch.investor_count:
            anch.investor_count = len(anch.investors)
        denom_amt = anch.total_amount_cr or tot_amt
        mf_amt = ins_amt = aif_amt = fii_amt = corp_amt = 0.0
        for inv in anch.investors:
            if inv.share_pct is None and denom_amt > 0:
                inv.share_pct = round(inv.amount_cr / denom_amt * 100.0, 2)
            cat_l = inv.category.lower()
            nm_l = inv.name.lower()
            if "mf" in cat_l or "mutual" in cat_l:
                mf_amt += inv.amount_cr
            elif any(k in cat_l or k in nm_l for k in ("insurance", "pension", "provident", "lic of india", "life ins", "general ins")):
                ins_amt += inv.amount_cr
            elif "aif" in cat_l or "domestic fund" in cat_l:
                aif_amt += inv.amount_cr
            elif "fii" in cat_l or "fpi" in cat_l or "sovereign" in cat_l:
                fii_amt += inv.amount_cr
            else:
                corp_amt += inv.amount_cr
        if denom_amt > 0:
            if anch.domestic_mf_pct is None:
                anch.domestic_mf_pct = round(mf_amt / denom_amt * 100.0, 2)
            if anch.insurance_pct is None:
                anch.insurance_pct = round(ins_amt / denom_amt * 100.0, 2)
            if anch.aif_pct is None:
                anch.aif_pct = round(aif_amt / denom_amt * 100.0, 2)
            if anch.fii_sovereign_pct is None:
                anch.fii_sovereign_pct = round(fii_amt / denom_amt * 100.0, 2)
            if anch.corp_nbfc_pct is None:
                anch.corp_nbfc_pct = round(corp_amt / denom_amt * 100.0, 2)

    if snap.allotment_date_iso and ("TBD" in anch.unlock_30d_date or not anch.unlock_30d_date):
        try:
            d1, d2 = get_anchor_lockin_days()
            ad = date.fromisoformat(snap.allotment_date_iso)
            anch.unlock_30d_date = _format_gu_date(ad + timedelta(days=d1))
            anch.unlock_90d_date = _format_gu_date(ad + timedelta(days=d2))
        except ValueError:
            pass

    # 7. Auto-compute RHP Peer P/E Low/High/Avg + Live EV/EBITDA range + Head-to-Head fallback
    import re as _re
    rhp_pes: list[float] = []
    ev_ebs: list[float] = []
    for pr in report.peers.peers:
        if pr.is_outlier:
            continue
        m_r = _re.search(r"(\d+(?:\.\d+)?)", pr.rhp_pe or "")
        if m_r:
            v = float(m_r.group(1))
            if 1.0 < v < 200.0:
                rhp_pes.append(v)
        m_e = _re.search(r"(\d+(?:\.\d+)?)", pr.ev_ebitda or "")
        if m_e:
            v = float(m_e.group(1))
            if 1.0 < v < 150.0:
                ev_ebs.append(v)
    if rhp_pes:
        if report.industry.rhp_peer_pe_low is None:
            report.industry.rhp_peer_pe_low = round(min(rhp_pes), 1)
        if report.industry.rhp_peer_pe_high is None:
            report.industry.rhp_peer_pe_high = round(max(rhp_pes), 1)
        if report.industry.rhp_peer_pe_avg is None:
            report.industry.rhp_peer_pe_avg = round(sum(rhp_pes) / len(rhp_pes), 1)
    if ev_ebs and (not report.industry.live_ev_ebitda_range or report.industry.live_ev_ebitda_range == "NA"):
        report.industry.live_ev_ebitda_range = f"~{min(ev_ebs):.1f}x – {max(ev_ebs):.1f}x"

    # Auto-build Head-to-Head, and rebuild an auto-built one every time so it never keeps old numbers.
    # Hand-written boxes (e.g. the Oswal demo) use a different first line and are left alone.
    h2h = report.peers.head_to_head
    h2h_auto = bool(h2h and h2h.oswal_lines and h2h.oswal_lines[0].startswith("FY આવક:"))
    if (h2h is None or (h2h_auto and post_mcap_cr)) and report.peers.peers:
        valid_peers = [p for p in report.peers.peers if not p.is_outlier and p.live_pe]
        closest = next((p for p in valid_peers if p.is_closest), valid_peers[0] if valid_peers else report.peers.peers[0])
        from .schema import HeadToHead
        fy_rev = f"₹{fy_p.revenue_cr:,.0f} Cr" if (fy_p and fy_p.revenue_cr is not None) else "NA"
        pe_fy_s = f"{pe_fy_post:.1f}x" if pe_fy_post is not None else "NA"
        pe_h1_s = f"{pe_stub_post:.1f}x" if pe_stub_post is not None else "NA"
        ev_s = f"{ev_ebitda_fy:.1f}x" if ev_ebitda_fy is not None else "NA"
        de_s = f"{post_de:.2f}x" if post_de is not None else "NA"
        rev_cagr_s = f"{cagr_rev:.1f}%" if cagr_rev is not None else "NA"
        pat_cagr_s = f"{cagr_pat:.1f}%" if cagr_pat is not None else "NA"
        cagr_short = cagr_label.split(" ")[0] if cagr_label else "2Y"
        cmp_note = (
            f"{closest.name} ({closest.live_pe_text}) સામે {snap.company_name_en} ({pe_fy_s} FY) ની સીધી તુલના."
        )
        report.peers.head_to_head = HeadToHead(
            peer_name=closest.name,
            oswal_lines=[
                f"FY આવક: {fy_rev}",
                f"{cagr_short} Rev/PAT CAGR: {rev_cagr_s} / {pat_cagr_s}",
                f"Post-IPO D/E: {de_s}",
                f"Post-IPO MCap: {f'₹{post_mcap_cr:,.0f} Cr' if post_mcap_cr else 'TBD'}",
                f"P/E: {pe_fy_s} FY | {pe_h1_s} H1 Ann.",
                f"EV/EBITDA: {ev_s} | P/B: {f'{pb_post:.2f}x' if pb_post is not None else 'NA'}",
            ],
            peer_lines=[
                f"FY આવક: {closest.fy_rev_cr or 'NA'}",
                f"3Y Rev/PAT CAGR: {closest.cagr_text}",
                f"D/E: {closest.de_ratio}",
                f"લાઈવ MCap: {closest.live_mcap_cr or 'NA'}",
                f"લાઈવ P/E: {closest.live_pe_text} (RHP: {closest.rhp_pe})",
                f"EV/EBITDA: {closest.ev_ebitda} | P/B: {closest.pb_ratio}",
            ],
            conclusion=cmp_note,
        )

    # 8. BRLM Track Record Statistics
    brlm_ipos = report.brlm.ipos
    open_gains = []
    d30_vals = []
    d90_vals = []
    d180_vals = []
    for ipo in brlm_ipos:
        if ipo.issue_price > 0:
            g = (ipo.open_price - ipo.issue_price) / ipo.issue_price * 100.0
            open_gains.append(g)
        if ipo.d30_pct is not None:
            d30_vals.append(ipo.d30_pct)
        if ipo.d90_pct is not None:
            d90_vals.append(ipo.d90_pct)
        if ipo.d180_pct is not None:
            d180_vals.append(ipo.d180_pct)

    calc["brlm"] = {
        "open_gains": [round(g, 2) for g in open_gains],
        "open_count": len(open_gains),
        "open_pos": sum(1 for g in open_gains if g > 0),
        "open_avg": (sum(open_gains) / len(open_gains)) if open_gains else None,
        "d30_count": len(d30_vals),
        "d30_pos": sum(1 for v in d30_vals if v > 0),
        "d30_avg": (sum(d30_vals) / len(d30_vals)) if d30_vals else None,
        "d90_count": len(d90_vals),
        "d90_pos": sum(1 for v in d90_vals if v > 0),
        "d90_avg": (sum(d90_vals) / len(d90_vals)) if d90_vals else None,
        "d180_count": len(d180_vals),
        "d180_pos": sum(1 for v in d180_vals if v > 0),
        "d180_avg": (sum(d180_vals) / len(d180_vals)) if d180_vals else None,
    }

    # 9. Normalize Scoreboard digits (fix Bengali '৭' / Gujarati '૫'!) & auto-color honestly by score
    digit_trans = str.maketrans("০১২৩৪৫৬৭৮৯૦૧૨૩૪૫૬૭૮૯", "01234567890123456789")
    for sc in report.verdict.scoreboard:
        sc.score = sc.score.translate(digit_trans)
        m_sc = _re.search(r"(\d+(?:\.\d+)?)", sc.score)
        if m_sc and sc.tone != "dark":
            sv = float(m_sc.group(1))
            if sv >= 7.5:
                sc.tone = "green"
            elif sv >= 5.0:
                sc.tone = "amber"
            else:
                sc.tone = "red"

    report.computed = calc
    # 10. Deterministic Accounting Cross-Checks (PBT-Tax=PAT, EBITDA tie-out, BS sanity, Unit check)
    from .accounting_checks import run_accounting_checks
    report_dump = report.model_dump()
    report.accounting_checks = run_accounting_checks(report_dump)
    report_dump["accounting_checks"] = report.accounting_checks
    # 11. Deterministic Python 5-pillar Scorecard (reproducible scores from sebi_rules.yaml thresholds!)
    calc["scorecard"] = compute_deterministic_scorecard(report_dump, calc)
    report.computed = calc
    return report
