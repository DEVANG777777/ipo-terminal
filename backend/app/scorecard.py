"""Deterministic Python 5-Pillar IPO Scorecard.
Always produces the EXACT SAME score for the same IPO numbers using backend/config/sebi_rules.yaml!
Gemini only writes explanations of these computed scores instead of inventing arbitrary numbers.
"""
from __future__ import annotations

from typing import Any

from .sebi_rules import load_sebi_rules


def _tone_for(score: float) -> str:
    if score >= 7.5:
        return "green"
    if score >= 5.0:
        return "amber"
    return "red"


def _clamp(v: float) -> float:
    return round(max(1.0, min(10.0, v)), 1)


def compute_deterministic_scorecard(report_dict: dict[str, Any], computed: dict[str, Any]) -> dict[str, Any]:
    cfg = (load_sebi_rules().get("scorecard") or {})
    bg_cfg = cfg.get("business_growth") or {}
    cf_cfg = cfg.get("cash_forensic") or {}
    va_cfg = cfg.get("valuation") or {}
    an_cfg = cfg.get("anchor") or {}
    br_cfg = cfg.get("brlm") or {}

    snap = report_dict.get("snapshot") or {}
    ind = report_dict.get("industry") or {}
    anch = report_dict.get("anchor") or {}
    ac = report_dict.get("accounting_checks") or {}
    cagr = computed.get("cagr") or {}
    val = computed.get("valuation") or {}
    ipo = computed.get("ipo") or {}
    pms = computed.get("period_metrics") or []
    brlm_stats = computed.get("brlm") or {}
    latest_pm = next((pm for pm in pms if not pm.get("is_stub")), pms[0] if pms else {})

    items: list[dict[str, str]] = []
    reasons: dict[str, str] = {}

    # 1. Business & Growth
    rev_cagr = cagr.get("rev_pct")
    pat_cagr = cagr.get("pat_pct")
    eb_m = latest_pm.get("ebitda_margin")
    if rev_cagr is None and pat_cagr is None and eb_m is None:
        items.append({"label": "બિઝનેસ & ગ્રોથ", "score": "NA", "tone": "amber"})
        reasons["બિઝનેસ & ગ્રોથ"] = "આવક/PAT CAGR અથવા માર્જિન ડેટા અપ્રાપ્ય."
    else:
        s = 5.0
        parts: list[str] = []
        if rev_cagr is not None:
            if rev_cagr >= bg_cfg.get("rev_cagr_high", 25.0):
                s += 2.0
            elif rev_cagr >= bg_cfg.get("rev_cagr_mid", 12.0):
                s += 1.0
            elif rev_cagr < 0:
                s -= 1.5
            parts.append(f"Rev CAGR {rev_cagr:.1f}%")
        if eb_m is not None:
            if eb_m >= bg_cfg.get("ebitda_margin_high", 18.0):
                s += 1.5
            elif eb_m >= bg_cfg.get("ebitda_margin_mid", 10.0):
                s += 0.5
            elif eb_m < 5:
                s -= 1.0
            parts.append(f"EBITDA Margin {eb_m:.1f}%")
        if pat_cagr is not None:
            if pat_cagr >= bg_cfg.get("pat_cagr_high", 25.0):
                s += 1.5
            elif pat_cagr >= bg_cfg.get("pat_cagr_mid", 12.0):
                s += 0.5
            elif pat_cagr < 0:
                s -= 1.5
            parts.append(f"PAT CAGR {pat_cagr:.1f}%")
        sc = _clamp(s)
        items.append({"label": "બિઝનેસ & ગ્રોથ", "score": f"{sc:.1f} / 10", "tone": _tone_for(sc)})
        reasons["બિઝનેસ & ગ્રોથ"] = ", ".join(parts)

    # 2. Cash & Forensic (weight CFO/PAT conversion honestly even if IPO proceeds reduce post-IPO D/E!)
    cfo_pat = cagr.get("cum_cfo_pat_pct")
    pre_de = latest_pm.get("de_ratio")
    post_de = val.get("post_de")
    de = post_de if post_de is not None else pre_de
    ac_status = ac.get("status")
    if cfo_pat is None and de is None and ac_status in (None, "unchecked"):
        items.append({"label": "કેશ & ફોરેન્સિક", "score": "NA", "tone": "amber"})
        reasons["કેશ & ફોરેન્સિક"] = "CFO/PAT, D/E અને Accounting Check ડેટા અપ્રાપ્ય."
    else:
        s = 6.0
        parts = []
        if cfo_pat is not None:
            if cfo_pat >= cf_cfg.get("cfo_pat_good", 70.0):
                s += 2.0
            elif cfo_pat >= cf_cfg.get("cfo_pat_ok", 40.0):
                s += 0.5
            elif cfo_pat < 0:
                s -= 2.5
            elif cfo_pat < 25.0:
                s -= 2.0
            else:
                s -= 1.0
            parts.append(f"CFO/PAT {cfo_pat:.1f}%")
        if de is not None:
            if de <= cf_cfg.get("de_low", 0.5):
                # Cap post-IPO debt-reduction boost when current cash conversion is weak
                s += 0.5 if (cfo_pat is not None and cfo_pat < 30.0) else 1.5
            elif de > cf_cfg.get("de_high", 1.5):
                s -= 1.5
            parts.append(f"D/E {de:.2f}x")
        if pre_de is not None and pre_de > cf_cfg.get("de_high", 1.5) and post_de is not None and post_de < pre_de:
            s -= 0.5
            parts.append(f"Pre D/E {pre_de:.2f}x")
        if ac_status == "error":
            s -= 2.5
            parts.append("Accounting Error")
        elif ac_status == "warning":
            s -= 0.5
            parts.append("AC Warning")
        elif ac_status == "ok":
            s += 0.5
            parts.append("AC OK")
        sc = _clamp(s)
        items.append({"label": "કેશ & ફોરેન્સિક", "score": f"{sc:.1f} / 10", "tone": _tone_for(sc)})
        reasons["કેશ & ફોરેન્સિક"] = ", ".join(parts)

    # 3. Valuation (never score Valuation from OFS % alone when P/E is unavailable!)
    pe = val.get("pe_fy_post")
    peer_avg = ind.get("live_peer_pe_avg") or ind.get("rhp_peer_pe_avg")
    ofs_pct = ipo.get("ofs_pct")
    if pe is None:
        items.append({"label": "વેલ્યુએશન", "score": "NA", "tone": "amber"})
        reasons["વેલ્યુએશન"] = "પ્રાઈસ બેન્ડ / P/E ઉપલબ્ધ નથી."
    else:
        s = 6.0
        parts = []
        if pe is not None and peer_avg and peer_avg > 0:
            prem_pct = (pe - peer_avg) / peer_avg * 100.0
            if prem_pct <= va_cfg.get("discount_pct_cheap", -15.0):
                s += 2.5
            elif prem_pct <= 0:
                s += 1.0
            elif prem_pct >= va_cfg.get("premium_pct_expensive", 45.0):
                s -= 2.5
            elif prem_pct >= va_cfg.get("premium_pct_rich", 20.0):
                s -= 1.0
            parts.append(f"P/E {pe:.1f}x vs Peers {peer_avg:.1f}x ({prem_pct:+.0f}%)")
        elif pe is not None:
            parts.append(f"P/E {pe:.1f}x")
        if ofs_pct is not None:
            if ofs_pct >= va_cfg.get("ofs_pct_heavy", 60.0):
                s -= 1.0
            elif (ipo.get("fresh_pct") or 0) >= va_cfg.get("fresh_pct_good", 60.0):
                s += 0.5
            parts.append(f"OFS {ofs_pct:.0f}%")
        sc = _clamp(s)
        items.append({"label": "વેલ્યુએશન", "score": f"{sc:.1f} / 10", "tone": _tone_for(sc)})
        reasons["વેલ્યુએશન"] = ", ".join(parts)

    # 4. Anchor Book
    qib = snap.get("qib_pct")
    mf_pct = anch.get("domestic_mf_pct")
    inv_cnt = anch.get("investor_count") or len(anch.get("investors") or [])
    if not anch.get("available") and qib is not None and qib <= 5.0:
        items.append({"label": "એન્કર બુક", "score": "3.0 / 10", "tone": "red"})
        reasons["એન્કર બુક"] = f"QIB {qib:g}% — No Anchor Round (સંસ્થાકીય પ્રાઈસ ડિસ્કવરી નથી)."
    elif not anch.get("available") and mf_pct is None:
        items.append({"label": "એન્કર બુક", "score": "NA", "tone": "amber"})
        reasons["એન્કર બુક"] = "Anchor બુક હજુ જાહેર નથી."
    else:
        s = 5.0
        parts = []
        if mf_pct is not None:
            if mf_pct >= an_cfg.get("mf_pct_strong", 40.0):
                s += 3.0
            elif mf_pct >= an_cfg.get("mf_pct_moderate", 20.0):
                s += 1.5
            elif mf_pct == 0:
                s -= 2.0
            parts.append(f"Domestic MF {mf_pct:.1f}%")
        if inv_cnt >= an_cfg.get("broad_investors_min", 10):
            s += 1.0
            parts.append(f"{inv_cnt} anchors")
        elif 0 < inv_cnt <= 5:
            s -= 1.0
            parts.append(f"Only {inv_cnt} anchors")
        sc = _clamp(s)
        items.append({"label": "એન્કર બુક", "score": f"{sc:.1f} / 10", "tone": _tone_for(sc)})
        reasons["એન્કર બુક"] = ", ".join(parts)

    # 5. BRLM & Listing
    open_cnt = brlm_stats.get("open_count") or 0
    open_pos = brlm_stats.get("open_pos") or 0
    d30_avg = brlm_stats.get("d30_avg")
    if open_cnt == 0:
        items.append({"label": "BRLM & લિસ્ટિંગ", "score": "NA", "tone": "dark"})
        reasons["BRLM & લિસ્ટિંગ"] = "BRLM past IPO ટ્રેક રેકોર્ડ અપ્રાપ્ય."
    else:
        rate = open_pos / open_cnt
        s = 5.0
        if rate >= br_cfg.get("open_pos_rate_good", 0.70):
            s += 2.0
        elif rate >= br_cfg.get("open_pos_rate_ok", 0.50):
            s += 0.5
        else:
            s -= 1.5
        parts = [f"Open +ve {open_pos}/{open_cnt}"]
        if d30_avg is not None:
            if d30_avg >= br_cfg.get("d30_avg_good", 10.0):
                s += 1.5
            elif d30_avg < br_cfg.get("d30_avg_bad", -5.0):
                s -= 1.5
            parts.append(f"30d avg {d30_avg:+.1f}%")
        sc = _clamp(s)
        items.append({"label": "BRLM & લિસ્ટિંગ", "score": f"{sc:.1f} / 10", "tone": "dark"})
        reasons["BRLM & લિસ્ટિંગ"] = ", ".join(parts)

    return {"items": items, "reasons": reasons, "method": "deterministic_rules_yaml"}
