"""Dynamic 10-page Blue / White / Black HTML Report Renderer with inline SVG Charts.
Reproduces the exact Oswal Cables institutional blueprint for ANY Mainboard or SME IPO.
"""
from __future__ import annotations

import html
import math
from typing import Any

from .schema import IPOReportData


def _e(val: Any) -> str:
    return html.escape("" if val is None else str(val))


def _fmt_cr(v: float | None, dec: int = 2, show_sign: bool = False) -> str:
    if v is None:
        return "NA"
    if show_sign:
        sign = "+" if v > 0 else ("−" if v < 0 else "")
        return f"{sign}₹{abs(v):,.{dec}f} Cr"
    if v < 0:
        return f"−₹{abs(v):,.{dec}f} Cr"
    return f"₹{v:,.{dec}f} Cr"


def _fmt_cr_short(v: float | None, dec: int = 2) -> str:
    if v is None:
        return "NA"
    if v < 0:
        return f"−₹{abs(v):,.{dec}f}"
    return f"₹{v:,.{dec}f}"


def _fmt_pct(v: float | None, dec: int = 1, show_sign: bool = False) -> str:
    if v is None:
        return "NA"
    if show_sign:
        sign = "+" if v > 0 else ("−" if v < 0 else "")
        return f"{sign}{abs(v):.{dec}f}%"
    if v < 0:
        return f"−{abs(v):.{dec}f}%"
    return f"{v:.{dec}f}%"


def _fmt_x(v: float | None, dec: int = 2) -> str:
    if v is None:
        return "NA"
    return f"{v:.{dec}f}x"


def _pill_cls(tone: str) -> str:
    return {
        "green": "p-green",
        "blue": "p-blue",
        "amber": "p-amber",
        "red": "p-red",
        "black": "p-black",
    }.get(tone, "p-blue")


def _ret_pill(v: float | None) -> str:
    if v is None:
        return "NA"
    if v > 0:
        return f'<span class="pill p-green">+{v:.2f}%</span>'
    if v == 0:
        return f'<span class="pill p-amber">0.00%</span>'
    return f'<span class="pill p-red">−{abs(v):.2f}%</span>'


# ===================== DYNAMIC INLINE SVG CHARTS =====================

def _svg_geo_mix(report: IPOReportData) -> str:
    rows = report.business.geo_mix
    if not rows:
        return '<div class="svg-empty">ભૌગોલિક મિક્સ ડેટા RHP/DRHP માં ઉપલબ્ધ નથી</div>'
    n = len(rows)
    bar_w = min(40, int(190 / max(n, 1)))
    gap = (250 - n * bar_w) / (n + 1)
    bars = []
    for i, r in enumerate(rows):
        x = 40 + gap + i * (bar_w + gap)
        exp_h = max(0.0, min(100.0, r.export_pct)) * 0.90
        dom_h = max(0.0, min(100.0, r.domestic_pct)) * 0.90
        exp_y = 110 - exp_h
        dom_y = exp_y - dom_h
        fill_exp = "#2563EB" if i == n - 1 else "#1D4ED8"
        stroke = ' stroke="#0A0F1C" stroke-width="1"' if i == n - 1 else ""
        bars.append(f'<rect x="{x:.1f}" y="{exp_y:.1f}" width="{bar_w}" height="{exp_h:.1f}" fill="{fill_exp}"{stroke}/>')
        bars.append(f'<rect x="{x:.1f}" y="{dom_y:.1f}" width="{bar_w}" height="{dom_h:.1f}" fill="#0F172A"/>')
        if exp_h >= 14:
            bars.append(f'<text x="{x+bar_w/2:.1f}" y="{exp_y+exp_h/2+3:.1f}" text-anchor="middle" font-size="7.6" fill="#fff" font-weight="700">{r.export_pct:.0f}%</text>')
        if dom_h >= 14:
            bars.append(f'<text x="{x+bar_w/2:.1f}" y="{dom_y+dom_h/2+3:.1f}" text-anchor="middle" font-size="7.6" fill="#BFDBFE" font-weight="700">{r.domestic_pct:.0f}%</text>')
        lbl_col = "#1D4ED8" if i == n - 1 else "#0A0F1C"
        bars.append(f'<text x="{x+bar_w/2:.1f}" y="123" text-anchor="middle" font-size="8" fill="{lbl_col}" font-weight="700">{_e(r.period)}</text>')

    return f'''<svg viewBox="0 0 320 140" width="100%" height="132">
      <line x1="34" y1="20" x2="305" y2="20" stroke="#E2E8F0" stroke-dasharray="3,2"/>
      <line x1="34" y1="50" x2="305" y2="50" stroke="#E2E8F0" stroke-dasharray="3,2"/>
      <line x1="34" y1="80" x2="305" y2="80" stroke="#E2E8F0" stroke-dasharray="3,2"/>
      <line x1="34" y1="110" x2="305" y2="110" stroke="#0A0F1C" stroke-width="1.2"/>
      <text x="29" y="23" text-anchor="end" font-size="8" fill="#475569">100%</text>
      <text x="29" y="53" text-anchor="end" font-size="8" fill="#475569">66%</text>
      <text x="29" y="83" text-anchor="end" font-size="8" fill="#475569">33%</text>
      <text x="29" y="113" text-anchor="end" font-size="8" fill="#475569">0%</text>
      {''.join(bars)}
      <rect x="85" y="130" width="9" height="7" fill="#1D4ED8"/>
      <text x="98" y="137" font-size="8" fill="#0A0F1C" font-weight="700">એક્સપોર્ટ</text>
      <rect x="195" y="130" width="9" height="7" fill="#0F172A"/>
      <text x="208" y="137" font-size="8" fill="#0A0F1C" font-weight="700">ડોમેસ્ટિક</text>
    </svg>'''


def _svg_concentration(report: IPOReportData) -> str:
    b = report.business
    items = [
        ("Top 1 ગ્રાહક", b.top1_customer_pct, "#2563EB", "#1E3A8A"),
        ("Top 5 ગ્રાહકો", b.top5_customer_pct, "#1D4ED8", "#1E3A8A"),
        ("Top 10 ગ્રાહકો", b.top10_customer_pct, "#DC2626" if (b.top10_customer_pct or 0) >= 60 else "#1D4ED8", "#991B1B" if (b.top10_customer_pct or 0) >= 60 else "#1E3A8A"),
        ("Repeat ગ્રાહક ✓", b.repeat_customer_pct, "#059669", "#065F46"),
        ("Top 10 સપ્લાયર", b.top10_supplier_pct, "#0A0F1C", "#0A0F1C"),
        ("આયાતી કાચો માલ", b.imported_rm_pct, "#64748B", "#334155"),
    ]
    rows_svg = []
    for idx, (lbl, val, fill, txt_col) in enumerate(items):
        y = 22 + idx * 20
        pct = max(0.0, min(100.0, val)) if val is not None else 0.0
        w = pct * 1.65
        val_txt = f"{val:.1f}%" if val is not None else "NA"
        rows_svg.append(
            f'<text x="4" y="{y}">{_e(lbl)}</text>'
            f'<rect x="108" y="{y-9}" width="165" height="12" rx="3" fill="#E2E8F0"/>'
            f'<rect x="108" y="{y-9}" width="{w:.1f}" height="12" rx="3" fill="{fill}"/>'
            f'<text x="278" y="{y}" font-size="8.4" fill="{txt_col}">{val_txt}</text>'
        )
    return f'<svg viewBox="0 0 320 140" width="100%" height="132"><g font-size="8.1" font-weight="700" fill="#0F172A">{"".join(rows_svg)}</g></svg>'


def _svg_capacity(report: IPOReportData) -> str:
    rows = report.business.capacity_rows
    if not rows:
        return '<div class="svg-empty">ક્ષમતા વપરાશ (Capacity Utilization) ડેટા RHP/DRHP માં ઉપલબ્ધ નથી / સેવા-આધારિત બિઝનેસ</div>'
    h = 28 + len(rows) * 28
    parts = [
        f'<line x1="150" y1="15" x2="620" y2="15" stroke="#E2E8F0"/>',
        f'<line x1="549.5" y1="14" x2="549.5" y2="{h-14}" stroke="#DC2626" stroke-width="1.3" stroke-dasharray="4,2"/>',
        '<text x="549.5" y="11" text-anchor="middle" font-size="7.8" fill="#DC2626" font-weight="800">85% લક્ષ્ય</text>',
    ]
    for i, r in enumerate(rows):
        y = 21 + i * 28
        pw = max(0.0, min(100.0, r.prev_fy_pct or 0.0)) * 4.7
        lw = max(0.0, min(100.0, r.latest_pct or 0.0)) * 4.7
        prev_txt = f"{r.prev_fy_label}: {r.prev_fy_pct:.1f}%" if r.prev_fy_pct is not None else f"{r.prev_fy_label}: NA"
        lat_txt = f"{r.latest_pct:.1f}% {r.latest_label}" if r.latest_pct is not None else f"{r.latest_label}: NA"
        parts.append(
            f'<text x="6" y="{y+13}" font-size="8.8" font-weight="800" fill="#0A0F1C">{_e(r.unit_name)}</text>'
            f'<text x="6" y="{y+22}" font-size="7.3" fill="#64748B">{_e(r.capacity_label)}</text>'
            f'<rect x="150" y="{y}" width="470" height="8" rx="2" fill="#F1F5F9"/>'
            f'<rect x="150" y="{y}" width="{pw:.1f}" height="8" rx="2" fill="#94A3B8"/>'
            f'<text x="{min(542, 155+pw):.1f}" y="{y+7}" font-size="7.3" fill="#475569" font-weight="700">{_e(prev_txt)}</text>'
            f'<rect x="150" y="{y+11}" width="470" height="10" rx="2" fill="#F1F5F9"/>'
            f'<rect x="150" y="{y+11}" width="{lw:.1f}" height="10" rx="2" fill="#1D4ED8"/>'
            f'<text x="626" y="{y+19}" font-size="8" fill="#1D4ED8" font-weight="800">{_e(lat_txt)}</text>'
        )
    return f'<svg viewBox="0 0 680 {h}" width="100%" height="{min(115, max(78, h))}">{"".join(parts)}</svg>'


def _svg_rev_pat(report: IPOReportData) -> str:
    periods = list(reversed(report.financials.periods))  # oldest -> newest
    if not periods:
        return '<div class="svg-empty">નાણાકીય ડેટા ઉપલબ્ધ નથી</div>'
    max_rev = max([abs(p.revenue_cr or 0.0) for p in periods] + [1.0]) * 1.15
    max_pat = max([abs(p.pat_cr or 0.0) for p in periods] + [1.0]) * 1.35
    n = len(periods)
    bw = min(40, int(190 / max(n, 1)))
    gap = (260 - n * bw) / (n + 1)
    parts = [
        '<line x1="36" y1="22" x2="305" y2="22" stroke="#E2E8F0" stroke-dasharray="2,2"/>',
        '<line x1="36" y1="54" x2="305" y2="54" stroke="#E2E8F0" stroke-dasharray="2,2"/>',
        '<line x1="36" y1="86" x2="305" y2="86" stroke="#E2E8F0" stroke-dasharray="2,2"/>',
        '<line x1="36" y1="118" x2="305" y2="118" stroke="#0A0F1C" stroke-width="1.2"/>',
        f'<text x="31" y="25" text-anchor="end" font-size="7.3" fill="#475569">{max_rev:.0f}</text>',
        f'<text x="31" y="57" text-anchor="end" font-size="7.3" fill="#475569">{max_rev*0.67:.0f}</text>',
        f'<text x="31" y="89" text-anchor="end" font-size="7.3" fill="#475569">{max_rev*0.33:.0f}</text>',
        '<text x="31" y="121" text-anchor="end" font-size="7.3" fill="#475569">0</text>',
    ]
    bar_colors = ["#1E3A8A", "#1D4ED8", "#3B82F6", "#0A0F1C"]
    pts = []
    for i, p in enumerate(periods):
        x = 38 + gap + i * (bw + gap)
        rv = p.revenue_cr or 0.0
        pv = p.pat_cr or 0.0
        bh = max(2.0, (max(0.0, rv) / max_rev) * 96.0)
        by = 118 - bh
        col = bar_colors[i % len(bar_colors)]
        if i == n - 1:
            col = "#0A0F1C"
        stroke = ' stroke="#2563EB" stroke-width="1.4"' if i == n - 1 else ""
        parts.append(f'<rect x="{x:.1f}" y="{by:.1f}" width="{bw}" height="{bh:.1f}" rx="2" fill="{col}"{stroke}/>')
        r_lbl = f"₹{rv:,.0f}" if p.revenue_cr is not None else "NA"
        parts.append(f'<text x="{x+bw/2:.1f}" y="{by-4:.1f}" text-anchor="middle" font-size="7.6" fill="{"#1D4ED8" if i==n-1 else "#0A0F1C"}" font-weight="800">{r_lbl}</text>')
        if p.pat_cr is not None:
            py = 114 - max(0.0, (max(0.0, pv) / max_pat) * 42.0)
            pts.append((x + bw / 2, py, pv, i == n - 1))
        parts.append(f'<text x="{x+bw/2:.1f}" y="131" text-anchor="middle" font-size="7.8" fill="{"#1D4ED8" if i==n-1 else "#0A0F1C"}" font-weight="700">{_e(p.label)}</text>')

    if len(pts) > 1:
        line_str = " ".join(f"{cx:.1f},{cy:.1f}" for cx, cy, _, _ in pts)
        parts.append(f'<polyline points="{line_str}" fill="none" stroke="#60A5FA" stroke-width="2.4"/>')
    for cx, cy, pv, is_last in pts:
        fill_c = "#FCD34D" if is_last else "#FFFFFF"
        txt_c = "#FCD34D" if is_last else "#FFFFFF"
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{4 if is_last else 3.4}" fill="{fill_c}" stroke="#0A0F1C" stroke-width="1.4"/>')
        parts.append(f'<text x="{cx:.1f}" y="{cy-7:.1f}" text-anchor="middle" font-size="7.2" fill="{txt_c}" font-weight="800">{pv:.1f}</text>')

    parts.append('<rect x="65" y="140" width="9" height="7" fill="#1D4ED8"/><text x="78" y="146" font-size="7.8" fill="#0A0F1C" font-weight="700">આવક (₹ Cr)</text>')
    parts.append('<line x1="160" y1="143" x2="176" y2="143" stroke="#60A5FA" stroke-width="2.4"/><text x="180" y="146" font-size="7.8" fill="#0A0F1C" font-weight="700">PAT (₹ Cr, અલગ સ્કેલ)</text>')
    return f'<svg viewBox="0 0 320 155" width="100%" height="148">{"".join(parts)}</svg>'


def _svg_cfo_pat(report: IPOReportData) -> str:
    periods = list(reversed(report.financials.periods))
    if not periods:
        return '<div class="svg-empty">કેશ ફ્લો ડેટા ઉપલબ્ધ નથી</div>'
    max_pos = max([max(0.0, p.pat_cr or 0.0, p.cfo_cr or 0.0) for p in periods] + [1.0]) * 1.25
    max_neg = max([max(0.0, -(p.pat_cr or 0.0), -(p.cfo_cr or 0.0)) for p in periods] + [0.0]) * 1.15
    total_range = max_pos + max_neg
    usable_h = 98.0
    zero_y = 24.0 + (max_pos / total_range) * usable_h
    scale = usable_h / total_range

    n = len(periods)
    pair_w = 38
    gap = (255 - n * pair_w) / (n + 1)
    parts = [
        f'<line x1="36" y1="24" x2="305" y2="24" stroke="#E2E8F0" stroke-dasharray="2,2"/>',
        f'<line x1="36" y1="{zero_y:.1f}" x2="305" y2="{zero_y:.1f}" stroke="#0A0F1C" stroke-width="1.3"/>',
        f'<text x="31" y="27" text-anchor="end" font-size="7.2" fill="#475569">+{max_pos:.0f}</text>',
        f'<text x="31" y="{zero_y+3:.1f}" text-anchor="end" font-size="7.2" fill="#0A0F1C" font-weight="700">0</text>',
    ]
    if max_neg > 0:
        parts.append(f'<line x1="36" y1="122" x2="305" y2="122" stroke="#FCA5A5" stroke-dasharray="2,2"/>')
        parts.append(f'<text x="31" y="125" text-anchor="end" font-size="7.2" fill="#991B1B">−{max_neg:.0f}</text>')

    for i, p in enumerate(periods):
        x = 38 + gap + i * (pair_w + gap)
        pv = p.pat_cr or 0.0
        cv = p.cfo_cr or 0.0
        # PAT
        ph = abs(pv) * scale
        py = zero_y - ph if pv >= 0 else zero_y
        parts.append(f'<rect x="{x:.1f}" y="{py:.1f}" width="17" height="{max(1.5, ph):.1f}" fill="#0A0F1C"/>')
        p_lbl_y = (py - 3) if pv >= 0 else (py + ph + 8)
        p_txt = f"{pv:.1f}" if p.pat_cr is not None else "NA"
        parts.append(f'<text x="{x+8.5:.1f}" y="{p_lbl_y:.1f}" text-anchor="middle" font-size="6.7" fill="#0A0F1C" font-weight="700">{p_txt}</text>')
        # CFO
        ch = abs(cv) * scale
        cy = zero_y - ch if cv >= 0 else zero_y
        c_col = "#DC2626" if (p.cfo_cr is not None and cv < 0) else ("#059669" if (p.cfo_cr is not None and cv >= pv and pv > 0) else "#2563EB")
        parts.append(f'<rect x="{x+19:.1f}" y="{cy:.1f}" width="17" height="{max(1.5, ch):.1f}" fill="{c_col}"/>')
        c_lbl_y = (cy - 3) if cv >= 0 else (cy + ch + 8)
        c_txt = "NA" if p.cfo_cr is None else (f"−{abs(cv):.1f}" if cv < 0 else f"{cv:.1f}")
        parts.append(f'<text x="{x+27.5:.1f}" y="{c_lbl_y:.1f}" text-anchor="middle" font-size="6.7" fill="{c_col}" font-weight="800">{c_txt}</text>')
        parts.append(f'<text x="{x+18:.1f}" y="146" text-anchor="middle" font-size="7.8" font-weight="700" fill="{"#991B1B" if (p.cfo_cr is not None and cv<0) else "#0A0F1C"}">{_e(p.label)}</text>')

    parts.append('<rect x="44" y="6" width="8" height="6" fill="#0A0F1C"/><text x="55" y="12" font-size="7.3" fill="#0A0F1C" font-weight="700">PAT</text>')
    parts.append('<rect x="92" y="6" width="8" height="6" fill="#2563EB"/><text x="103" y="12" font-size="7.3" fill="#0A0F1C" font-weight="700">CFO (+ve)</text>')
    parts.append('<rect x="172" y="6" width="8" height="6" fill="#DC2626"/><text x="183" y="12" font-size="7.3" fill="#991B1B" font-weight="700">નેગેટિવ CFO</text>')
    return f'<svg viewBox="0 0 320 155" width="100%" height="148">{"".join(parts)}</svg>'


def _svg_ccc(report: IPOReportData) -> str:
    pms = list(reversed(report.computed.get("period_metrics", [])))
    if not pms:
        return '<div class="svg-empty">વર્કિંગ કેપિટલ ડેટા ઉપલબ્ધ નથી</div>'
    vals = [
        v for pm in pms
        for v in (pm.get("deb_days"), pm.get("inv_days"), pm.get("pay_days"), abs(pm["ccc_days"]) if pm.get("ccc_days") is not None else None)
        if v is not None
    ]
    if not vals:
        return '<div class="svg-empty">વર્કિંગ કેપિટલ (Debtor / Inventory / Payable Days) ડેટા અપ્રાપ્ય — NA</div>'
    max_d = max(vals + [10.0]) * 1.15
    max_d = max(50.0, math.ceil(max_d / 25.0) * 25.0)
    scale = 480.0 / max_d
    h = 46 + len(pms) * 31
    parts = [
        f'<line x1="95" y1="14" x2="95" y2="{h-32}" stroke="#0A0F1C" stroke-width="1.2"/>',
        f'<line x1="{95+max_d*0.33*scale:.1f}" y1="14" x2="{95+max_d*0.33*scale:.1f}" y2="{h-32}" stroke="#E2E8F0" stroke-dasharray="2,2"/>',
        f'<line x1="{95+max_d*0.67*scale:.1f}" y1="14" x2="{95+max_d*0.67*scale:.1f}" y2="{h-32}" stroke="#E2E8F0" stroke-dasharray="2,2"/>',
        f'<text x="95" y="{h-20}" text-anchor="middle" font-size="7.4" fill="#475569" font-weight="700">0d</text>',
        f'<text x="{95+max_d*0.33*scale:.1f}" y="{h-20}" text-anchor="middle" font-size="7.4" fill="#475569" font-weight="700">{max_d*0.33:.0f}d</text>',
        f'<text x="{95+max_d*0.67*scale:.1f}" y="{h-20}" text-anchor="middle" font-size="7.4" fill="#475569" font-weight="700">{max_d*0.67:.0f}d</text>',
        f'<text x="575" y="{h-20}" text-anchor="middle" font-size="7.4" fill="#475569" font-weight="700">{max_d:.0f}d</text>',
    ]
    for i, pm in enumerate(pms):
        y = 18 + i * 31
        deb_v = pm.get("deb_days")
        inv_v = pm.get("inv_days")
        pay_v = pm.get("pay_days")
        ccc_v = pm.get("ccc_days")
        deb_col = "#DC2626" if (deb_v is not None and deb_v > 120) else "#0A0F1C"
        ccc_col = "#64748B" if ccc_v is None else ("#D97706" if ccc_v > 75 else ("#059669" if ccc_v < 40 else "#1D4ED8"))
        parts.append(f'<text x="8" y="{y+16}" font-size="8.6" font-weight="800" fill="{deb_col}">{_e(pm["label"])}</text>')
        if deb_v is not None:
            dw = max(1.0, deb_v * scale)
            parts.append(f'<rect x="95" y="{y}" width="{dw:.1f}" height="6" fill="{deb_col}"/>')
            parts.append(f'<text x="{95+dw+5:.1f}" y="{y+6}" font-size="7.2" fill="{deb_col}" font-weight="700">Deb {deb_v:.1f}d</text>')
        else:
            parts.append(f'<text x="100" y="{y+6}" font-size="7.2" fill="#64748B" font-weight="700">Deb NA</text>')
        if inv_v is not None:
            iw = max(1.0, inv_v * scale)
            parts.append(f'<rect x="95" y="{y+7}" width="{iw:.1f}" height="6" fill="#60A5FA"/>')
        if pay_v is not None:
            pw = max(1.0, pay_v * scale)
            parts.append(f'<rect x="95" y="{y+14}" width="{pw:.1f}" height="6" fill="#94A3B8"/>')
        if ccc_v is not None:
            cw = max(1.0, max(0.0, ccc_v) * scale)
            parts.append(f'<rect x="95" y="{y+21}" width="{cw:.1f}" height="6" fill="{ccc_col}"/>')
            parts.append(f'<text x="{95+cw+5:.1f}" y="{y+27}" font-size="7.4" fill="{ccc_col}" font-weight="800">CCC: {ccc_v:.1f}d</text>')
        else:
            parts.append(f'<text x="100" y="{y+27}" font-size="7.4" fill="#64748B" font-weight="800">CCC: NA</text>')
    parts.append(
        f'<g font-size="7.8" font-weight="700">'
        f'<rect x="115" y="{h-11}" width="9" height="6" fill="#0A0F1C"/><text x="128" y="{h-5}" fill="#0A0F1C">Debtor Days</text>'
        f'<rect x="210" y="{h-11}" width="9" height="6" fill="#60A5FA"/><text x="223" y="{h-5}" fill="#0A0F1C">Inventory Days</text>'
        f'<rect x="315" y="{h-11}" width="9" height="6" fill="#94A3B8"/><text x="328" y="{h-5}" fill="#0A0F1C">Payable Days</text>'
        f'<rect x="440" y="{h-11}" width="9" height="6" fill="#1D4ED8"/><text x="453" y="{h-5}" fill="#1D4ED8">Net CCC (Deb + Inv − Pay)</text>'
        f'</g>'
    )
    return f'<svg viewBox="0 0 660 {h}" width="100%" height="{min(168, h)}">{"".join(parts)}</svg>'


def _svg_industry_tam(report: IPOReportData) -> str:
    bars = report.industry.tam_bars
    if not bars:
        return '<div class="svg-empty">ઇન્ડસ્ટ્રી TAM ડેટા RHP/DRHP માં ઉપલબ્ધ નથી</div>'
    max_v = max([max(b.base_val, b.forecast_val) for b in bars] + [1.0]) * 1.15
    scale = 86.0 / max_v
    n = len(bars)
    slot = 560.0 / max(n, 1)
    parts = [
        '<line x1="55" y1="20" x2="640" y2="20" stroke="#E2E8F0" stroke-dasharray="2,2"/>',
        '<line x1="55" y1="63" x2="640" y2="63" stroke="#E2E8F0" stroke-dasharray="2,2"/>',
        '<line x1="55" y1="106" x2="640" y2="106" stroke="#0A0F1C" stroke-width="1.2"/>',
        f'<text x="48" y="23" text-anchor="end" font-size="7.4" fill="#475569">{max_v:.0f}</text>',
        f'<text x="48" y="66" text-anchor="end" font-size="7.4" fill="#475569">{max_v/2:.0f}</text>',
        '<text x="48" y="109" text-anchor="end" font-size="7.4" fill="#475569">0</text>',
        f'<rect x="75" y="4" width="9" height="7" fill="#60A5FA"/><text x="88" y="11" font-size="7.5" font-weight="700" fill="#0A0F1C">બેઝ વર્ષ ({_e(report.industry.unit_label)})</text>',
        f'<rect x="210" y="4" width="9" height="7" fill="#0A0F1C"/><text x="223" y="11" font-size="7.5" font-weight="700" fill="#0A0F1C">અંદાજિત {_e(report.industry.global_note)}</text>',
    ]
    for i, b in enumerate(bars):
        cx = 70 + i * slot + slot / 2
        bw = min(46, int(slot * 0.28))
        bh1 = max(3.0, b.base_val * scale)
        bh2 = max(3.0, b.forecast_val * scale)
        c1 = "#60A5FA" if b.highlight else "#94A3B8"
        c2 = "#1D4ED8" if b.highlight else "#0A0F1C"
        pill_bg = "#DBEAFE" if b.highlight else "#E2E8F0"
        pill_tx = "#1E3A8A" if b.highlight else "#0A0F1C"
        parts.append(
            f'<rect x="{cx-bw-2:.1f}" y="{106-bh1:.1f}" width="{bw}" height="{bh1:.1f}" fill="{c1}"/>'
            f'<rect x="{cx+2:.1f}" y="{106-bh2:.1f}" width="{bw}" height="{bh2:.1f}" fill="{c2}"/>'
            f'<text x="{cx-bw/2-2:.1f}" y="{102-bh1:.1f}" text-anchor="middle" font-size="7.3" fill="#475569" font-weight="700">{_e(b.base_label)}</text>'
            f'<text x="{cx+bw/2+2:.1f}" y="{102-bh2:.1f}" text-anchor="middle" font-size="7.4" fill="#0A0F1C" font-weight="800">{_e(b.forecast_label)}</text>'
            f'<text x="{cx:.1f}" y="119" text-anchor="middle" font-size="8.2" font-weight="800" fill="#0A0F1C">{_e(b.name)}</text>'
            f'<rect x="{cx-40:.1f}" y="123" width="80" height="13" rx="6" fill="{pill_bg}"/>'
            f'<text x="{cx:.1f}" y="132" text-anchor="middle" font-size="7.4" font-weight="800" fill="{pill_tx}">CAGR: {b.cagr_pct:.2f}%</text>'
        )
    return f'<svg viewBox="0 0 660 140" width="100%" height="134">{"".join(parts)}</svg>'


def _svg_pe_comparison(report: IPOReportData) -> str:
    val = report.computed.get("valuation", {})
    entries: list[tuple[str, float, str, str, str]] = []
    for p in report.peers.peers:
        if p.is_outlier or p.live_pe is None or p.live_pe <= 0:
            continue
        col = "#059669" if p.is_closest else "#0F172A"
        tx_col = "#065F46" if p.is_closest else "#0F172A"
        note = f"{p.live_pe:.1f}x" + (" ★" if p.is_closest else "")
        entries.append((p.name, p.live_pe, col, tx_col, note))

    if val.get("pe_stub_post"):
        entries.append((f"{report.snapshot.company_name_en.split()[0]} (H1 Ann.)", val["pe_stub_post"], "#1D4ED8", "#1D4ED8", f"{val['pe_stub_post']:.1f}x"))
    if val.get("pe_fy_post"):
        entries.append((f"{report.snapshot.company_name_en.split()[0]} ({val.get('latest_fy_label','FY')})", val["pe_fy_post"], "#DC2626", "#991B1B", f"{val['pe_fy_post']:.1f}x"))

    if not entries:
        return '<div class="svg-empty">P/E સરખામણી માટે લાઈવ/વેલ્યુએશન ડેટા ઉપલબ્ધ નથી</div>'

    entries.sort(key=lambda x: x[1])
    max_pe = max(x[1] for x in entries) * 1.12
    scale = 435.0 / max(max_pe, 10.0)
    h = 24 + len(entries) * 16.5
    avg_pe = report.industry.live_peer_pe_avg
    parts = [f'<line x1="150" y1="14" x2="150" y2="{h-4}" stroke="#0A0F1C" stroke-width="1.2"/>']
    if avg_pe and avg_pe > 0:
        ax = 150 + min(435, avg_pe * scale)
        parts.append(f'<line x1="{ax:.1f}" y1="14" x2="{ax:.1f}" y2="{h-4}" stroke="#1D4ED8" stroke-width="1.3" stroke-dasharray="4,2"/>')
        parts.append(f'<text x="{ax:.1f}" y="10" text-anchor="middle" font-size="7.4" fill="#1D4ED8" font-weight="800">સરેરાશ: {avg_pe:.1f}x</text>')

    for i, (nm, pe, fill, tx, note) in enumerate(entries):
        y = 20 + i * 16.5
        w = max(4.0, pe * scale)
        parts.append(
            f'<text x="142" y="{y+9}" text-anchor="end" font-size="8.1" font-weight="700" fill="{tx if fill in ("#1D4ED8","#DC2626") else "#0A0F1C"}">{_e(nm[:22])}</text>'
            f'<rect x="150" y="{y}" width="{w:.1f}" height="10.5" rx="2" fill="{fill}"/>'
            f'<rect x="{154+w:.1f}" y="{y-0.5:.1f}" width="{max(36, len(note)*5.2):.1f}" height="11.5" rx="2" fill="#FFFFFF"/>'
            f'<text x="{156+w:.1f}" y="{y+8.5}" font-size="8" font-weight="800" fill="{tx}">{_e(note)}</text>'
        )
    return f'<svg viewBox="0 0 660 {h:.0f}" width="100%" height="{min(165, max(90, int(h)))}">{"".join(parts)}</svg>'


def _svg_liabilities(report: IPOReportData) -> str:
    lbs = report.moat_risks.liabilities
    if not lbs:
        return '<div class="svg-empty">કોન્ટિન્જન્ટ લાયેબિલિટીઝ ડેટા ઉપલબ્ધ નથી</div>'
    max_pct = max([(lb.pct_of_nw or 0.0) for lb in lbs] + [10.0]) * 1.08
    scale = 410.0 / max_pct
    h = 16 + len(lbs) * 22
    parts = []
    for i, lb in enumerate(lbs):
        y = 12 + i * 22
        pct = lb.pct_of_nw or 0.0
        w = max(6.0, min(420.0, pct * scale))
        short_note = (lb.note or "")[:36] + ("…" if len(lb.note or "") > 36 else "")
        txt = f"₹{lb.amount_cr:.2f} Cr ({pct:.2f}% of NW)" + (f" — {short_note}" if short_note else "")
        if w > 310:
            parts.append(
                f'<text x="8" y="{y+10}" font-size="8.4" font-weight="700" fill="#0A0F1C">{_e(lb.label)}</text>'
                f'<rect x="175" y="{y}" width="420" height="13" rx="3" fill="#F1F5F9"/>'
                f'<rect x="175" y="{y}" width="{w:.1f}" height="13" rx="2" fill="{lb.color}"/>'
                f'<text x="182" y="{y+10}" font-size="7.5" font-weight="700" fill="#FFFFFF">{_e(txt[:48])}</text>'
            )
        else:
            max_chars = max(24, int((480 - w) / 4.3))
            disp_txt = txt if len(txt) <= max_chars else f"₹{lb.amount_cr:.2f} Cr ({pct:.2f}% of NW)"
            parts.append(
                f'<text x="8" y="{y+10}" font-size="8.4" font-weight="700" fill="#0A0F1C">{_e(lb.label)}</text>'
                f'<rect x="175" y="{y}" width="420" height="13" rx="3" fill="#F1F5F9"/>'
                f'<rect x="175" y="{y}" width="{w:.1f}" height="13" rx="2" fill="{lb.color}"/>'
                f'<text x="{182+w:.1f}" y="{y+10}" font-size="7.6" font-weight="700" fill="#0A0F1C">{_e(disp_txt)}</text>'
            )
    return f'<svg viewBox="0 0 660 {h}" width="100%" height="{min(115, max(54, h))}">{"".join(parts)}</svg>'


def _svg_quota_donut(qib: float, nib: float, ret: float, total_cr: float | None, shares_cr: float | None) -> str:
    circ = 2 * math.pi * 60
    segs = [
        ("QIB", max(0.0, qib), "#0A0F1C"),
        ("NII", max(0.0, nib), "#60A5FA"),
        ("Retail", max(0.0, ret), "#1D4ED8"),
    ]
    circles = ['<circle cx="90" cy="90" r="60" fill="none" stroke="#E2E8F0" stroke-width="26"/>']
    offset = 0.0
    for _, pct, col in segs:
        if pct <= 0:
            continue
        dash = circ * pct / 100.0
        circles.append(
            f'<circle cx="90" cy="90" r="60" fill="none" stroke="{col}" stroke-width="26" '
            f'stroke-dasharray="{dash:.1f} {circ:.1f}" stroke-dashoffset="{-offset:.1f}" transform="rotate(-90 90 90)"/>'
        )
        offset += dash
    amt_lbl = f"₹{total_cr:.1f} Cr" if total_cr else "Quota"
    sh_lbl = f"{shares_cr:.2f} Cr શેર" if shares_cr else "No Anchor"
    return (
        f'<svg viewBox="0 0 180 180" width="142" height="142" style="flex-shrink:0;">'
        f'{"".join(circles)}'
        f'<text x="90" y="86" text-anchor="middle" font-size="13.5" font-weight="800" fill="#0A0F1C">{_e(amt_lbl)}</text>'
        f'<text x="90" y="101" text-anchor="middle" font-size="8.6" font-weight="700" fill="#1D4ED8">{_e(sh_lbl)}</text>'
        f'</svg>'
    )


def _svg_anchor_donut(report: IPOReportData) -> str:
    a = report.anchor
    circ = 2 * math.pi * 60  # 376.99
    segs = [
        ("MF", a.domestic_mf_pct or 0.0, "#1D4ED8"),
        ("Ins", a.insurance_pct or 0.0, "#0D9488"),
        ("AIF", a.aif_pct or 0.0, "#60A5FA"),
        ("FII", a.fii_sovereign_pct or 0.0, "#059669"),
        ("Corp", a.corp_nbfc_pct or 0.0, "#0A0F1C"),
    ]
    circles = ['<circle cx="90" cy="90" r="60" fill="none" stroke="#E2E8F0" stroke-width="26"/>']
    offset = 0.0
    for _, pct, col in segs:
        if pct <= 0:
            continue
        dash = circ * pct / 100.0
        circles.append(
            f'<circle cx="90" cy="90" r="60" fill="none" stroke="{col}" stroke-width="26" '
            f'stroke-dasharray="{dash:.1f} {circ:.1f}" stroke-dashoffset="{-offset:.1f}" transform="rotate(-90 90 90)"/>'
        )
        offset += dash
    amt_lbl = f"₹{a.total_amount_cr:.1f} Cr" if a.total_amount_cr else "NA"
    cnt_lbl = f"{a.investor_count} એન્કર" if a.investor_count else "T-1"
    return (
        f'<svg viewBox="0 0 180 180" width="142" height="142" style="flex-shrink:0;">'
        f'{"".join(circles)}'
        f'<text x="90" y="86" text-anchor="middle" font-size="13.5" font-weight="800" fill="#0A0F1C">{_e(amt_lbl)}</text>'
        f'<text x="90" y="101" text-anchor="middle" font-size="8.8" font-weight="700" fill="#1D4ED8">{_e(cnt_lbl)}</text>'
        f'</svg>'
    )


def _svg_brlm_avg(report: IPOReportData) -> str:
    b = report.computed.get("brlm", {})
    vals = [
        ("Listing Open", b.get("open_avg"), f"({b.get('open_pos',0)}/{b.get('open_count',0)} પોઝિટિવ)"),
        ("+30 દિવસ", b.get("d30_avg"), f"({b.get('d30_pos',0)}/{b.get('d30_count',0)} પોઝિટિવ)"),
        ("+90 દિવસ", b.get("d90_avg"), f"({b.get('d90_pos',0)}/{b.get('d90_count',0)} પોઝિટિવ)"),
        ("+180 દિવસ", b.get("d180_avg"), f"({b.get('d180_pos',0)}/{b.get('d180_count',0)} પોઝિટિવ)"),
    ]
    valid = [v[1] for v in vals if v[1] is not None]
    if not valid:
        return '<div class="svg-empty">BRLM પોસ્ટ-લિસ્ટિંગ ટ્રેક રેકોર્ડ ઉપલબ્ધ નથી</div>'
    max_pos = max(max(valid), 5.0) * 1.35
    max_neg = max(max([-x for x in valid]), 5.0) * 1.35
    usable = 102.0
    zero_y = 22.0 + (max_pos / (max_pos + max_neg)) * usable
    scale = usable / (max_pos + max_neg)

    parts = [
        f'<line x1="65" y1="22" x2="625" y2="22" stroke="#E2E8F0" stroke-dasharray="2,2"/>',
        f'<line x1="65" y1="{zero_y:.1f}" x2="625" y2="{zero_y:.1f}" stroke="#0A0F1C" stroke-width="1.4"/>',
        f'<text x="58" y="25" text-anchor="end" font-size="7.8" fill="#475569">+{max_pos:.0f}%</text>',
        f'<text x="58" y="{zero_y+3:.1f}" text-anchor="end" font-size="7.8" fill="#0A0F1C" font-weight="800">0%</text>',
        f'<text x="58" y="127" text-anchor="end" font-size="7.8" fill="#991B1B">−{max_neg:.0f}%</text>',
    ]
    colors = ["#1D4ED8", "#F59E0B", "#DC2626", "#0A0F1C"]
    for i, (lbl, val, sub) in enumerate(vals):
        cx = 153 + i * 130
        if val is not None:
            bh = max(2.0, abs(val) * scale)
            by = zero_y - bh if val >= 0 else zero_y
            col = colors[i] if val < 0 or i == 0 else "#059669"
            parts.append(f'<rect x="{cx-38}" y="{by:.1f}" width="76" height="{bh:.1f}" rx="2" fill="{col}"/>')
            ty = (by - 5) if val >= 0 else (by + bh + 12)
            vtxt = f"+{val:.2f}%" if val > 0 else f"−{abs(val):.2f}%"
            parts.append(f'<text x="{cx}" y="{ty:.1f}" text-anchor="middle" font-size="10.2" font-weight="800" fill="{col}">{vtxt}</text>')
        else:
            parts.append(f'<text x="{cx}" y="{zero_y-6:.1f}" text-anchor="middle" font-size="9" font-weight="700" fill="#64748B">NA</text>')
        parts.append(f'<text x="{cx}" y="149" text-anchor="middle" font-size="8.8" font-weight="800" fill="#0A0F1C">{lbl}</text>')
        parts.append(f'<text x="{cx}" y="160" text-anchor="middle" font-size="7.5" fill="#475569">{sub}</text>')
    return f'<svg viewBox="0 0 660 168" width="100%" height="158">{"".join(parts)}</svg>'


# ===================== MAIN HTML RENDERER =====================

def render_report_html(report: IPOReportData) -> str:
    s = report.snapshot
    c = report.computed
    ipo = c.get("ipo", {})
    val = c.get("valuation", {})
    cagr = c.get("cagr", {})
    pms = c.get("period_metrics", [])
    periods = report.financials.periods
    ds = c.get("debt_saving", {})
    bc = c.get("brlm", {})

    # Price band label
    if s.price_band_low and s.price_band_high:
        pb_str = f"₹{s.price_band_low:g} – ₹{s.price_band_high:g}"
    elif s.price_band_high:
        pb_str = f"₹{s.price_band_high:g}"
    else:
        pb_str = "TBD"

    verdict_pill_bg = {"green": "#6EE7B7", "red": "#FCA5A5"}.get(report.verdict.verdict_tone, "#FCD34D")
    cat_upper = s.category.upper()
    doc_upper = s.document_type.upper()

    # Running Header helper
    def rhdr(sec_txt: str) -> str:
        return (
            f'<div class="running-hdr">'
            f'<div class="brand"><span>{_e(cat_upper)} IPO</span> {_e(s.company_name_en.upper())}</div>'
            f'<div class="meta">{_e(sec_txt)}</div>'
            f'</div>'
        )

    def foot(page_no: int, label: str) -> str:
        return (
            f'<div class="page-footer">'
            f'<span><strong>{_e(s.company_name_en.upper())}</strong> • {_e(label)}</span>'
            f'<span>પાનું {page_no} / 10</span>'
            f'</div>'
        )

    # Timeline HTML
    t_steps = s.timeline[:6]
    if not t_steps:
        t_steps_html = '<div class="svg-empty">તારીખો RHP જાહેર થયે અપડેટ થશે</div>'
    else:
        cols = max(1, len(t_steps))
        t_steps_html = f'<div class="timeline" style="grid-template-columns:repeat({cols},1fr);">' + "".join(
            f'<div class="t-step {"active" if t.active else ""}"><div class="t-dt">{_e(t.date)}</div><div class="t-lb">{_e(t.label)}</div></div>'
            for t in t_steps
        ) + "</div>"

    # Page 2: Verticals, Revenue Mix, Objects, Shareholding
    verts = report.business.verticals[:4]
    v_cards = "".join(
        f'<div class="card {"blue-left" if v.tone=="blue" else ("black-left" if v.tone=="black" else ("green-left" if v.tone=="green" else "red-left"))}">'
        f'<div style="font-size:8.2px;font-weight:800;color:var(--blue-dark);">{_e(v.title)}{f" • {v.share_pct:.1f}%" if v.share_pct is not None else ""}</div>'
        f'<div style="font-size:12px;font-weight:800;margin:2px 0;">{_fmt_cr(v.revenue_cr) if v.revenue_cr is not None else "—"}</div>'
        f'<div style="font-size:8px;color:var(--muted);">{_e(v.description)}</div></div>'
        for v in verts
    ) or '<div class="card">મેન્યુફેક્ચરિંગ / સર્વિસ વિગત DRHP મુજબ</div>'

    rm_hdrs = report.business.rev_mix_headers
    rm_thead = "<th>આવક / વિસ્તાર વિગત</th>" + "".join(f'<th class="r">{_e(h)}</th>' for h in rm_hdrs) + '<th class="c">ટ્રેન્ડ</th>'
    def _badge_cell(text: str, tone: str) -> str:
        if not text:
            return "—"
        return f'<span class="pill {_pill_cls(tone)}">{_e(text)}</span>'

    rm_tbody = "".join(
        f'<tr class="{"total-row" if r.is_total else ""}">'
        f'<td><strong>{_e(r.label)}</strong></td>'
        + "".join(f'<td class="r">{_e(x)}</td>' for x in r.vals)
        + f'<td class="c">{_badge_cell(r.badge, r.badge_tone)}</td></tr>'
        for r in report.business.rev_mix_rows
    )

    obj_items = "".join(
        f'<div><strong>{i+1}. {_e(o.title)}{f" — {_fmt_cr(o.amount_cr)}" if o.amount_cr else ""}{f" ({o.share_pct:.1f}%)" if o.share_pct is not None else ""}</strong>'
        + (f' <span style="font-size:7.3px;color:var(--blue);">[{_e(o.source_page)}]</span>' if o.source_page else "")
        + f'<br><span style="color:var(--muted);">{_e(o.detail)}</span></div>'
        for i, o in enumerate(report.business.objects)
    ) or '<div style="color:var(--muted);">ઓફરના હેતુઓ DRHP મુજબ</div>'
    obj_bar = "".join(
        f'<div class="bar-fill" style="width:{o.share_pct or (100/max(1,len(report.business.objects))):.1f}%;background:{o.color or "#1D4ED8"};"></div>'
        for o in report.business.objects
    )

    sh = report.business.shareholding
    prom_bullets = "<br>".join(f"• {_e(ln)}" for ln in sh.promoters_summary) or "• પ્રમોટર વિગતો RHP/DRHP મુજબ"

    # Page 3: P&L & Balance Sheet Tables
    p_hdrs = "".join(f'<th class="r">{_e(p.label)}</th>' for p in periods)
    def p_row(lbl: str, vals: list[str], cls: str = "", cagr_txt: str = "—") -> str:
        return f'<tr class="{cls}"><td>{lbl}</td>' + "".join(f'<td class="r">{v}</td>' for v in vals) + f'<td class="c">{cagr_txt}</td></tr>'

    def p_row_nocagr(lbl: str, vals: list[str], cls: str = "") -> str:
        return f'<tr class="{cls}"><td>{lbl}</td>' + "".join(f'<td class="r">{v}</td>' for v in vals) + '</tr>'

    cagr_rev_pill = f'<span class="pill p-blue">{cagr["rev_pct"]:.2f}%</span>' if cagr.get("rev_pct") is not None else "—"
    cagr_ebitda_pill = f'<span class="pill p-green">{cagr["ebitda_pct"]:.2f}%</span>' if cagr.get("ebitda_pct") is not None else "—"
    cagr_pat_pill = f'<span class="pill p-amber">{cagr["pat_pct"]:.2f}%</span>' if cagr.get("pat_pct") is not None else "—"

    has_excise = any((p.excise_duty_cr or 0) != 0 for p in periods)
    has_assoc = any((p.share_of_associates_cr or 0) != 0 for p in periods)
    pnl_rows = "".join([
        p_row("<strong>Revenue from Operations</strong>", [_fmt_cr_short(p.revenue_cr) for p in periods], "total-row", cagr_rev_pill),
        (p_row("Excise Duty &amp; Fees", [_fmt_cr_short(p.excise_duty_cr) if p.excise_duty_cr is not None else "—" for p in periods]) if has_excise else ""),
        p_row("Other Income", [_fmt_cr_short(p.other_income_cr) for p in periods]),
        p_row("COGS / Direct Expenses", [_fmt_cr_short(p.cogs_cr) for p in periods]),
        p_row("Employee / Other Expenses", [f"{_fmt_cr_short(p.employee_cr)} / {_fmt_cr_short(p.other_exp_cr)}" for p in periods]),
        p_row("<strong>EBITDA (excl. OI)</strong>", [f"{_fmt_cr_short(p.ebitda_cr)} ({_fmt_pct(pm['ebitda_margin'])})" for p, pm in zip(periods, pms, strict=True)], "total-row", cagr_ebitda_pill),
        p_row("D&amp;A / Finance Costs", [f"{_fmt_cr_short(p.da_cr)} / {_fmt_cr_short(p.finance_cost_cr)}" for p in periods]),
        p_row("PBT / Tax", [f"{_fmt_cr_short(p.pbt_cr)} / {_fmt_cr_short(p.tax_cr)}" for p in periods]),
        (p_row("Share of Associates / JV", [_fmt_cr_short(p.share_of_associates_cr) if p.share_of_associates_cr is not None else "—" for p in periods]) if has_assoc else ""),
        p_row("<strong>PAT (ચોખ્ખો નફો)</strong>", [f"{_fmt_cr_short(p.pat_cr)} ({_fmt_pct(pm['pat_margin_ti'])})" for p, pm in zip(periods, pms, strict=True)], "highlight-row", cagr_pat_pill),
    ])

    bs_rows = "".join([
        p_row_nocagr("<strong>Net Worth (Total Equity)</strong>", [f"<b>{_fmt_cr_short(p.net_worth_cr)}</b>" for p in periods]),
        p_row_nocagr("Fund-Based Borrowings", [_fmt_cr_short(p.total_debt_cr) for p in periods]),
        p_row_nocagr("Cash &amp; Bank Bal. (FD સહિત)", [_fmt_cr_short(p.cash_and_bank_cr) for p in periods]),
        p_row_nocagr("Net Debt / Total Assets", [f"{_fmt_cr_short(pm['net_debt_cr'])} / {_fmt_cr_short(p.total_assets_cr)}" for p, pm in zip(periods, pms, strict=True)]),
        p_row_nocagr("Trade Receivables / Inventories", [f"{_fmt_cr_short(p.receivables_cr)} / {_fmt_cr_short(p.inventories_cr)}" for p in periods]),
        p_row_nocagr("Trade Payables (LC સહિત)", [f"{_fmt_cr_short(p.payables_cr)}" + (f" (LC {p.lc_acceptances_cr:.0f})" if p.lc_acceptances_cr else "") for p in periods]),
        p_row_nocagr("<strong>CFO / Capex / FCF</strong>", [
            f"<span style='color:{'#991B1B' if (p.cfo_cr is not None and p.cfo_cr<0) else '#0A0F1C'}'>{_fmt_cr_short(p.cfo_cr)}</span> / "
            f"{f'−₹{abs(p.capex_cr):.1f}' if p.capex_cr is not None else 'NA'} / "
            f"<span style='color:{'#991B1B' if (pm['fcf_cr'] is not None and pm['fcf_cr']<0) else '#065F46'}'>{_fmt_cr_short(pm['fcf_cr'])}</span>"
            for p, pm in zip(periods, pms, strict=True)
        ], "total-row"),
    ])

    rf_cards = "".join(
        f'<div class="card {"red-left" if rf.tone=="red" else ("green-left" if rf.tone=="green" else "blue-left")}" '
        f'style="{"background:var(--amber-bg);border-left-color:#D97706;" if rf.tone=="amber" else ""}">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">'
        f'<div class="pill {_pill_cls(rf.tone)}">{_e(rf.badge)}</div>'
        + (f'<span style="font-size:7.1px;color:var(--muted);font-weight:700;">{_e(rf.source_page)}</span>' if rf.source_page else "")
        + f'</div>'
        f'<h4 style="font-size:9.6px;margin-bottom:2px;">{_e(rf.title)}</h4>'
        f'<p style="font-size:8.4px;color:var(--muted);">{_e(rf.body)}</p></div>'
        for rf in report.financials.red_flags[:3]
    )

    ac_badges = "".join(
        f'<span class="pill {_pill_cls(b.get("tone","blue"))}" style="font-size:7.2px;margin-right:4px;">{_e(b.get("label",""))}</span>'
        for b in (report.accounting_checks or {}).get("badges", [])[:5]
    )
    ps = report.provenance_summary or {}
    prov_badge = ""
    if ps.get("total", 0) > 0:
        drv_n = ps.get("derived", 0)
        drv_txt = f" + {drv_n} P&L-derived" if drv_n else ""
        if ps.get("unverified", 0) == 0:
            prov_badge = f'<span class="pill p-green" style="font-size:7.2px;margin-right:4px;">✓ Row-Check: {ps["verified"]}/{ps["total"]}{drv_txt}</span>'
        else:
            prov_badge = f'<span class="pill p-amber" style="font-size:7.2px;margin-right:4px;">⚠ Row-Check: {ps["verified"]}/{ps["total"]}{drv_txt} ({ps["unverified"]} Unverified)</span>'
    ac_strip = (
        f'<div style="display:flex;flex-wrap:wrap;align-items:center;gap:3px;margin-top:3px;">'
        f'<span style="font-size:7.3px;font-weight:800;color:var(--blue-dark);margin-right:2px;">🧮 Accounting Cross-Check:</span>{ac_badges}{prov_badge}</div>'
        if (ac_badges or prov_badge) else ""
    )

    # Page 4: KPI Table & Sector KPIs
    kpi_rows = "".join([
        p_row_nocagr("Gross Margin %", [_fmt_pct(pm["gross_margin"], 2) for pm in pms]),
        p_row_nocagr("<strong>EBITDA Margin % (excl. OI)</strong>", [f"<b>{_fmt_pct(pm['ebitda_margin'], 2)}</b>" for pm in pms]),
        p_row_nocagr("PAT Margin % (TI / Rev)", [f"{_fmt_pct(pm['pat_margin_ti'], 2)} / {_fmt_pct(pm['pat_margin_rev'], 2)}" for pm in pms]),
        p_row_nocagr("ROE / RoNW %", [_fmt_pct(pm["roe_pct"], 2) for pm in pms]),
        p_row_nocagr("ROCE %", [_fmt_pct(pm["roce_pct"], 2) for pm in pms]),
        p_row_nocagr("<strong>Debt / Equity (Gross)</strong>", [_fmt_x(pm["de_ratio"]) for pm in pms]),
        p_row_nocagr("Interest Coverage (EBIT/Int)", [_fmt_x(pm["icr"]) for pm in pms]),
        p_row_nocagr("Current Ratio / DSCR", [f"{_fmt_x(p.current_ratio)} / {_fmt_x(p.dscr)}" for p in periods]),
        p_row_nocagr("Basic EPS (Pre-IPO)", [f"₹{pm['eps_pre']:.2f}" + (f" (Ann ₹{pm['eps_pre_ann']:.2f})" if pm["is_stub"] and pm["eps_pre_ann"] else "") if pm["eps_pre"] is not None else "NA" for pm in pms], "total-row"),
        p_row_nocagr("NAV / શેર (₹)", [f"₹{pm['nav_pre']:.2f}" if pm["nav_pre"] is not None else "NA" for pm in pms], "highlight-row"),
    ])

    sector_cards = "".join(
        f'<div class="card {"blue-tint" if k.tint=="blue" else ("dark-tint" if k.tint=="dark" else "")}">'
        f'<div style="font-size:8.2px;color:{"#93C5FD" if k.tint=="dark" else "var(--blue-dark)"};font-weight:700;">{_e(k.label)}</div>'
        f'<div style="font-size:16px;font-weight:800;margin:2px 0;">{_e(k.value)}</div>'
        f'<div style="font-size:7.9px;color:{"#CBD5E1" if k.tint=="dark" else "var(--muted)"};">{_e(k.note)}</div></div>'
        for k in report.kpis.sector_kpis[:4]
    )

    latest_pm = pms[0] if pms else {}
    fy_idx = next((i for i, p in enumerate(periods) if not p.is_stub), 0)
    fy_pm = pms[fy_idx] if pms else {}

    # Page 5: Drivers
    drv_cards = "".join(
        f'<div class="card {"blue-tint" if d.tint=="blue" else ""}">'
        f'<div style="font-size:12.5px;font-weight:800;color:{"var(--blue-dark)" if d.tint=="blue" else "var(--black)"};">{_e(d.headline)}</div>'
        f'<div style="font-size:8px;color:var(--muted);font-weight:600;">{_e(d.detail)}</div></div>'
        for d in report.industry.drivers[:4]
    )

    # Page 6: Peers table
    own_pe_fy = (
        f'<span class="pill p-red">{val["pe_fy_post"]:.1f}x FY</span>'
        if val.get("pe_fy_post") else "NA"
    )
    own_pe_stub = (
        f'<br><span class="pill p-blue">{val["pe_stub_post"]:.1f}x H1</span>'
        if val.get("pe_stub_post") else ""
    )
    own_peer_row = (
        f'<tr class="highlight-row">'
        f'<td><strong>{_e(s.company_name_en)}<br>{_e(pb_str)}</strong></td>'
        f'<td class="r">{_fmt_cr(ipo.get("post_mcap_cr"), 0)}</td>'
        f'<td class="r">{_fmt_cr(periods[fy_idx].revenue_cr, 0) if periods else "NA"}</td>'
        f'<td class="c">{_fmt_pct(cagr.get("rev_pct"))} / {_fmt_pct(cagr.get("pat_pct"))}</td>'
        f'<td class="c">{_fmt_pct(fy_pm.get("ebitda_margin"))} / {_fmt_pct(fy_pm.get("pat_margin_ti"))}</td>'
        f'<td class="c">{_fmt_pct(fy_pm.get("roe_pct"))} / {_fmt_pct(fy_pm.get("roce_pct"))}</td>'
        f'<td class="c">{_fmt_x(fy_pm.get("de_ratio"))}<br><span style="font-size:7px;">Post {_fmt_x(val.get("post_de"))}</span></td>'
        f'<td class="c">—</td>'
        f'<td class="c">{own_pe_fy}{own_pe_stub}</td>'
        f'<td class="c">{_fmt_x(val.get("ev_ebitda_fy"), 1)}</td>'
        f'<td class="c">{_fmt_x(val.get("pb_post"))}</td></tr>'
    )

    def _peer_cell(txt: str, tone: str) -> str:
        if tone != "plain":
            return f'<span class="pill {_pill_cls(tone)}">{_e(txt)}</span>'
        return _e(txt)

    peer_rows_html = own_peer_row + "".join(
        f'<tr><td><strong>{_e(p.name)}</strong>' + (f'<br><span style="font-size:7.2px;color:{"#991B1B" if p.is_outlier else "var(--muted)"};">{_e(p.ticker_note)}</span>' if p.ticker_note else "") + '</td>'
        f'<td class="r">{_e(p.live_mcap_cr or "NA")}</td>'
        f'<td class="r">{_e(p.fy_rev_cr or "NA")}</td>'
        f'<td class="c">{_e(p.cagr_text)}</td>'
        f'<td class="c">{_e(p.margins_text)}</td>'
        f'<td class="c">{_e(p.roe_roce_text)}</td>'
        f'<td class="c">{_peer_cell(p.de_ratio, p.de_tone)}</td>'
        f'<td class="c">{_e(p.rhp_pe)}</td>'
        f'<td class="c">{_peer_cell(p.live_pe_text, p.live_pe_tone)}</td>'
        f'<td class="c">{_e(p.ev_ebitda)}</td>'
        f'<td class="c">{_e(p.pb_ratio)}</td></tr>'
        for p in report.peers.peers
    )

    missing_rows_html = "".join(
        f'<tr><td><strong>{_e(mp.name)}</strong></td><td class="r">{_e(mp.live_mcap)}</td><td class="c">{_e(mp.live_pe)}</td><td class="c">{_e(mp.ev_ebitda)}</td><td class="c">{_e(mp.pb_ratio)}</td><td>{_e(mp.profile)}</td></tr>'
        for mp in report.peers.missing_peers
    ) or '<tr><td colspan="6" class="c" style="color:var(--muted);">અન્ય પીયર્સ ડેટા ઉપલબ્ધ નથી</td></tr>'

    h2h_html = ""
    if report.peers.head_to_head:
        hh = report.peers.head_to_head
        h2h_html = (
            f'<div class="card dark-tint">'
            f'<div style="font-size:10.4px;font-weight:800;color:#93C5FD;margin-bottom:7px;text-align:center;">⚡ HEAD-TO-HEAD: સૌથી નજીકના પીયર સામે સીધી ટક્કર</div>'
            f'<div style="display:grid;grid-template-columns:1fr 56px 1fr;gap:8px;align-items:center;">'
            f'<div style="background:rgba(29,78,216,0.28);border:1px solid #60A5FA;border-radius:6px;padding:9px;">'
            f'<div style="font-size:10.8px;font-weight:800;color:#fff;">{_e(s.company_name_en)}</div>'
            f'<div style="font-size:8.4px;color:#DBEAFE;margin-top:4px;line-height:1.55;">{"<br>".join(_e(l) for l in hh.oswal_lines)}</div></div>'
            f'<div style="text-align:center;font-size:19px;font-weight:800;color:#60A5FA;">VS</div>'
            f'<div style="background:rgba(5,150,105,0.22);border:1px solid #6EE7B7;border-radius:6px;padding:9px;">'
            f'<div style="font-size:10.8px;font-weight:800;color:#fff;">{_e(hh.peer_name)} ✓</div>'
            f'<div style="font-size:8.4px;color:#D1FAE5;margin-top:4px;line-height:1.55;">{"<br>".join(_e(l) for l in hh.peer_lines)}</div></div>'
            f'</div><div style="text-align:center;font-size:8.4px;color:#CBD5E1;margin-top:7px;"><b>નિષ્કર્ષ:</b> {_e(hh.conclusion)}</div></div>'
        )

    # Page 7: Moats & Risks (with exact RHP source page tags when available!)
    tone_hex = {"blue": "#1D4ED8", "black": "#0A0F1C", "green": "#059669", "red": "#DC2626", "amber": "#D97706", "slate": "#475569"}
    moat_html = "".join(
        f'<div class="rm-item" style="border-left:4px solid {tone_hex.get(m.tone,"#1D4ED8")};background:{"#F0FDF4" if m.tone=="green" else "#EFF6FF"};">'
        f'<div class="rm-badge" style="background:{tone_hex.get(m.tone,"#1D4ED8")};">{_e(m.code)}</div>'
        f'<div class="rm-body"><h4>{_e(m.title)}'
        + (f' <span style="font-size:7.1px;color:var(--blue);font-weight:700;">[{_e(m.source_page)}]</span>' if m.source_page else "")
        + f'</h4><p>{_e(m.body)}</p></div></div>'
        for m in report.moat_risks.moats
    )
    risk_html = "".join(
        f'<div class="rm-item" style="border-left:4px solid {tone_hex.get(r.tone,"#DC2626")};background:{"#FFFBFB" if r.tone=="red" else "#FFFFFF"};">'
        f'<div class="rm-badge" style="background:{tone_hex.get(r.tone,"#DC2626")};">{_e(r.code)}</div>'
        f'<div class="rm-body"><h4>{_e(r.title)}'
        + (f' <span style="font-size:7.1px;color:#991B1B;font-weight:700;">[{_e(r.source_page)}]</span>' if r.source_page else "")
        + f'</h4><p>{_e(r.body)}</p></div></div>'
        for r in report.moat_risks.risks
    )

    # Page 8: Anchor table OR Rich No-Anchor Quota Allocation view (when QIB <= 5%!)
    a = report.anchor
    no_anchor_mode = (not a.investors) and (s.qib_pct is not None and s.qib_pct <= 5.0)
    if no_anchor_mode:
        tot_amt = s.total_issue_cr or 0.0
        tot_sh = int(round((s.total_shares_cr or 0.0) * 1e7)) if s.total_shares_cr else 0
        q_pct, n_pct, r_pct = float(s.qib_pct or 0.0), float(s.nib_pct or 0.0), float(s.retail_pct or 0.0)
        q_amt, n_amt, r_amt = tot_amt * q_pct / 100.0, tot_amt * n_pct / 100.0, tot_amt * r_pct / 100.0
        q_sh, n_sh, r_sh = int(round(tot_sh * q_pct / 100.0)), int(round(tot_sh * n_pct / 100.0)), int(round(tot_sh * r_pct / 100.0))
        lot = s.lot_size or 0
        min_l = int(ipo.get("min_lots") or 1)
        cap_p = s.price_band_high or s.price_band_low or 0.0
        ret_min = f"મિનિમમ {lot*min_l:,} શેર ({min_l} લોટ, ₹{round(lot*min_l*cap_p):,})" if (lot and cap_p) else f"{min_l} લોટ"
        snii_amt, bnii_amt = n_amt / 3.0, n_amt * 2.0 / 3.0
        p8_sec_title = f"IPO ક્વોટા &amp; સંસ્થાકીય ફાળવણી ({q_pct:g}% / {n_pct:g}% / {r_pct:g}%)"
        p8_sec_en = "No Anchor Round • Allocation Audit"
        p8_kpis_html = (
            f'<div class="kpi-card dark"><div class="kpi-lbl">એન્કર રાઉન્ડ (T-1)</div><div class="kpi-val">₹0 (લાગુ નથી)</div><div class="kpi-note">SEBI નિયમ: QIB ≤ 5%</div></div>'
            f'<div class="kpi-card"><div class="kpi-lbl">QIB ક્વોટા (સંસ્થાઓ)</div><div class="kpi-val" style="color:#991B1B;">{q_pct:g}%</div><div class="kpi-note">{f"₹{q_amt:.2f} Cr • {q_sh:,} શેર" if tot_amt else "માત્ર 1% / શૂન્ય"}</div></div>'
            f'<div class="kpi-card white"><div class="kpi-lbl">NII / HNI ક્વોટા</div><div class="kpi-val">{n_pct:g}%</div><div class="kpi-note">{f"₹{n_amt:.2f} Cr • {n_sh:,} શેર" if tot_amt else "sNII + bNII"}</div></div>'
            f'<div class="kpi-card blue-val"><div class="kpi-lbl">Retail / RII ક્વોટા</div><div class="kpi-val">{r_pct:g}%</div><div class="kpi-note">{f"₹{r_amt:.2f} Cr • {r_sh:,} શેર" if tot_amt else "રિટેલ-કેન્દ્રિત ઈશ્યૂ"}</div></div>'
        )
        p8_donut_html = (
            f'{_svg_quota_donut(q_pct, n_pct, r_pct, tot_amt or None, s.total_shares_cr)}'
            f'<div style="font-size:8.8px;display:flex;flex-direction:column;gap:6px;">'
            f'<div><i class="dot" style="background:#0A0F1C;width:9px;height:9px;"></i><b>QIB (≤{q_pct:g}%):</b> {f"₹{q_amt:.2f} Cr" if tot_amt else "NA"}</div>'
            f'<div><i class="dot" style="background:#60A5FA;width:9px;height:9px;"></i><b>NII / HNI (≥{n_pct:g}%):</b> {f"₹{n_amt:.2f} Cr" if tot_amt else "NA"}</div>'
            f'<div><i class="dot" style="background:#1D4ED8;width:9px;height:9px;"></i><b>Retail / RII (≥{r_pct:g}%):</b> {f"₹{r_amt:.2f} Cr" if tot_amt else "NA"}</div>'
            f'<div><i class="dot" style="background:#DC2626;width:9px;height:9px;"></i><b>Anchor Portion:</b> 0% (No Anchor)</div>'
            f'</div>'
        )
        extra_notes = [
            f"SEBI નિયમ મુજબ Anchor Investor Portion ફક્ત ત્યારે જ ફાળવી શકાય જ્યારે QIB ક્વોટા હોય (મહત્તમ 60% of QIB). આ IPO માં QIB ક્વોટા માત્ર {q_pct:g}% ({f'₹{q_amt:.2f} Cr' if tot_amt else 'નગણ્ય'}) હોવાથી કોઈ Anchor રાઉન્ડ નથી.",
            f"RED FLAG — સંસ્થાકીય પ્રાઈસ ડિસ્કવરીનો અભાવ: કુલ ઈશ્યૂના {n_pct+r_pct:g}% શેર Retail અને HNI માટે હોવાથી T-1 પર મ્યુચ્યુઅલ ફંડ / FII દ્વારા વેલ્યુએશન ચકાસણી થતી નથી.",
            "લોક-ઈન લાભ & જોખમ: એન્કર ન હોવાથી 30/90-દિવસનું Anchor unlock ઓવરહેંગ નથી, પરંતુ લિસ્ટિંગ ડેથી 100% પબ્લિક ફ્લોટ ફ્રી-ટ્રેડેબલ રહેશે (પ્રમોટર લોક-ઈન લાગુ રહેશે).",
        ]
        anch_notes_html = "<br><br>".join(f'• {_e(n)}' for n in extra_notes)
        p8_tbl_title = "📊 કેટેગરી-વાઈઝ સંપૂર્ણ ઓફર ફાળવણી (Net Offer Breakdown)"
        p8_tbl_head = '<tr><th>કેટેગરી</th><th>મર્યાદા / નિયમ</th><th class="c">હિસ્સો %</th><th class="r">શેર સંખ્યા</th><th class="r">રકમ (₹ Cr)</th><th>લોક-ઈન / નોંધ</th></tr>'
        q_row = f'<tr><td><strong>QIB (Qualified Institutional)</strong></td><td>Not more than {q_pct:g}%</td><td class="c"><b>{q_pct:g}%</b></td><td class="r">{q_sh:,}</td><td class="r">₹{q_amt:.2f} Cr</td><td>Anchor લાગુ નથી</td></tr>' if q_pct > 0 else ""
        anch_rows = (
            q_row
            + f'<tr><td><strong>NII / HNI — Small (sNII, ⅓)</strong></td><td>₹2L – ₹10L અરજી</td><td class="c">{n_pct/3:.1f}%</td><td class="r">{int(n_sh/3):,}</td><td class="r">₹{snii_amt:.2f} Cr</td><td>લોક-ઈન નથી</td></tr>'
            + f'<tr><td><strong>NII / HNI — Big (bNII, ⅔)</strong></td><td>&gt; ₹10L અરજી</td><td class="c">{n_pct*2/3:.1f}%</td><td class="r">{n_sh - int(n_sh/3):,}</td><td class="r">₹{bnii_amt:.2f} Cr</td><td>લોક-ઈન નથી</td></tr>'
            + f'<tr class="highlight-row"><td><strong>Retail Individual (RII)</strong></td><td>{_e(ret_min)}</td><td class="c"><b>{r_pct:g}%</b></td><td class="r">{r_sh:,}</td><td class="r">₹{r_amt:.2f} Cr</td><td>{f"~{r_sh//lot:,} લોટ" if lot else "લોક-ઈન નથી"}</td></tr>'
            + f'<tr class="total-row"><td><strong>કુલ નેટ ઓફર (Total Offer)</strong></td><td>100% Free-Float on Listing</td><td class="c"><strong>100.0%</strong></td><td class="r"><strong>{tot_sh:,}</strong></td><td class="r"><strong>₹{tot_amt:.2f} Cr</strong></td><td><strong>કોઈ Anchor લોક-ઈન નથી</strong></td></tr>'
        )
        p8_lock_html = (
            f'<div style="font-size:10px;font-weight:800;color:#93C5FD;margin-bottom:8px;">🔓 લોક-ઈન &amp; પબ્લિક ફ્રી-ફ્લોટ સ્થિતિ (No Anchor Round)</div>'
            f'<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;text-align:center;">'
            f'<div style="background:rgba(255,255,255,0.08);border:1px solid #60A5FA;border-radius:6px;padding:9px;"><div style="font-size:8.2px;color:#BFDBFE;">એલોટમેન્ટ</div><div style="font-size:14px;font-weight:800;">{_e(s.allotment_date_iso or "TBD")}</div></div>'
            f'<div style="background:rgba(16,185,129,0.18);border:1.5px solid #6EE7B7;border-radius:6px;padding:9px;"><div style="font-size:8.2px;color:#6EE7B7;">Anchor 30/90d લોક-ઈન</div><div style="font-size:14px;font-weight:800;">₹0 (0%)</div><div style="font-size:7.8px;">કોઈ Anchor ઓવરહેંગ નથી</div></div>'
            f'<div style="background:rgba(245,158,11,0.18);border:1.5px solid #FCD34D;border-radius:6px;padding:9px;"><div style="font-size:8.2px;color:#FCD34D;">લિસ્ટિંગ ડે પબ્લિક ફ્લોટ</div><div style="font-size:14px;font-weight:800;">100% ફ્રી</div><div style="font-size:7.8px;">{f"~₹{tot_amt:.1f} Cr ({n_pct+r_pct:g}% NII+RII)" if tot_amt else "ઊંચી વોલેટિલિટી શક્ય"}</div></div>'
            f'</div>'
            f'<div style="font-size:8.2px;color:#CBD5E1;margin-top:6px;text-align:center;">SEBI નિયમ મુજબ પ્રમોટરની લઘુત્તમ હોલ્ડિંગ (20% — 18 મહિના, બાકીની 6 મહિના) લોક-ઈન હેઠળ રહેશે.</div>'
        )
    else:
        p8_sec_title = "એન્કર બુક અને સંસ્થાકીય વિશ્લેષણ (T-1)"
        p8_sec_en = a.date_label
        p8_kpis_html = (
            f'<div class="kpi-card dark"><div class="kpi-lbl">કુલ એન્કર ફંડ</div><div class="kpi-val">{_fmt_cr(a.total_amount_cr)}</div><div class="kpi-note">{f"{a.total_shares:,} શેર @ ₹{a.anchor_price:g}" if a.total_shares and a.anchor_price else "T-1 ડેટા"}</div></div>'
            f'<div class="kpi-card"><div class="kpi-lbl">Domestic MF હિસ્સો</div><div class="kpi-val" style="color:{"#065F46" if (a.domestic_mf_pct or 0)>=40 else ("#991B1B" if a.available and (a.domestic_mf_pct or 0)==0 else "#92400E")};">{_fmt_pct(a.domestic_mf_pct,2)}</div><div class="kpi-note">બેન્ચમાર્ક: 40–60%+</div></div>'
            f'<div class="kpi-card white"><div class="kpi-lbl">એન્કર સંખ્યા</div><div class="kpi-val">{f"{a.investor_count} સંસ્થાઓ" if a.investor_count else "TBD"}</div><div class="kpi-note">પહોળાઈ ચકાસણી</div></div>'
            f'<div class="kpi-card white"><div class="kpi-lbl">FII / FPI / Sovereign</div><div class="kpi-val">{_fmt_pct(a.fii_sovereign_pct,1)}</div><div class="kpi-note">AIF: {_fmt_pct(a.aif_pct,1)}</div></div>'
        )
        p8_donut_html = (
            f'{_svg_anchor_donut(report)}'
            f'<div style="font-size:8.8px;display:flex;flex-direction:column;gap:6px;">'
            f'<div><i class="dot" style="background:#1D4ED8;width:9px;height:9px;"></i><b>Domestic MF:</b> {_fmt_pct(a.domestic_mf_pct,2)}</div>'
            + (f'<div><i class="dot" style="background:#0D9488;width:9px;height:9px;"></i><b>Insurance / Pension:</b> {_fmt_pct(a.insurance_pct,2)}</div>' if (a.insurance_pct or 0) > 0 else "")
            + f'<div><i class="dot" style="background:#60A5FA;width:9px;height:9px;"></i><b>Domestic AIF / Funds:</b> {_fmt_pct(a.aif_pct,2)}</div>'
            f'<div><i class="dot" style="background:#059669;width:9px;height:9px;"></i><b>FII / Sovereign:</b> {_fmt_pct(a.fii_sovereign_pct,2)}</div>'
            f'<div><i class="dot" style="background:#0A0F1C;width:9px;height:9px;"></i><b>Corp / NBFC:</b> {_fmt_pct(a.corp_nbfc_pct,2)}</div>'
            f'</div>'
        )
        p8_tbl_title = (
            f"📑 એન્કર ફાળવણી યાદી (ટોપ 15 + બાકીના {len(a.investors)-15} સંકલિત)"
            if len(a.investors) > 16
            else "📑 સંપૂર્ણ એન્કર ફાળવણી યાદી"
        )
        p8_tbl_head = '<tr><th>#</th><th>રોકાણકારનું નામ</th><th>કેટેગરી</th><th class="r">શેર</th><th class="r">રકમ</th><th class="c">%</th></tr>'
        # Keep Page 8 strictly on ONE A4 page even for huge 30–60 investor anchor books!
        display_invs = a.investors[:15] if len(a.investors) > 16 else a.investors
        extra_invs = a.investors[15:] if len(a.investors) > 16 else []
        anch_rows = "".join(
            f'<tr class="{"highlight-row" if "mf" in inv.category.lower() else ""}">'
            f'<td>{i+1}</td><td><strong>{_e(inv.name[:68])}</strong>' + (f' <i>({_e(inv.note)})</i>' if inv.note else "") + '</td>'
            f'<td>{_e(inv.category)}</td>'
            f'<td class="r">{inv.shares:,}</td>'
            f'<td class="r">₹{inv.amount_cr:.2f} Cr</td>'
            f'<td class="c"><b>{inv.share_pct:.2f}%</b></td></tr>'
            for i, inv in enumerate(display_invs)
        )
        if extra_invs:
            rem_sh = sum(x.shares for x in extra_invs)
            rem_amt = sum(x.amount_cr for x in extra_invs)
            rem_pct = (rem_amt / a.total_amount_cr * 100.0) if a.total_amount_cr else sum((x.share_pct or 0.0) for x in extra_invs)
            anch_rows += (
                f'<tr><td>+</td><td><strong>બાકીના {len(extra_invs)} એન્કર રોકાણકારો (Grouped)</strong></td>'
                f'<td>MF / AIF / FPI / Corp</td>'
                f'<td class="r">{rem_sh:,}</td>'
                f'<td class="r">₹{rem_amt:.2f} Cr</td>'
                f'<td class="c"><b>{rem_pct:.2f}%</b></td></tr>'
            )
        if a.investors:
            anch_rows += (
                f'<tr class="total-row">'
                f'<td></td><td><strong>કુલ એન્કર ફાળવણી ({a.investor_count or len(a.investors)} સંસ્થાઓ)</strong></td>'
                f'<td><strong>T-1 Total</strong></td>'
                f'<td class="r"><strong>{a.total_shares:,}</strong></td>'
                f'<td class="r"><strong>{_fmt_cr(a.total_amount_cr)}</strong></td>'
                f'<td class="c"><strong>100.00%</strong></td></tr>'
            )
        else:
            anch_rows = '<tr><td colspan="6" class="c" style="color:var(--muted);padding:14px;">એન્કર બુક હજુ જાહેર થઈ નથી (T-1 પર અપડેટ થશે)</td></tr>'
        anch_notes_html = "<br><br>".join(f'• {_e(n)}' for n in a.quality_notes) or "એન્કર બુક જાહેર થયા પછી ગુણવત્તા વિશ્લેષણ અહીં અપડેટ થશે."
        p8_lock_html = (
            f'<div style="font-size:10px;font-weight:800;color:#93C5FD;margin-bottom:8px;">🔓 એન્કર લોક-ઈન એક્સપાયરી કેલેન્ડર</div>'
            f'<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;text-align:center;">'
            f'<div style="background:rgba(255,255,255,0.08);border:1px solid #60A5FA;border-radius:6px;padding:9px;"><div style="font-size:8.2px;color:#BFDBFE;">એલોટમેન્ટ</div><div style="font-size:14px;font-weight:800;">{_e(s.allotment_date_iso or "TBD")}</div></div>'
            f'<div style="background:rgba(245,158,11,0.18);border:1.5px solid #FCD34D;border-radius:6px;padding:9px;"><div style="font-size:8.2px;color:#FCD34D;">30-દિવસ (50%)</div><div style="font-size:14px;font-weight:800;">{_e(a.unlock_30d_date)}</div><div style="font-size:7.8px;">{f"~₹{a.total_amount_cr/2:.2f} Cr" if a.total_amount_cr else ""}</div></div>'
            f'<div style="background:rgba(239,68,68,0.2);border:1.5px solid #FCA5A5;border-radius:6px;padding:9px;"><div style="font-size:8.2px;color:#FCA5A5;">90-દિવસ (50%)</div><div style="font-size:14px;font-weight:800;">{_e(a.unlock_90d_date)}</div><div style="font-size:7.8px;">{f"~₹{a.total_amount_cr/2:.2f} Cr" if a.total_amount_cr else ""}</div></div>'
            f'</div>'
            f'<div style="font-size:8.2px;color:#CBD5E1;margin-top:6px;text-align:center;">{_e(a.lockin_note or "લોક-ઈન તારીખોએ વેચવાલીનું દબાણ આવી શકે છે.")}</div>'
        )

    # Page 9: BRLM table
    open_gains = bc.get("open_gains", [])
    brlm_rows = "".join(
        f'<tr class="{"highlight-row" if ip.highlight else ""}">'
        f'<td>{i+1}</td><td><strong>{_e(ip.name)}</strong>' + (f' <span style="font-size:7.6px;color:var(--blue-dark);">({_e(ip.note)})</span>' if ip.note else "") + '</td>'
        f'<td class="r">₹{ip.issue_price:g}</td><td class="r">₹{ip.open_price:g}</td>'
        f'<td class="c">{_ret_pill(open_gains[i] if i < len(open_gains) else None)}</td>'
        f'<td class="c">{_ret_pill(ip.d30_pct)}</td>'
        f'<td class="c">{_ret_pill(ip.d90_pct)}</td>'
        f'<td class="c">{_ret_pill(ip.d180_pct)}</td></tr>'
        for i, ip in enumerate(report.brlm.ipos)
    ) or '<tr><td colspan="8" class="c" style="color:var(--muted);padding:12px;">BRLM ટ્રેક રેકોર્ડ ડેટા RHP/DRHP માં ઉપલબ્ધ નથી</td></tr>'

    # Page 10: Debt repayment table
    debt_rows_html = "".join(
        f'<tr><td><strong>{_e(dr["source"])}</strong>{"†" if dr["is_capitalized_cwip"] else ""}</td>'
        f'<td class="r">₹{dr["amount_cr"]:.2f} Cr</td>'
        f'<td class="c"><b>{dr["rate_pct"]:.2f}%</b></td>'
        f'<td class="r">₹{dr["pretax_cr"]:.2f} Cr</td>'
        f'<td class="r"><b>₹{dr["posttax_cr"]:.2f} Cr</b></td>'
        f'<td class="c">{_fmt_pct(dr["fy_pat_impact_pct"], 2, True) if dr["fy_pat_impact_pct"] is not None else "NA"}</td>'
        f'<td class="c">{_fmt_pct(dr["stub_ann_pat_impact_pct"], 2, True) if dr["stub_ann_pat_impact_pct"] is not None else "NA"}</td></tr>'
        for dr in ds.get("rows", [])
    )
    if ds.get("rows"):
        debt_rows_html += (
            f'<tr class="total-row"><td><strong>કુલ સંયુક્ત અસર</strong></td>'
            f'<td class="r">₹{ds["total_repay_cr"]:.2f} Cr</td>'
            f'<td class="c">~{_fmt_pct(ds["wt_avg_rate_pct"], 2)}</td>'
            f'<td class="r">₹{ds["total_pretax_cr"]:.2f} Cr</td>'
            f'<td class="r">₹{ds["total_posttax_cr"]:.2f} Cr</td>'
            f'<td class="c"><span class="pill p-blue">{_fmt_pct(ds["fy_pat_impact_pct"], 2, True)}</span></td>'
            f'<td class="c"><span class="pill p-blue">{_fmt_pct(ds["stub_ann_pat_impact_pct"], 2, True)}</span></td></tr>'
        )
    else:
        debt_rows_html = '<tr><td colspan="7" class="c" style="color:var(--muted);padding:10px;">આ IPO માં દેવું ચૂકવણી હેતુ નથી / RHP માં રકમ જાહેર નથી</td></tr>'

    reasons_html = "".join(
        f'<div style="background:rgba(255,255,255,0.08);border-left:3.5px solid {rs.color};border-radius:5px;padding:8px 10px;">'
        f'<div style="font-size:9.8px;font-weight:800;color:{rs.color};margin-bottom:3px;">{i+1}. {_e(rs.title)}</div>'
        f'<div style="font-size:8.3px;color:#E2E8F0;line-height:1.45;">{_e(rs.body)}</div></div>'
        for i, rs in enumerate(report.verdict.reasons[:3])
    )

    score_cols = max(1, len(report.verdict.scoreboard))
    score_html = "".join(
        f'<div style="background:{"#0A0F1C" if sc.tone=="dark" else "#fff"};border:1px solid { {"red":"#FCA5A5","amber":"#FCD34D","green":"#6EE7B7","dark":"#3B82F6"}.get(sc.tone,"#93C5FD") };border-radius:5px;padding:6px;">'
        f'<div style="font-size:7.8px;color:{"#93C5FD" if sc.tone=="dark" else "var(--muted)"};font-weight:700;">{_e(sc.label)}</div>'
        f'<div style="font-size:13px;font-weight:800;color:{"#fff" if sc.tone=="dark" else tone_hex.get(sc.tone,"var(--blue-dark)")};">{_e(sc.score)}</div></div>'
        for sc in report.verdict.scoreboard
    )

    return f'''<!DOCTYPE html>
<html lang="gu">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_e(s.company_name_en)} — IPO Research Report</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Noto+Sans+Gujarati:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
  :root {{
    --black:#0A0F1C; --navy:#0F172A; --blue-dark:#1E3A8A; --blue:#1D4ED8;
    --blue-bright:#2563EB; --blue-mid:#3B82F6; --blue-light:#DBEAFE; --blue-ice:#EFF6FF;
    --border:#CBD5E1; --border-soft:#E2E8F0; --text:#0F172A; --muted:#475569; --white:#FFFFFF;
    --green-bg:#ECFDF5; --green-txt:#065F46; --green-bdr:#6EE7B7;
    --amber-bg:#FFFBEB; --amber-txt:#92400E; --amber-bdr:#FCD34D;
    --red-bg:#FEF2F2; --red-txt:#991B1B; --red-bdr:#FCA5A5;
  }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  @page {{ size:A4 portrait; margin:9mm 9mm 10mm 9mm; }}
  body {{
    font-family:'Noto Sans Gujarati','Nirmala UI','Inter',system-ui,sans-serif;
    background:#0F172A; color:var(--text); line-height:1.48; font-size:11.2px;
    -webkit-print-color-adjust:exact !important; print-color-adjust:exact !important;
  }}
  .toolbar {{
    position:sticky; top:0; z-index:99; background:rgba(10,15,28,0.96);
    border-bottom:2px solid var(--blue-bright); padding:9px 22px;
    display:flex; justify-content:space-between; align-items:center; color:#fff;
  }}
  .btn-print {{
    background:linear-gradient(135deg,#2563EB,#1D4ED8); color:#fff;
    border:1px solid #60A5FA; padding:6px 14px; border-radius:6px;
    font-family:inherit; font-weight:700; font-size:11.5px; cursor:pointer;
  }}
  .report-wrap {{ max-width:210mm; margin:16px auto 28px; display:flex; flex-direction:column; gap:16px; }}
  .page {{
    background:#fff; width:210mm; min-height:277mm; padding:10mm 11mm;
    box-shadow:0 16px 36px rgba(0,0,0,0.45); border-radius:4px;
    display:flex; flex-direction:column; page-break-after:always; break-after:page;
  }}
  .page:last-child {{ page-break-after:auto; break-after:auto; }}
  .page-body {{ flex:1; display:flex; flex-direction:column; gap:10.5px; }}
  .page-footer {{
    margin-top:8px; padding-top:6px; border-top:1.5px solid var(--blue-dark);
    display:flex; justify-content:space-between; font-size:8.6px; color:var(--muted); font-weight:600;
  }}
  .page-footer strong {{ color:var(--blue-dark); }}
  .running-hdr {{
    display:flex; justify-content:space-between; align-items:center;
    padding-bottom:6px; margin-bottom:8px; border-bottom:2px solid var(--black); font-size:9.1px;
  }}
  .running-hdr .brand {{ font-weight:800; color:var(--black); display:flex; align-items:center; gap:6px; }}
  .running-hdr .brand span {{ background:var(--blue); color:#fff; padding:2px 6px; border-radius:3px; font-size:8.2px; }}
  .running-hdr .meta {{ color:var(--muted); font-weight:600; }}
  .hero {{
    background:linear-gradient(135deg,#070B14 0%,#0F172A 38%,#1E3A8A 78%,#1D4ED8 100%);
    color:#fff; border-radius:10px; padding:19px 22px; position:relative; overflow:hidden; border:1px solid #1E40AF;
  }}
  .hero-top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:9px; }}
  .hero-badge {{ background:rgba(59,130,246,0.28); border:1px solid #60A5FA; color:#DBEAFE; font-size:8.8px; font-weight:700; padding:3px 10px; border-radius:99px; }}
  .hero-date {{ font-size:9.2px; color:#BFDBFE; font-weight:600; }}
  .hero h1 {{ font-size:25px; font-weight:800; line-height:1.22; color:#fff; }}
  .hero-sub {{ font-size:11.8px; color:#DBEAFE; margin-top:4px; }}
  .hero-tags {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:11px; }}
  .hero-tag {{ background:rgba(255,255,255,0.12); border:1px solid rgba(191,219,254,0.35); color:#fff; font-size:8.9px; font-weight:600; padding:3px 8px; border-radius:4px; }}
  .sec-title {{
    display:flex; align-items:center; gap:10px;
    background:linear-gradient(90deg,#0A0F1C 0%,#1E3A8A 68%,#1D4ED8 100%);
    color:#fff; padding:7px 12px; border-radius:6px; border-left:5px solid #60A5FA;
  }}
  .sec-num {{ background:#fff; color:#0A0F1C; font-weight:800; font-size:11px; min-width:24px; height:22px; display:flex; align-items:center; justify-content:center; border-radius:4px; }}
  .sec-title h2 {{ font-size:13.2px; font-weight:800; }}
  .sec-title .sec-en {{ margin-left:auto; font-size:9px; color:#BFDBFE; font-weight:600; }}
  .sub-hdr {{ font-size:10.8px; font-weight:800; color:var(--blue-dark); border-left:3.5px solid var(--blue-bright); padding-left:7px; margin-bottom:4px; display:flex; justify-content:space-between; align-items:center; }}
  .sub-hdr span.ref {{ font-size:8.3px; color:var(--muted); font-weight:600; }}
  .g2 {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }}
  .g3 {{ display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }}
  .g4 {{ display:grid; grid-template-columns:repeat(4,1fr); gap:8px; }}
  .g6 {{ display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }}
  .kpi-card {{ background:var(--blue-ice); border:1.5px solid #93C5FD; border-top:3.5px solid var(--blue); border-radius:7px; padding:8px 11px; }}
  .kpi-card.dark {{ background:var(--black); border-color:var(--blue-bright); border-top-color:#60A5FA; color:#fff; }}
  .kpi-card.white {{ background:#fff; border-color:var(--border); border-top-color:var(--black); }}
  .kpi-lbl {{ font-size:8.6px; font-weight:700; color:var(--blue-dark); text-transform:uppercase; }}
  .kpi-card.dark .kpi-lbl {{ color:#93C5FD; }}
  .kpi-card.white .kpi-lbl {{ color:var(--muted); }}
  .kpi-val {{ font-size:15.5px; font-weight:800; color:var(--black); margin:2px 0; }}
  .kpi-card.dark .kpi-val {{ color:#fff; }}
  .kpi-card.blue-val .kpi-val {{ color:var(--blue); }}
  .kpi-note {{ font-size:8.3px; color:var(--muted); }}
  .kpi-card.dark .kpi-note {{ color:#CBD5E1; }}
  .card {{ background:#fff; border:1px solid var(--border); border-radius:7px; padding:9px 11px; }}
  .card.blue-tint {{ background:var(--blue-ice); border-color:#BFDBFE; }}
  .card.dark-tint {{ background:#0F172A; border-color:#1E3A8A; color:#fff; }}
  .card.blue-left {{ border-left:4px solid var(--blue); }}
  .card.black-left {{ border-left:4px solid var(--black); }}
  .card.red-left {{ border-left:4px solid #DC2626; background:#FFFBFB; }}
  .card.green-left {{ border-left:4px solid #059669; background:#F8FFFC; }}
  .verdict-box {{ background:linear-gradient(135deg,#0A0F1C 0%,#172554 100%); color:#fff; border-radius:8px; padding:12px 14px; border:2px solid var(--blue-mid); }}
  .verdict-head {{ display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:7px; }}
  .verdict-pill {{ background:{verdict_pill_bg}; color:#0A0F1C; font-weight:800; font-size:10px; padding:4px 11px; border-radius:99px; white-space:nowrap; }}
  .verdict-title {{ font-size:13.2px; font-weight:800; color:#fff; }}
  .verdict-grid {{ display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-top:6px; }}
  .v-item {{ background:rgba(255,255,255,0.08); border:1px solid rgba(147,197,253,0.3); border-radius:6px; padding:7px 9px; font-size:9px; }}
  .v-item strong {{ display:block; color:#93C5FD; font-size:8.6px; margin-bottom:2px; }}
  table {{ width:100%; border-collapse:collapse; font-size:9.2px; }}
  thead th {{ background:var(--black); color:#fff; font-weight:700; padding:6px 6px; text-align:left; border-bottom:2.5px solid var(--blue-bright); font-size:8.7px; }}
  thead th.r, tbody td.r {{ text-align:right; }}
  thead th.c, tbody td.c {{ text-align:center; }}
  tbody td {{ padding:4.8px 6px; border-bottom:1px solid var(--border-soft); vertical-align:middle; }}
  tbody tr:nth-child(even) {{ background:#F8FAFC; }}
  tbody tr.highlight-row {{ background:#DBEAFE !important; font-weight:700; }}
  tbody tr.highlight-row td {{ border-top:1.5px solid var(--blue); border-bottom:1.5px solid var(--blue); }}
  tbody tr.total-row {{ background:#EFF6FF !important; font-weight:800; }}
  tbody tr.total-row td {{ border-top:1.5px solid var(--black); border-bottom:2px solid var(--blue-dark); }}
  table.compact td, table.compact th {{ padding:4.2px 5px; font-size:8.3px; }}
  table.blue-head thead th {{ background:var(--blue-dark); border-bottom-color:var(--black); }}
  .pill {{ display:inline-block; padding:1.5px 6px; border-radius:99px; font-size:8px; font-weight:700; white-space:nowrap; }}
  .p-blue {{ background:var(--blue-light); color:var(--blue-dark); border:1px solid #93C5FD; }}
  .p-black {{ background:var(--black); color:#fff; }}
  .p-green {{ background:var(--green-bg); color:var(--green-txt); border:1px solid var(--green-bdr); }}
  .p-amber {{ background:var(--amber-bg); color:var(--amber-txt); border:1px solid var(--amber-bdr); }}
  .p-red {{ background:var(--red-bg); color:var(--red-txt); border:1px solid var(--red-bdr); }}
  .timeline {{ display:grid; gap:4px; }}
  .t-step {{ background:var(--blue-ice); border:1px solid #BFDBFE; border-radius:6px; padding:6px 4px; text-align:center; }}
  .t-step.active {{ background:var(--blue); color:#fff; border-color:var(--black); }}
  .t-step .t-dt {{ font-size:8.8px; font-weight:800; }}
  .t-step .t-lb {{ font-size:7.8px; color:var(--muted); font-weight:600; }}
  .t-step.active .t-lb {{ color:#DBEAFE; }}
  .bar-track {{ background:#E2E8F0; border-radius:99px; height:10px; overflow:hidden; display:flex; width:100%; }}
  .bar-fill {{ height:100%; }}
  .stack-legend {{ display:flex; gap:10px; flex-wrap:wrap; font-size:8.3px; font-weight:700; margin-top:4px; }}
  .dot {{ display:inline-block; width:8px; height:8px; border-radius:2px; margin-right:4px; vertical-align:middle; }}
  .note-box {{ background:var(--blue-ice); border-left:4px solid var(--blue); border-radius:0 6px 6px 0; padding:6px 10px; font-size:8.9px; color:var(--navy); }}
  .warn-box {{ background:var(--red-bg); border-left:4px solid #DC2626; border-radius:0 6px 6px 0; padding:6px 10px; font-size:8.9px; color:#7F1D1D; }}
  .amber-box {{ background:var(--amber-bg); border-left:4px solid #D97706; border-radius:0 6px 6px 0; padding:6px 10px; font-size:8.9px; color:#78350F; }}
  .rm-item {{ display:flex; gap:8px; padding:6.5px 8px; border-radius:6px; border:1px solid var(--border-soft); background:#fff; margin-bottom:5.5px; }}
  .rm-badge {{ min-width:22px; height:22px; border-radius:5px; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:9.2px; color:#fff; flex-shrink:0; }}
  .rm-body h4 {{ font-size:9.5px; font-weight:800; color:var(--black); margin-bottom:1px; }}
  .rm-body p {{ font-size:8.4px; color:var(--muted); line-height:1.38; }}
  .svg-box {{ background:#fff; border:1px solid var(--border); border-radius:7px; padding:7px 9px; }}
  .svg-title {{ font-size:9.4px; font-weight:800; color:var(--black); margin-bottom:3px; display:flex; justify-content:space-between; align-items:center; }}
  .svg-title span {{ font-size:7.8px; color:var(--muted); font-weight:600; }}
  .svg-empty {{ padding:18px; text-align:center; color:var(--muted); font-size:8.8px; background:#F8FAFC; border-radius:6px; }}
  .disclaimer {{ background:#0A0F1C; color:#CBD5E1; border-radius:7px; padding:10px 13px; font-size:8.4px; line-height:1.45; border-left:5px solid var(--blue-mid); }}
  .disclaimer strong {{ color:#93C5FD; }}
  @media print {{
    body {{ background:#fff; }}
    .no-print {{ display:none !important; }}
    .report-wrap {{ margin:0; gap:0; max-width:none; }}
    .page {{ width:auto; min-height:277mm; box-shadow:none; border-radius:0; padding:0; margin:0; }}
  }}
</style>
</head>
<body>
<div class="toolbar no-print">
  <div style="font-weight:700;font-size:12.5px;">● {_e(s.company_name_en.upper())} — IPO RESEARCH REPORT (BLUE / WHITE / BLACK)</div>
  <button class="btn-print" onclick="window.print()">🖨️ PDF Save / Print</button>
</div>
<div class="report-wrap">

<!-- PAGE 1 -->
<section class="page">
  <div class="page-body">
    <div class="hero">
      <div class="hero-top">
        <span class="hero-badge">{_e(cat_upper)} IPO • {_e(doc_upper)} • BOOK BUILT</span>
        <span class="hero-date">{_e(s.report_date_gu)}</span>
      </div>
      <h1>{_e(s.company_name_gu)}<br><span style="font-size:16.5px;color:#93C5FD;font-weight:700;">{_e(s.company_name_en)} — સંપૂર્ણ IPO રિસર્ચ રિપોર્ટ</span></h1>
      <p class="hero-sub">{_e(s.subtitle_gu)}</p>
      <div class="hero-tags">
        <span class="hero-tag">{_e(s.exchange)}</span>
        <span class="hero-tag">CIN: {_e(s.cin)}</span>
        <span class="hero-tag">ISIN: {_e(s.isin)}</span>
        <span class="hero-tag">{_e(s.doc_ref_note or s.document_type)}</span>
        <span class="hero-tag">10-વિભાગ Blueprint</span>
      </div>
    </div>

    <div class="g6">
      <div class="kpi-card dark"><div class="kpi-lbl">પ્રાઈસ બેન્ડ ({f"FV ₹{s.face_value:g}" if s.face_value is not None else "FV NA"})</div><div class="kpi-val">{_e(pb_str)}</div><div class="kpi-note">એન્કર ભાવ: {f"₹{a.anchor_price:g}" if a.anchor_price else "TBD"}</div></div>
      <div class="kpi-card blue-val"><div class="kpi-lbl">કુલ ઈશ્યૂ સાઈઝ</div><div class="kpi-val">{_fmt_cr(s.total_issue_cr)}</div><div class="kpi-note">Fresh: {_fmt_cr(s.fresh_issue_cr,1)} | OFS: {_fmt_cr(s.ofs_amount_cr,1)}</div></div>
      <div class="kpi-card white"><div class="kpi-lbl">Post-IPO માર્કેટ કેપ</div><div class="kpi-val">{_fmt_cr(ipo.get("post_mcap_cr"))}</div><div class="kpi-note">{f"{ipo['post_shares_cr']:.2f} Cr શેર" if ipo.get("post_shares_cr") else "TBD"}</div></div>
      <div class="kpi-card white"><div class="kpi-lbl">લોટ સાઈઝ &amp; મિનિમમ</div><div class="kpi-val">{f"{s.lot_size} શેર" if s.lot_size else "TBD"}</div><div class="kpi-note">{(f"રિટેલ ({ipo.get('min_lots',1)} લોટ મિનિ.): ₹{ipo['retail_min_amt']:,}" if (ipo.get("min_lots") or 1) > 1 else f"રિટેલ: ₹{ipo['retail_min_amt']:,}") if ipo.get("retail_min_amt") else "પ્રાઈસ બેન્ડ પછી"}</div></div>
      <div class="kpi-card blue-val"><div class="kpi-lbl">Fresh vs OFS</div><div class="kpi-val">{f"{ipo['fresh_pct']:.1f}% / {ipo['ofs_pct']:.1f}%" if ipo.get("fresh_pct") is not None and ipo.get("ofs_pct") is not None else "TBD"}</div><div class="kpi-note">મૂડી માળખું</div></div>
      <div class="kpi-card dark"><div class="kpi-lbl">અનઓફિશિયલ GMP*</div><div class="kpi-val" style="font-size:13.5px;">{_e(s.gmp_text)}</div><div class="kpi-note">{f"અંદાજિત લિસ્ટિંગ: ₹{ipo['est_listing_price']:g} ({ipo['gmp_premium_pct']:+.1f}%)" if ipo.get("est_listing_price") is not None and ipo.get("gmp_premium_pct") is not None else "બિનસત્તાવાર સેન્ટિમેન્ટ"}</div></div>
    </div>

    <div class="verdict-box">
      <div class="verdict-head">
        <div><div style="font-size:8.6px;color:#93C5FD;font-weight:700;">EXECUTIVE RESEARCH VERDICT</div><div class="verdict-title">{_e(report.verdict.verdict_headline)}</div></div>
        <span class="verdict-pill">{_e(report.verdict.verdict_pill)}</span>
      </div>
      <div class="verdict-grid">
        <div class="v-item"><strong>વેલ્યુએશન (P/E)</strong>FY ({_e(val.get("latest_fy_label","FY"))}): <b>{_fmt_x(val.get("pe_fy_post"),1)}</b><br>H1 Ann.: <b>{_fmt_x(val.get("pe_stub_post"),1)}</b></div>
        <div class="v-item"><strong>કેશ કન્વર્ઝન</strong>સંચિત CFO/PAT: <b>{_fmt_pct(cagr.get("cum_cfo_pat_pct"),1)}</b><br>Latest CFO: <b>{_fmt_cr(periods[0].cfo_cr) if periods else "NA"}</b></div>
        <div class="v-item"><strong>એન્કર / BRLM</strong>Domestic MF: <b>{_fmt_pct(a.domestic_mf_pct,1)}</b><br>BRLM Open &gt;0%: <b>{bc.get("open_pos",0)}/{bc.get("open_count",0)}</b></div>
      </div>
    </div>

    <div><div class="sub-hdr"><span>📅 IPO સમયપત્રક (Tentative Schedule)</span><span class="ref">{_e(s.doc_ref_note)}</span></div>{t_steps_html}{f'<div class="note-box" style="margin-top:5px;padding:4px 9px;font-size:8.1px;"><strong>📡 લાઈવ સબસ્ક્રિપ્શન / લિસ્ટિંગ:</strong> {_e(s.subscription_status_gu)}</div>' if s.subscription_status_gu and "હજુ IPO ઓપન થયો નથી / ઉપલબ્ધ નથી" not in s.subscription_status_gu else ""}</div>

    <div class="g2">
      <div class="card"><div class="sub-hdr"><span>📋 ઈશ્યૂની મુખ્ય વિગતો</span></div>
        <table class="compact"><tbody>
          <tr><td><strong>Pre-IPO શેર</strong></td><td class="r">{f"{s.pre_ipo_shares_cr:.2f} Cr" if s.pre_ipo_shares_cr else "NA"}</td></tr>
          <tr><td><strong>Fresh Issue / OFS</strong></td><td class="r">{_fmt_cr(s.fresh_issue_cr,1)} / {_fmt_cr(s.ofs_amount_cr,1)}</td></tr>
          <tr><td><strong>Post-IPO શેર</strong></td><td class="r">{f"{ipo['post_shares_cr']:.2f} Cr" if ipo.get("post_shares_cr") else "NA"}</td></tr>
          <tr><td><strong>Promoter + PG</strong></td><td class="r">{f"{sh.promoter_pre_pct+sh.pg_pre_pct:.1f}%" if (sh.promoter_pre_pct + sh.pg_pre_pct + sh.public_pre_pct) > 0 else "TBD"} → {f"{(sh.promoter_post_pct or 0)+(sh.pg_post_pct or 0):.1f}%" if sh.promoter_post_pct is not None else "TBD"}</td></tr>
          <tr><td><strong>Pre-IPO ડીલ</strong></td><td class="r">{_e(s.pre_ipo_secondary_note or "NA")}</td></tr>
          <tr><td><strong>ક્રેડિટ રેટિંગ</strong></td><td class="r"><span class="pill p-blue">{_e(s.credit_rating)}</span></td></tr>
        </tbody></table>
      </div>
      <div class="card"><div class="sub-hdr"><span>🏦 મધ્યસ્થીઓ &amp; રિઝર્વેશન</span></div>
        <table class="compact"><tbody>
          <tr><td><strong>BRLM</strong></td><td class="r">{_e(s.brlm_name)}</td></tr>
          <tr><td><strong>Registrar</strong></td><td class="r">{_e(s.registrar_name)}</td></tr>
          <tr><td><strong>Statutory Auditor</strong></td><td class="r">{_e(s.auditor_name)}</td></tr>
          <tr><td><strong>Monitoring Agency</strong></td><td class="r">{_e(s.monitoring_agency)}</td></tr>
          <tr><td><strong>Industry Report</strong></td><td class="r">{_e(s.industry_consultant)}</td></tr>
          <tr><td><strong>QIB / NIB / Retail</strong></td><td class="r">{f"{s.qib_pct:g}%" if s.qib_pct is not None else "NA"} / {f"{s.nib_pct:g}%" if s.nib_pct is not None else "NA"} / {f"{s.retail_pct:g}%" if s.retail_pct is not None else "NA"}</td></tr>
        </tbody></table>
        <div class="bar-track" style="height:11px;margin-top:8px;">
          <div class="bar-fill" style="width:{s.qib_pct or 0}%;background:#0A0F1C;"></div>
          <div class="bar-fill" style="width:{s.nib_pct or 0}%;background:#3B82F6;"></div>
          <div class="bar-fill" style="width:{s.retail_pct or 0}%;background:#1D4ED8;"></div>
        </div>
        <div class="stack-legend"><span><i class="dot" style="background:#0A0F1C;"></i>QIB {f"{s.qib_pct:g}%" if s.qib_pct is not None else "NA"}</span><span><i class="dot" style="background:#3B82F6;"></i>NIB {f"{s.nib_pct:g}%" if s.nib_pct is not None else "NA"}</span><span><i class="dot" style="background:#1D4ED8;"></i>Retail {f"{s.retail_pct:g}%" if s.retail_pct is not None else "NA"}</span></div>
      </div>
    </div>

    <div class="card blue-tint">
      <div style="font-size:9px;font-weight:800;color:var(--blue-dark);margin-bottom:4px;">📑 રિપોર્ટના વિભાગો (10-Page Blueprint Map)</div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:4px 10px;font-size:8.6px;font-weight:600;">
        <div><b>01.</b> બિઝનેસ &amp; ક્ષમતા (પાનું 2)</div><div><b>04.</b> ઇન્ડસ્ટ્રી &amp; વેલ્યુએશન (પાનું 5)</div><div><b>07.</b> એન્કર બુક &amp; લોક-ઈન (પાનું 8)</div>
        <div><b>02.</b> ફાઇનાન્સિયલ &amp; ફોરેન્સિક (પાનું 3)</div><div><b>05.</b> પીયર્સ સરખામણી (પાનું 6)</div><div><b>08.</b> BRLM ટ્રેક રેકોર્ડ (પાનું 9)</div>
        <div><b>03.</b> KPIs &amp; કેશ સાઈકલ (પાનું 4)</div><div><b>06.</b> Moat &amp; જોખમો (પાનું 7)</div><div><b>09.</b> અંતિમ ચુકાદો &amp; ડિસ્ક્લેમર (પાનું 10)</div>
      </div>
    </div>

    <div class="amber-box"><strong>*અગત્યની નોંધ:</strong> GMP બિનસત્તાવાર અને અનિયંત્રિત સેન્ટિમેન્ટ ઇન્ડિકેટર છે. આ રિપોર્ટ IPO Research Terminal દ્વારા ઓટોમેટિક તૈયાર થયો છે — રોકાણ સલાહ નથી.</div>
  </div>
  {foot(1, f"{cat_upper} IPO Research Report")}
</section>

<!-- PAGE 2 -->
<section class="page">{rhdr("વિભાગ 01 • બિઝનેસ મોડલ, મિક્સ અને ક્ષમતા")}<div class="page-body">
  <div class="sec-title"><div class="sec-num">01</div><h2>કંપનીનો બિઝનેસ, ક્ષમતા અને ઓફરનો હેતુ</h2><span class="sec-en">Business Model &amp; Objects</span></div>
  <div class="g4">{v_cards}</div>
  <div><div class="sub-hdr"><span>📊 આવક અને ભૌગોલિક મિક્સ</span><span class="ref">{_e(report.business.rev_mix_ref)}</span></div>
    <table class="compact blue-head"><thead><tr>{rm_thead}</tr></thead><tbody>{rm_tbody or '<tr><td class="c">RHP/DRHP ડેટા</td></tr>'}</tbody></table>
  </div>
  <div class="g2">
    <div class="svg-box"><div class="svg-title">ડોમેસ્ટિક vs એક્સપોર્ટ મિક્સ (%) <span>{_e(report.business.geo_note)}</span></div>{_svg_geo_mix(report)}</div>
    <div class="svg-box"><div class="svg-title">ગ્રાહક &amp; સપ્લાયર નિર્ભરતા <span>Concentration Audit</span></div>{_svg_concentration(report)}</div>
  </div>
  <div class="svg-box"><div class="svg-title">ઉત્પાદન ક્ષમતા વપરાશ (%) <span>{_e(report.business.capacity_note)}</span></div>{_svg_capacity(report)}</div>
  <div class="g2">
    <div class="card blue-tint"><div class="sub-hdr"><span>💰 Fresh Issue ઉપયોગ ({_fmt_cr(s.fresh_issue_cr)})</span></div>
      <div style="font-size:8.7px;display:flex;flex-direction:column;gap:4.5px;">{obj_items}</div>
      <div class="bar-track" style="height:10px;margin-top:7px;">{obj_bar}</div>
    </div>
    <div class="card"><div class="sub-hdr"><span>👥 પ્રમોટર્સ &amp; શેરહોલ્ડિંગ</span></div>
      <div style="font-size:8.4px;color:var(--muted);margin-bottom:6px;">{prom_bullets}</div>
      <div style="font-size:8.2px;font-weight:700;margin-bottom:2px;">Pre-IPO (Promoter+PG: {f"{sh.promoter_pre_pct+sh.pg_pre_pct:.1f}%" if (sh.promoter_pre_pct + sh.pg_pre_pct + sh.public_pre_pct) > 0 else "TBD"} | Public: {f"{sh.public_pre_pct:.1f}%" if (sh.promoter_pre_pct + sh.pg_pre_pct + sh.public_pre_pct) > 0 else "TBD"})</div>
      <div class="bar-track" style="height:10px;margin-bottom:5px;">
        <div class="bar-fill" style="width:{sh.promoter_pre_pct}%;background:#0A0F1C;"></div>
        <div class="bar-fill" style="width:{sh.pg_pre_pct}%;background:#1D4ED8;"></div>
        <div class="bar-fill" style="width:{sh.public_pre_pct}%;background:#93C5FD;"></div>
      </div>
      <div style="font-size:8.2px;font-weight:700;margin-bottom:2px;">Post-IPO (Promoter+PG: {f"{(sh.promoter_post_pct or 0)+(sh.pg_post_pct or 0):.1f}%" if sh.promoter_post_pct is not None else "TBD"} | Public: {f"{sh.public_post_pct:.1f}%" if sh.public_post_pct is not None else "TBD"})</div>
      <div class="bar-track" style="height:10px;">
        <div class="bar-fill" style="width:{sh.promoter_post_pct or 0}%;background:#0A0F1C;"></div>
        <div class="bar-fill" style="width:{sh.pg_post_pct or 0}%;background:#1D4ED8;"></div>
        <div class="bar-fill" style="width:{sh.public_post_pct or 0}%;background:#93C5FD;"></div>
      </div>
      <div class="stack-legend"><span><i class="dot" style="background:#0A0F1C;"></i>Promoters</span><span><i class="dot" style="background:#1D4ED8;"></i>PG</span><span><i class="dot" style="background:#93C5FD;"></i>Public</span></div>
    </div>
  </div>
  <div class="warn-box"><strong>🔍 ઓર્ડર બુક &amp; ટેન્ડર:</strong> {_e(report.business.order_book_note)}</div>
</div>{foot(2, "વિભાગ 01: બિઝનેસ મોડલ")}</section>

<!-- PAGE 3 -->
<section class="page">{rhdr("વિભાગ 02 • ફાઇનાન્સિયલ પર્ફોર્મન્સ & ફોરેન્સિક ચેક")}<div class="page-body">
  <div class="sec-title"><div class="sec-num">02</div><h2>કંપનીના ફાઇનાન્સિયલ &amp; ફોરેન્સિક રેડ ફ્લેગ્સ</h2><span class="sec-en">P&amp;L, Balance Sheet &amp; Cash Flows</span></div>
  <div><div class="sub-hdr"><span>📈 નફા-નુકસાન પત્રક (₹ કરોડમાં)</span><span class="ref">{_e(report.financials.basis_note)}</span></div>
    <table class="compact"><thead><tr><th>પર્ટિક્યુલર્સ (₹ Cr)</th>{p_hdrs}<th class="c">{_e(cagr.get("label","CAGR"))}</th></tr></thead><tbody>{pnl_rows}</tbody></table>
    <div style="font-size:7.8px;color:var(--muted);margin-top:2px;">{_e(report.financials.footnote)}</div>
    {ac_strip}
  </div>
  <div class="g2">
    <div class="svg-box"><div class="svg-title">આવક અને PAT ટ્રેન્ડ (₹ Cr) <span>અલગ સ્કેલ</span></div>{_svg_rev_pat(report)}</div>
    <div class="svg-box"><div class="svg-title">CFO vs PAT — કેશ કન્વર્ઝન <span>કુલ: {_fmt_pct(cagr.get("cum_cfo_pat_pct"),1)}</span></div>{_svg_cfo_pat(report)}</div>
  </div>
  <div><div class="sub-hdr"><span>🏦 બેલેન્સ શીટ અને કેશ ફ્લો સારાંશ (₹ કરોડમાં)</span><span class="ref">{_e(report.financials.nov_debt_note)}</span></div>
    <table class="compact blue-head"><thead><tr><th>પર્ટિક્યુલર્સ (₹ Cr)</th>{p_hdrs}</tr></thead><tbody>{bs_rows}</tbody></table>
  </div>
  <div class="sub-hdr"><span>🚨 ફોરેન્સિક રેડ ફ્લેગ ઓડિટ</span></div>
  <div class="g3">{rf_cards}</div>
</div>{foot(3, "વિભાગ 02: ફાઇનાન્સિયલ & ફોરેન્સિક")}</section>

<!-- PAGE 4 -->
<section class="page">{rhdr("વિભાગ 03 • કી પર્ફોર્મન્સ રેશિયો & વર્કિંગ કેપિટલ")}<div class="page-body">
  <div class="sec-title"><div class="sec-num">03</div><h2>કી પર્ફોર્મન્સ રેશિયો (KPIs) &amp; વર્કિંગ કેપિટલ સાઈકલ</h2><span class="sec-en">Margins, Returns &amp; CCC</span></div>
  <div class="g4">
    <div class="kpi-card"><div class="kpi-lbl">EBITDA Margin</div><div class="kpi-val">{_fmt_pct(latest_pm.get("ebitda_margin"),2)}</div><div class="kpi-note">{_e(latest_pm.get("label",""))}</div></div>
    <div class="kpi-card white"><div class="kpi-lbl">PAT Margin (TI)</div><div class="kpi-val">{_fmt_pct(latest_pm.get("pat_margin_ti"),2)}</div><div class="kpi-note">FY: {_fmt_pct(fy_pm.get("pat_margin_ti"),2)}</div></div>
    <div class="kpi-card dark"><div class="kpi-lbl">Debt / Equity</div><div class="kpi-val">{_fmt_x(latest_pm.get("de_ratio"))} → {_fmt_x(val.get("post_de"))}</div><div class="kpi-note">Post-IPO દેવું ઘટાડો</div></div>
    <div class="kpi-card blue-val"><div class="kpi-lbl">ROE / ROCE (FY)</div><div class="kpi-val">{_fmt_pct(fy_pm.get("roe_pct"))} / {_fmt_pct(fy_pm.get("roce_pct"))}</div><div class="kpi-note">{_e(fy_pm.get("label",""))}</div></div>
  </div>
  <div><div class="sub-hdr"><span>📐 સંપૂર્ણ KPI &amp; રેશિયો કોષ્ટક</span><span class="ref">Python Deterministic Engine</span></div>
    <table class="compact"><thead><tr><th>રેશિયો / KPI</th>{p_hdrs}</tr></thead><tbody>{kpi_rows}</tbody></table>
    <div style="font-size:7.8px;color:var(--muted);margin-top:2px;">{_e(report.kpis.kpi_footnote)}</div>
  </div>
  <div class="svg-box"><div class="svg-title">વર્કિંગ કેપિટલ સાઈકલ — CCC (દિવસો, Closing Basis) <span>Deb + Inv − Pay</span></div>{_svg_ccc(report)}</div>
  <div class="sub-hdr"><span>⚙️ સેક્ટર-સ્પેસિફિક KPIs</span></div>
  <div class="g4">{sector_cards}</div>
  <div class="note-box"><strong>💡 અગત્યની નોંધ:</strong> {_e(report.kpis.wc_note or "LC Acceptances અને રો-મટિરિયલ ભાવની વધઘટ વર્કિંગ કેપિટલ સાઈકલ પર સીધી અસર કરે છે.")}</div>
</div>{foot(4, "વિભાગ 03: KPIs & વર્કિંગ કેપિટલ")}</section>

<!-- PAGE 5 -->
<section class="page">{rhdr("વિભાગ 04 • ઇન્ડસ્ટ્રી TAM & વેલ્યુએશન સરખામણી")}<div class="page-body">
  <div class="sec-title"><div class="sec-num">04</div><h2>ઇન્ડસ્ટ્રી આઉટલુક અને વેલ્યુએશન સરખામણી</h2><span class="sec-en">TAM, Growth Drivers &amp; Multiples</span></div>
  <div class="svg-box"><div class="svg-title">ઇન્ડસ્ટ્રી TAM &amp; CAGR <span>{_e(report.industry.source_note)}</span></div>{_svg_industry_tam(report)}</div>
  <div class="g4">{drv_cards}</div>
  <div><div class="sub-hdr"><span>⚖️ ઇન્ડસ્ટ્રી vs કંપની વેલ્યુએશન (@ {_e(pb_str)})</span><span class="ref">MCap: {_fmt_cr(ipo.get("post_mcap_cr"))} | EV: {_fmt_cr(val.get("post_ev_cr"))}</span></div>
    <table class="compact blue-head"><thead><tr><th>મેટ્રિક</th><th class="c">RHP પીયર્સ</th><th class="c">લાઈવ Avg</th><th class="c">કંપની ({_e(val.get("latest_fy_label","FY"))})</th><th class="c">કંપની (H1 Ann.)</th></tr></thead><tbody>
      <tr class="highlight-row"><td>P/E Ratio (Post)</td><td class="c">{_fmt_x(report.industry.rhp_peer_pe_low,1)} – {_fmt_x(report.industry.rhp_peer_pe_high,1)} | Avg {_fmt_x(report.industry.rhp_peer_pe_avg,1)}</td><td class="c"><b>{_fmt_x(report.industry.live_peer_pe_avg,1)}</b></td><td class="c"><span class="pill p-red">{_fmt_x(val.get("pe_fy_post"))}</span></td><td class="c"><span class="pill p-blue">{_fmt_x(val.get("pe_stub_post"))}</span></td></tr>
      <tr><td><strong>EV / EBITDA</strong></td><td class="c">—</td><td class="c">{_e(report.industry.live_ev_ebitda_range)}</td><td class="c">{_fmt_x(val.get("ev_ebitda_fy"))}</td><td class="c">{_fmt_x(val.get("ev_ebitda_stub"))}</td></tr>
      <tr><td><strong>P/B Ratio</strong></td><td class="c">—</td><td class="c">{_e(report.industry.live_pb_range)}</td><td class="c">{_fmt_x(val.get("pb_pre"))} (Pre)</td><td class="c">{_fmt_x(val.get("pb_post"))} (Post)</td></tr>
      <tr><td><strong>MCap / Sales</strong></td><td class="c">—</td><td class="c">—</td><td class="c">{_fmt_x(val.get("mcap_sales_fy"))}</td><td class="c">{_fmt_x(val.get("mcap_sales_stub"))}</td></tr>
    </tbody></table>
  </div>
  <div class="svg-box"><div class="svg-title">P/E મલ્ટિપલ સરખામણી — લાઈવ માર્કેટ <span>નીચો P/E = સસ્તો શેર</span></div>{_svg_pe_comparison(report)}</div>
  <div class="amber-box"><strong>‡ ચેતવણી:</strong> {_e(report.industry.seasonality_warning or "સ્ટબ/અર્ધવાર્ષિક પરિણામોને એન્યુઅલાઈઝ કરતી વખતે સીઝનાલિટી અને વન-ઓફ નફાનું જોખમ ધ્યાનમાં રાખવું.")}</div>
</div>{foot(5, "વિભાગ 04: ઇન્ડસ્ટ્રી & વેલ્યુએશન")}</section>

<!-- PAGE 6 -->
<section class="page">{rhdr("વિભાગ 05 • પીયર્સ સરખામણી (RHP + લાઈવ + Missing Peers)")}<div class="page-body">
  <div class="sec-title"><div class="sec-num">05</div><h2>પીયર્સ સરખામણી અને લાઈવ વેલ્યુએશન</h2><span class="sec-en">Listed Peers Side-by-Side</span></div>
  <div><div class="sub-hdr"><span>🏢 RHP પીયર્સ — લાઈવ માર્કેટ સરખામણી</span><span class="ref">{_e(report.peers.rhp_ref)}</span></div>
    <table class="compact"><thead><tr><th>કંપની</th><th class="r">MCap</th><th class="r">FY Rev</th><th class="c">CAGR</th><th class="c">EBITDA/PAT</th><th class="c">ROE/ROCE</th><th class="c">D/E</th><th class="c">RHP P/E</th><th class="c">લાઈવ P/E</th><th class="c">EV/EBITDA</th><th class="c">P/B</th></tr></thead><tbody>{peer_rows_html}</tbody></table>
  </div>
  <div><div class="sub-hdr"><span>🔎 RHP માં ન ઉમેરાયેલા સાચા લિસ્ટેડ પીયર્સ</span></div>
    <table class="compact blue-head"><thead><tr><th>કંપની</th><th class="r">લાઈવ MCap</th><th class="c">લાઈવ P/E</th><th class="c">EV/EBITDA</th><th class="c">P/B</th><th>પ્રોફાઈલ</th></tr></thead><tbody>{missing_rows_html}</tbody></table>
  </div>
  {h2h_html}
  <div class="note-box"><strong>📌 ડેટા પારદર્શિતા:</strong> {_e(report.peers.transparency_note)}</div>
</div>{foot(6, "વિભાગ 05: પીયર્સ સરખામણી")}</section>

<!-- PAGE 7 -->
<section class="page">{rhdr("વિભાગ 06 • મુખ્ય તાકાત (Moat) & જોખમો (Risk Audit)")}<div class="page-body">
  <div class="sec-title"><div class="sec-num">06</div><h2>મુખ્ય તાકાત (Moat) અને કંપની-સ્પેસિફિક જોખમો</h2><span class="sec-en">Economic Moat &amp; Risk Factors</span></div>
  <div class="g2" style="align-items:start;">
    <div><div class="sub-hdr"><span>🛡️ વાસ્તવિક બિઝનેસ તાકાત (Real Moat)</span></div>{moat_html}</div>
    <div><div class="sub-hdr"><span>⚠️ ટોપ કંપની-સ્પેસિફિક જોખમો</span></div>{risk_html}</div>
  </div>
  <div class="svg-box"><div class="svg-title">કોન્ટિન્જન્ટ લાયેબિલિટીઝ &amp; કેસ (% of Net Worth {_fmt_cr(c.get("latest_nw_cr"))}) <span>RHP / DRHP</span></div>{_svg_liabilities(report)}</div>
  <div class="note-box"><strong>✅ પ્રમોટર બેકગ્રાઉન્ડ ચેક:</strong> {_e(report.moat_risks.promoter_check_note or "ક્રિમિનલ/SEBI કેસ અને સ્ટ્રક-ઓફ કંપની લિંક્સ RHP મુજબ તપાસવા.")}</div>
</div>{foot(7, "વિભાગ 06: Moat & જોખમો")}</section>

<!-- PAGE 8 -->
<section class="page">{rhdr("વિભાગ 07 • એન્કર બુક & ક્વોટા ફાળવણી વિશ્લેષણ")}<div class="page-body">
  <div class="sec-title"><div class="sec-num">07</div><h2>{p8_sec_title}</h2><span class="sec-en">{_e(p8_sec_en)}</span></div>
  <div class="g4">{p8_kpis_html}</div>
  <div class="g2">
    <div class="svg-box" style="display:flex;align-items:center;gap:10px;">{p8_donut_html}</div>
    <div class="card blue-tint"><div class="sub-hdr"><span>🔍 ગુણવત્તા &amp; Red Flag ચેક</span></div><div style="font-size:8.8px;line-height:1.48;">{anch_notes_html}</div></div>
  </div>
  <div><div class="sub-hdr"><span>{p8_tbl_title}</span></div>
    <table class="blue-head"><thead>{p8_tbl_head}</thead><tbody>{anch_rows}</tbody></table>
  </div>
  <div class="card dark-tint">{p8_lock_html}</div>
</div>{foot(8, "વિભાગ 07: એન્કર બુક & ક્વોટા")}</section>

<!-- PAGE 9 -->
<section class="page">{rhdr("વિભાગ 08 • લીડ મેનેજર (BRLM) ટ્રેક રેકોર્ડ")}<div class="page-body">
  <div class="sec-title"><div class="sec-num">08</div><h2>લીડ મેનેજર (BRLM) — {_e(report.brlm.name)}</h2><span class="sec-en">Past 3 Years Track Record</span></div>
  <div class="g4">
    <div class="kpi-card dark"><div class="kpi-lbl">કુલ IPOs (3 FY)</div><div class="kpi-val">{f"{report.brlm.total_3yr_ipos} IPOs" if report.brlm.total_3yr_ipos else f"{bc.get('open_count',0)} IPOs"}</div><div class="kpi-note">{_e(report.brlm.yearly_breakdown)}</div></div>
    <div class="kpi-card"><div class="kpi-lbl">Open &gt; 0%</div><div class="kpi-val">{bc.get("open_pos",0)} / {bc.get("open_count",0)}</div><div class="kpi-note">Avg: {_fmt_pct(bc.get("open_avg"),2,True)}</div></div>
    <div class="kpi-card white"><div class="kpi-lbl">+30 દિવસ</div><div class="kpi-val">{bc.get("d30_pos",0)} / {bc.get("d30_count",0)}</div><div class="kpi-note">Avg: {_fmt_pct(bc.get("d30_avg"),2,True)}</div></div>
    <div class="kpi-card white"><div class="kpi-lbl">+180 દિવસ</div><div class="kpi-val">{bc.get("d180_pos",0)} / {bc.get("d180_count",0)}</div><div class="kpi-note">Avg: {_fmt_pct(bc.get("d180_avg"),2,True)}</div></div>
  </div>
  <div><div class="sub-hdr"><span>📊 છેલ્લા ઇક્વિટી IPOs નું પ્રદર્શન (Open Price આધારે)</span></div>
    <table class="compact"><thead><tr><th>#</th><th>કંપની</th><th class="r">ઈશ્યૂ</th><th class="r">Open</th><th class="c">Open %</th><th class="c">+30d</th><th class="c">+90d</th><th class="c">+180d</th></tr></thead><tbody>{brlm_rows}</tbody></table>
  </div>
  <div class="svg-box"><div class="svg-title">BRLM સરેરાશ રિટર્ન (%) — સમય સાથે ટ્રેન્ડ <span>Open → +30d → +90d → +180d</span></div>{_svg_brlm_avg(report)}</div>
  <div class="g2">
    <div class="card blue-left"><h4 style="font-size:9.8px;color:var(--blue-dark);margin-bottom:2px;">🎯 {_e(report.brlm.pricing_habit_title)}</h4><p style="font-size:8.6px;">{_e(report.brlm.pricing_habit_body or "પ્રાઈસિંગ પેટર્ન ડેટા આધારે.")}</p></div>
    <div class="card black-left"><h4 style="font-size:9.8px;margin-bottom:2px;">💡 {_e(report.brlm.case_study_title)}</h4><p style="font-size:8.6px;">{_e(report.brlm.case_study_body or "સમાન સેક્ટર IPO ટ્રેક રેકોર્ડ.")}</p></div>
  </div>
</div>{foot(9, "વિભાગ 08: BRLM ટ્રેક રેકોર્ડ")}</section>

<!-- PAGE 10 -->
<section class="page">{rhdr("વિભાગ 09 • લિસ્ટિંગ અંદાજ, અંતિમ ચુકાદો & ડિસ્ક્લેમર")}<div class="page-body">
  <div class="sec-title"><div class="sec-num">09</div><h2>સંભવિત લિસ્ટિંગ નફો, લાંબો ગાળો અને અંતિમ ચુકાદો</h2><span class="sec-en">Final Verdict &amp; Impact</span></div>
  <div class="g2">
    <div class="card black-left"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;"><h3 style="font-size:10.8px;">⚡ (a) ટૂંકો ગાળો (1–7 દિવસ)</h3><span class="pill p-amber">{_e(report.verdict.short_term_badge)}</span></div>
      <div style="font-size:8.8px;line-height:1.52;">{"<br>".join(f"• {_e(b)}" for b in report.verdict.short_term_bullets)}</div></div>
    <div class="card blue-left" style="background:var(--blue-ice);"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;"><h3 style="font-size:10.8px;color:var(--blue-dark);">🚀 (b) લાંબો ગાળો (2–5 વર્ષ)</h3><span class="pill p-blue">{_e(report.verdict.long_term_badge)}</span></div>
      <div style="font-size:8.8px;line-height:1.52;">{"<br>".join(f"• {_e(b)}" for b in report.verdict.long_term_bullets)}</div></div>
  </div>
  <div><div class="sub-hdr"><span>🧮 દેવું ચૂકવણી → વાર્ષિક વ્યાજ બચત &amp; PAT અસર</span><span class="ref">Tax: {(report.verdict.tax_rate_pct if report.verdict.tax_rate_pct is not None else (ds.get("tax_rate_pct") or 0.0)):.3f}%</span></div>
    <table class="blue-head"><thead><tr><th>સ્ત્રોત</th><th class="r">રકમ</th><th class="c">વ્યાજદર</th><th class="r">Pre-Tax બચત</th><th class="r">Post-Tax PAT</th><th class="c">FY PAT પર</th><th class="c">H1 Ann. પર</th></tr></thead><tbody>{debt_rows_html}</tbody></table>
    <div style="font-size:7.8px;color:var(--muted);margin-top:2px;">{_e(report.verdict.debt_footnote)}</div>
  </div>
  <div style="background:linear-gradient(135deg,#070B14 0%,#0F172A 42%,#1E3A8A 100%);color:#fff;border-radius:10px;padding:15px 17px;border:2px solid #3B82F6;">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;border-bottom:1px solid rgba(147,197,253,0.3);padding-bottom:8px;margin-bottom:9px;">
      <div><div style="font-size:8.6px;color:#93C5FD;font-weight:700;">(c) અંતિમ રિસર્ચ ચુકાદો</div><div style="font-size:16px;font-weight:800;">{_e(report.verdict.verdict_headline)}</div><div style="font-size:9.2px;color:#DBEAFE;">{_e(report.verdict.verdict_sub)}</div></div>
      <span style="background:{verdict_pill_bg};color:#0A0F1C;font-weight:800;font-size:10.5px;padding:6px 13px;border-radius:99px;white-space:nowrap;">{_e(report.verdict.verdict_pill)}</span>
    </div>
    <div style="font-size:9.2px;font-weight:800;color:#93C5FD;margin-bottom:6px;">મુખ્ય 3 નિર્ણાયક કારણો:</div>
    <div class="g3">{reasons_html}</div>
  </div>
  <div class="card blue-tint"><div class="sub-hdr"><span>🎯 Blueprint સ્કોરકાર્ડ</span></div>
    <div style="display:grid;grid-template-columns:repeat({score_cols},1fr);gap:6px;text-align:center;">{score_html}</div>
  </div>
  <div class="disclaimer"><strong>⚠️ ડિસ્ક્લેમર (DISCLAIMER):</strong> આ રિપોર્ટ <b>માત્ર શૈક્ષણિક અને માહિતીપ્રદ હેતુ માટે</b> IPO Research Terminal દ્વારા તૈયાર કરવામાં આવ્યો છે. આ કોઈપણ પ્રકારની <b>SEBI Registered રોકાણ સલાહ</b> નથી. {_e(report.verdict.disclaimer_extra)} GMP બિનસત્તાવાર અને અનિયંત્રિત છે. શેરબજાર/IPO રોકાણ બજારના જોખમોને આધીન છે — રોકાણ પહેલાં SEBI-રજિસ્ટર્ડ નાણાકીય સલાહકારની સલાહ લો.</div>
</div>{foot(10, "Blueprint રિપોર્ટ (Blue / White / Black Edition)")}</section>

</div>
<script>if (window.self !== window.top) {{ var tb = document.querySelector('.toolbar'); if (tb) tb.remove(); }}</script>
</body></html>'''
