"""Targeted 4-Packet Indian DRHP/RHP Extractor using PyMuPDF.
Splits a 500+ page RHP into 4 laser-focused high-signal text packets in ~2–3s
so parallel Gemini Flash-Lite workers extract EVERY section at Oswal-Cables depth!
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import pymupdf


@dataclass
class DRHPPackets:
    total_pages: int
    avg_chars_per_page: float
    is_scanned: bool
    company_hint: str
    peer_hint: str
    packet_biz: str       # Cover, Offer, Business, Geo/Customer/Capacity, Objects, Promoters
    packet_ind: str       # Industry Overview, TAM/CAGR, Growth Drivers, CareEdge/Frost, Credit Rating
    packet_fin: str       # Restated P&L, BS, CF, KPIs, Peers, Indebtedness, Bank stock diffs, Debt pool
    packet_risk: str      # Risk Factors, Litigation, Contingent Liabilities, RPT, Emphasis of Matter
    packet_brlm: str      # Price Information of Past Issues / BRLM Track Record (last ~120 pages)


MAX_PER_PACKET = 95_000   # ~24k tokens each -> blazingly fast & ultra-accurate on Flash-Lite!
MAX_PAGE_CHARS = 5_500


def _clean(raw: str) -> str:
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    joined = re.sub(r"[ \t]{2,}", " ", "\n".join(lines))
    return joined[:MAX_PAGE_CHARS]


def _pick_pages(
    raw_pages: list[str],
    patterns: list[tuple[str, int]],
    penalties: list[tuple[str, int]],
    must_keep: list[int] | None = None,
    page_range: tuple[int, int] | None = None,
    max_chars: int = MAX_PER_PACKET,
) -> str:
    n = len(raw_pages)
    start_i, end_i = page_range if page_range else (0, n)
    start_i = max(0, start_i)
    end_i = min(n, end_i)

    scored: list[tuple[int, int]] = []
    for idx in range(start_i, end_i):
        raw = raw_pages[idx]
        if len(raw.strip()) < 160 and (not must_keep or idx not in must_keep):
            continue
        tl = raw.lower()
        sc = 0
        for pat, wt in patterns:
            if re.search(pat, tl):
                sc += wt
        for pat, pen in penalties:
            if re.search(pat, tl):
                sc += pen
        if sc > 0:
            scored.append((sc, idx))

    chosen = set(i for i in (must_keep or []) if 0 <= i < n)
    used = sum(len(_clean(raw_pages[i])) + 22 for i in chosen)

    for _sc, idx in sorted(scored, key=lambda x: (-x[0], x[1])):
        if idx in chosen:
            continue
        cl = len(_clean(raw_pages[idx])) + 22
        if used + cl > max_chars:
            continue
        chosen.add(idx)
        used += cl

    parts = []
    for idx in sorted(chosen):
        parts.append(f"\n--- [PAGE {idx + 1}] ---\n{_clean(raw_pages[idx])}")
    return "\n".join(parts)


COMMON_PENALTIES: list[tuple[str, int]] = [
    (r"main provisions of (?:the )?articles of association", -40),
    (r"general information document|asba|upi mechanism|bid-cum-application|revision form", -40),
    (r"offer procedure|terms of the offer|restrictions on foreign ownership", -30),
    (r"definitions and abbreviations|conventional and general terms", -28),
    (r"material contracts and documents for inspection|declaration by", -30),
    (r"government and other approvals|key regulations and policies", -15),
    (r"table of contents", -8),
]


def _guess_company(cover_text: str) -> str:
    m = re.search(r"([A-Z][A-Za-z0-9 &.,()'-]{2,55}\s+LIMITED)", cover_text)
    if not m:
        return ""
    return " ".join(m.group(1).split()).title().replace(" Limited", " Limited")


def _guess_peers(raw_pages: list[str]) -> str:
    blobs = []
    for txt in raw_pages:
        tl = txt.lower()
        if "listed industry peers" in tl or "comparison with listed" in tl or "peer group" in tl:
            blobs.append(txt[:2500])
            if len(blobs) >= 4:
                break
    names: list[str] = []
    for m in re.findall(r"([A-Z][A-Za-z0-9& .'-]{2,40}\s+Limited)", "\n".join(blobs)):
        nm = " ".join(m.split())
        if nm not in names and 8 < len(nm) < 48:
            names.append(nm)
    return ", ".join(names[:8])


def extract_drhp_packets(pdf_path: str) -> DRHPPackets:
    doc = pymupdf.open(pdf_path)
    total_pages = len(doc)
    raw_pages = [page.get_text("text") or "" for page in doc]
    doc.close()

    total_chars = sum(len(t) for t in raw_pages)
    avg_chars = (total_chars / total_pages) if total_pages else 0.0
    if avg_chars < 150.0:
        return DRHPPackets(total_pages, avg_chars, True, "", "", "", "", "", "", "")

    company_hint = _guess_company("\n".join(raw_pages[:4]))
    peer_hint = _guess_peers(raw_pages)

    # Packet A1: Snapshot + Business + Revenue Mix + Capacity + Objects + Promoters (NO Industry clutter!)
    biz_patterns = [
        (r"red herring prospectus|draft red herring prospectus|bid/offer|book built|offer structure", 25),
        (r"objects of the (?:offer|issue)|net proceeds|fresh issue.*offer for sale|equity shares.*aggregating", 26),
        (r"installed capacity|capacity utilisation|utilization|mtpa|kmpa|tpd|metric ton|order book|production capacity", 32),
        (r"top (?:1|5|10|five|ten) customer|top (?:1|5|10|five|ten) supplier|repeat customer|customer concentration|supplier concentration", 30),
        (r"export|domestic|geograph|country[- ]wise|state[- ]wise|revenue breakup|product[- ]wise|revenue mix", 24),
        (r"our business|segment|product portfolio|milling|manufacturing|by-?product|basmati|non-?basmati|formulation|api\b", 18),
        (r"our promoters|shareholding pattern|selling shareholder|waca|weighted average cost|pre-?offer.*post-?offer", 22),
        (r"registrar to the offer|credit rating|monitoring agency|statutory auditor|cin\s*:|isin\s*:", 24),
        (r"repayment|pre-?payment|working capital requirement|term loan|rate of interest|sanctioned amount", 18),
    ]
    packet_biz = _pick_pages(raw_pages, biz_patterns, COMMON_PENALTIES, must_keep=list(range(min(8, total_pages))), max_chars=82_000)

    # Packet A2: Dedicated Industry Overview + TAM/CAGR + Growth Drivers + Seasonality + Credit Rating!
    ind_patterns = [
        (r"industry overview|market size|total addressable market|\btam\b|global.*market|indian.*market", 34),
        (r"\bcagr\b|forecast|projected|expected to grow|usd\s+\d|billion|crore.*by\s+fy\s?20", 30),
        (r"careedge|care analytics|frost & sullivan|crisil|technopak|dun & bradstreet|icra analytics|redseer", 28),
        (r"growth driver|key driver|government initiative|pli\b|policy support|tailwind|demand driver|seasonality", 22),
        (r"credit rating|crisil\s+bbb|care\s+bbb|icra\s+bbb|crisil\s+a|care\s+a|acuite|brickwork", 32),
    ]
    packet_ind = _pick_pages(raw_pages, ind_patterns, COMMON_PENALTIES, must_keep=None, max_chars=48_000)

    # Packet B: Financials (P&L, BS, CF) + KPIs + Listed Peers + Indebtedness + Bank Stock Diffs
    fin_patterns = [
        (r"restated (?:consolidated |standalone )?(?:summary )?statement of (?:profit and loss|assets and liabilities|cash flows)", 35),
        (r"summary (?:statement )?of (?:assets and liabilities|profit and loss|cash flows)|summary financial information", 30),
        (r"basis for (?:the )?(?:offer|issue) price|key performance indicator|\bkpi\b", 28),
        (r"comparison with listed|listed (?:industry )?peers|peer group|face value.*closing price.*p/e", 28),
        (r"trade receivables|trade payables|inventories|cash and cash equivalents|other bank balances|borrowings|total equity|net worth", 20),
        (r"cash flow from operating activities|purchase of property|capital expenditure|net cash generated|investing activities", 22),
        (r"financial indebtedness|capitalisation statement|secured.*unsecured.*borrowings|sanctioned amount", 24),
        (r"emphasis of matter|stock statement|quarterly return|discrepanc|letter of credit|lc acceptance|borrowings.*rate", 22),
        (r"revenue from operations|cost of materials|finance costs|depreciation|ebitda|profit before tax|profit after tax|earnings per share", 18),
        (r"repayment.*borrowings|pre-?payment.*loan|sanctioned|interest rate", 18),
    ]
    packet_fin = _pick_pages(raw_pages, fin_patterns, COMMON_PENALTIES, must_keep=None, max_chars=125_000)

    # Packet C: Risk Factors + Litigation + Contingent Liabilities + RPT
    risk_patterns = [
        (r"contingent liabilities|capital commitment|bank guarantee|letter of credit|claims against the company", 30),
        (r"outstanding litigation|criminal proceeding|direct tax|indirect tax|sebi.*action|show cause|customs|dri|summons|enforcement", 26),
        (r"related party transaction|ind as 24|remuneration.*relatives|unsecured loan.*director|conflict of interest|non-?compete", 24),
        (r"internal risk factor|risk factor\s+\d+|material adverse effect|concentration risk|working capital intensive", 20),
        (r"emphasis of matter|statutory dues|delayed payment|gst|epf|roc filing|fire noc|trademark|expired lease|bad debt|write-?off", 24),
        (r"emphasis|disclaimer|qualified opinion|audit report|struck off|wilful defaulter|pledge|personal guarantee", 22),
        (r"our business|competitive strength|our strength|key strength|entry barrier|pre-?qualification", 16),
    ]
    packet_risk = _pick_pages(raw_pages, risk_patterns, COMMON_PENALTIES, must_keep=None, max_chars=85_000)

    # Packet D: BRLM Track Record ("Price Information of Past Issues" — sits in last 140 pages!)
    brlm_patterns = [
        (r"price information of past issues", 45),
        (r"summary statement of disclosure", 40),
        (r"track record.*(?:past issues|lead manager|book running)|listing price|opening price.*issue price", 35),
        (r"30th calendar day|90th calendar day|180th calendar day|change in closing price", 38),
        (r"offer size.*issue price.*listing date|nifty|sensex.*benchmark", 25),
        (r"book running lead manager|brlm.*past", 15),
    ]
    brlm_start = max(0, total_pages - 150)
    packet_brlm = _pick_pages(raw_pages, brlm_patterns, COMMON_PENALTIES, must_keep=None, page_range=(brlm_start, total_pages), max_chars=55_000)
    # Fallback scan whole doc if not found in last 150 pages
    if len(packet_brlm) < 1500:
        packet_brlm = _pick_pages(raw_pages, brlm_patterns, COMMON_PENALTIES, must_keep=None, max_chars=55_000)

    return DRHPPackets(
        total_pages=total_pages,
        avg_chars_per_page=avg_chars,
        is_scanned=False,
        company_hint=company_hint,
        peer_hint=peer_hint,
        packet_biz=packet_biz,
        packet_ind=packet_ind,
        packet_fin=packet_fin,
        packet_risk=packet_risk,
        packet_brlm=packet_brlm,
    )
