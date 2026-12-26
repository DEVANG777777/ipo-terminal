"""TOC-Aware Full-Section DRHP/RHP Extractor with Native PyMuPDF Table Parsing!
Upgrades extraction far beyond keyword sampling:
  • Reads built-in PDF bookmarks (doc.get_toc()) AND printed Table of Contents pages (p.1–12).
  • Extracts real Markdown pipe-tables via page.find_tables() so financial years & columns NEVER mix!
  • NO 5,500-character page truncation in Deep mode — keeps complete tables & notes intact!
  • Supports both:
      - 'fast' mode: crisp single packets enriched with real Markdown tables (~45–60s).
      - 'deep' mode: chunked full sections (Business, Industry, Restated Financials, Basis/Peers,
        Indebtedness, Risk Factors, Litigation, RPT, BRLM Past Issues) for 2-step forensic auditing!
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import pymupdf


@dataclass
class SectionChunk:
    section: str
    start_page: int
    end_page: int
    text: str


@dataclass
class DeepDRHPPackets:
    total_pages: int
    avg_chars_per_page: float
    is_scanned: bool
    company_hint: str
    peer_hint: str
    toc_map: dict[str, tuple[int, int]] = field(default_factory=dict)
    table_pages_parsed: int = 0
    # Combined high-signal packets (with real Markdown tables, zero truncation on key pages!)
    packet_biz: str = ""
    packet_ind: str = ""
    packet_fin: str = ""
    packet_risk: str = ""
    packet_brlm: str = ""
    # Deep mode extra chunks (for full multi-chunk forensic second pass!)
    forensic_dossier: str = ""
    chunks: list[SectionChunk] = field(default_factory=list)


SECTION_KEYS: list[tuple[str, list[str]]] = [
    ("objects", ["objects of the offer", "objects of the issue"]),
    ("basis_for_price", ["basis for offer price", "basis for the offer price", "basis for issue price"]),
    ("industry", ["industry overview"]),
    ("business", ["our business"]),
    ("capital_structure", ["capital structure"]),
    ("management", ["our management", "our promoters"]),
    ("financials", ["restated financial", "financial information", "summary financial information"]),
    ("indebtedness", ["financial indebtedness", "indebtedness"]),
    ("mda", ["management’s discussion", "management's discussion", "md&a"]),
    ("litigation", ["outstanding litigation", "material developments"]),
    ("risk_factors", ["risk factors"]),
    ("other_regulatory", ["other regulatory", "statutory disclosures", "price information of past issues"]),
]


def _classify_heading(title: str) -> str | None:
    tl = re.sub(r"\s+", " ", (title or "").lower()).strip()
    for key, pats in SECTION_KEYS:
        if any(p in tl for p in pats):
            return key
    return None


def _calibrate_printed_toc_offset(raw_pages: list[str], entries: list[tuple[int, str]]) -> int:
    """Calibrates printed-page -> 0-indexed PDF-page offset by matching major section headings
    inside the actual body (after cover/TOC pages), taking the median delta.
    Fixes the bug where cover/roman pages shift printed TOC numbers by ~6-15 pages!
    """
    n = len(raw_pages)
    if not entries or n < 15:
        return 0
    heading_pats = {
        "risk_factors": r"^\s*(?:section\s+[ivx]+\s*[-–:]?\s*)?risk\s+factors\b",
        "objects": r"objects\s+of\s+the\s+(?:offer|issue)",
        "basis_for_price": r"basis\s+for\s+(?:the\s+)?(?:offer|issue)\s+price",
        "industry": r"^\s*industry\s+overview\b",
        "business": r"^\s*our\s+business\b",
        "financials": r"restated\s+(?:consolidated\s+|standalone\s+)?(?:summary\s+)?statement\s+of\s+(?:assets|profit)",
        "indebtedness": r"financial\s+indebtedness",
        "litigation": r"outstanding\s+litigation",
    }
    deltas: list[int] = []
    for printed_pg, key in entries:
        pat = heading_pats.get(key)
        if not pat:
            continue
        rx = re.compile(pat, re.I | re.M)
        # Search realistic window around printed_pg (cover/roman offset is normally 0..+25 pages)
        lo = max(8, printed_pg - 5)
        hi = min(n, printed_pg + 30)
        for idx in range(lo, hi):
            head = raw_pages[idx][:900]
            if "table of contents" in head.lower() or "........" in head:
                continue
            if rx.search(head):
                d = (idx + 1) - printed_pg  # PDF 1-indexed page minus printed page
                if 0 <= d <= 25:
                    deltas.append(d)
                break
    if not deltas:
        return 0
    deltas.sort()
    return deltas[len(deltas) // 2]


def _parse_toc_from_doc(doc: pymupdf.Document, raw_pages: list[str]) -> dict[str, tuple[int, int]]:
    """Extracts 0-indexed (start_page, end_page) section map from PDF bookmarks and calibrated printed TOC."""
    n = len(raw_pages)
    found: list[tuple[int, str]] = []

    # 1. Built-in PDF outline/bookmarks (most accurate when available!)
    try:
        for lvl, title, page_1idx in doc.get_toc(simple=True):
            if lvl > 2 or page_1idx < 1 or page_1idx > n:
                continue
            key = _classify_heading(title)
            if key and not any(k == key for _, k in found):
                found.append((page_1idx - 1, key))
    except Exception:
        pass

    # 2. Fallback: scan printed Table of Contents pages (first 12 pages) WITH heading offset calibration!
    if len(found) < 4:
        toc_blob = ""
        for idx in range(min(12, n)):
            txt = raw_pages[idx]
            if re.search(r"table\s+of\s+contents|\bcontents\b", txt, flags=re.I):
                toc_blob += "\n" + txt
        # Collapse wrapped TOC entries (e.g. Anjali puts "RISK FACTORS\n...\n22" across lines!)
        toc_norm = re.sub(r"\.{2,}", " \t ", toc_blob)
        toc_norm = re.sub(r"\s*\n+\s*\t\s*", " \t ", toc_norm)
        toc_norm = re.sub(r"\t\s*\n+\s*(?=\d{1,3}\b)", " ", toc_norm)
        toc_norm = re.sub(r"\n\s*([–\-:])\s*\n", r" \1 ", toc_norm)
        toc_norm = re.sub(r"\s*\t\s*", " ", toc_norm)
        # Also join "TITLE" line followed immediately by a lone page number line
        toc_lines = [ln.strip() for ln in toc_norm.splitlines() if ln.strip()]
        merged_lines: list[str] = []
        i = 0
        while i < len(toc_lines):
            ln = toc_lines[i]
            if i + 1 < len(toc_lines) and re.fullmatch(r"\d{1,3}", toc_lines[i + 1]) and not re.search(r"\d{1,3}$", ln):
                merged_lines.append(f"{ln} {toc_lines[i + 1]}")
                i += 2
            else:
                merged_lines.append(ln)
                i += 1
        printed_entries: list[tuple[int, str]] = []
        for clean in merged_lines:
            clean = re.sub(r"\s+", " ", clean).strip()
            m = re.search(r"^(.{5,85}?)\s+(\d{1,3})$", clean)
            if not m:
                continue
            key = _classify_heading(m.group(1))
            printed_pg = int(m.group(2))
            if key and 1 <= printed_pg <= n and not any(k == key for _, k in printed_entries):
                printed_entries.append((printed_pg, key))
        offset = _calibrate_printed_toc_offset(raw_pages, printed_entries)
        for printed_pg, key in printed_entries:
            if not any(k == key for _, k in found):
                found.append((min(n - 1, max(0, printed_pg + offset - 1)), key))

    found.sort(key=lambda x: x[0])
    toc_map: dict[str, tuple[int, int]] = {}
    for i, (st, key) in enumerate(found):
        en = found[i + 1][0] if i + 1 < len(found) else n
        toc_map[key] = (st, max(st + 1, min(en, st + 140)))
    return toc_map


def _table_to_markdown(tbl_rows: list[list[Any]]) -> str:
    """Converts PyMuPDF extracted table rows into compact, unambiguous Markdown pipe-tables."""
    cleaned_rows: list[list[str]] = []
    for row in tbl_rows:
        if not row:
            continue
        cells = [re.sub(r"\s+", " ", str(c or "")).strip().replace("|", "/") for c in row]
        if not any(cells):
            continue
        cleaned_rows.append(cells)
    if len(cleaned_rows) < 2:
        return ""
    max_cols = max(len(r) for r in cleaned_rows)
    if max_cols < 2 or max_cols > 16:
        return ""
    lines = []
    for idx, r in enumerate(cleaned_rows):
        padded = r + [""] * (max_cols - len(r))
        lines.append("| " + " | ".join(padded) + " |")
        if idx == 0:
            lines.append("| " + " | ".join(["---"] * max_cols) + " |")
    return "\n".join(lines)


def _extract_page_with_tables(page: pymupdf.Page, raw_text: str, use_tables: bool = True, max_chars: int | None = None) -> tuple[str, int]:
    """Extracts page text + native Markdown pipe-tables (guards against dense vector graphics crashes!)."""
    tbl_md_blocks: list[str] = []
    if use_tables:
        try:
            draw_count = len(page.get_drawings())
            # Real financial tables have modest vector strokes (2..1100); dense charts/illustrations (>1100) can hang/crash MuPDF!
            if 2 <= draw_count <= 1100:
                tf = page.find_tables()
                for t in (tf.tables if tf else [])[:4]:
                    md = _table_to_markdown(t.extract())
                    if md and len(md) > 60:
                        tbl_md_blocks.append(md)
        except Exception:
            pass
    cleaned_text = re.sub(r"[ \t]{2,}", " ", "\n".join(ln.strip() for ln in raw_text.splitlines() if ln.strip()))
    if tbl_md_blocks:
        combined = cleaned_text + "\n\n[EXTRACTED TABLES — EXACT COLUMNS]\n" + "\n\n".join(tbl_md_blocks)
    else:
        combined = cleaned_text
    if max_chars is not None:
        combined = combined[:max_chars]
    return combined, len(tbl_md_blocks)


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
            blobs.append(txt[:3000])
            if len(blobs) >= 5:
                break
    names: list[str] = []
    for m in re.findall(r"([A-Z][A-Za-z0-9& .'-]{2,40}\s+Limited)", "\n".join(blobs)):
        nm = " ".join(m.split())
        if nm not in names and 8 < len(nm) < 48:
            names.append(nm)
    return ", ".join(names[:8])


COMMON_PENALTIES: list[tuple[str, int]] = [
    (r"main provisions of (?:the )?articles of association", -40),
    (r"general information document|asba|upi mechanism|bid-cum-application|revision form", -40),
    (r"offer procedure|terms of the offer|restrictions on foreign ownership", -30),
    (r"definitions and abbreviations|conventional and general terms", -28),
    (r"material contracts and documents for inspection|declaration by", -30),
    (r"government and other approvals|key regulations and policies", -15),
    (r"table of contents", -8),
]


def _pick_pages_with_tables(
    doc: pymupdf.Document,
    raw_pages: list[str],
    patterns: list[tuple[str, int]],
    must_keep: list[int] | None,
    page_range: tuple[int, int] | None,
    max_chars: int,
    table_pattern: str | None = None,
    per_page_cap: int | None = None,
) -> tuple[str, int, list[int]]:
    n = len(raw_pages)
    start_i, end_i = page_range if page_range else (0, n)
    start_i, end_i = max(0, start_i), min(n, end_i)

    scored: list[tuple[int, int]] = []
    for idx in range(start_i, end_i):
        raw = raw_pages[idx]
        if len(raw.strip()) < 140 and (not must_keep or idx not in must_keep):
            continue
        tl = raw.lower()
        sc = sum(wt for pat, wt in patterns if re.search(pat, tl))
        sc += sum(pen for pat, pen in COMMON_PENALTIES if re.search(pat, tl))
        if sc > 0:
            scored.append((sc, idx))

    chosen = set(i for i in (must_keep or []) if 0 <= i < n)
    # Build table-enriched text only for chosen pages (fast!)
    tbl_rx = re.compile(table_pattern, re.I) if table_pattern else None
    rendered_cache: dict[int, tuple[str, int]] = {}
    tbl_count_total = 0
    tbl_pages_attempted = 0
    max_tbl_pages = 10

    def get_page_str(i: int) -> str:
        nonlocal tbl_count_total, tbl_pages_attempted
        if i not in rendered_cache:
            use_t = bool(tbl_rx and tbl_pages_attempted < max_tbl_pages and tbl_rx.search(raw_pages[i]))
            if use_t:
                tbl_pages_attempted += 1
            txt, tc = _extract_page_with_tables(doc[i], raw_pages[i], use_tables=use_t, max_chars=per_page_cap)
            tbl_count_total += tc
            rendered_cache[i] = (txt, tc)
        return rendered_cache[i][0]

    used = sum(len(get_page_str(i)) + 24 for i in chosen)
    for _, idx in sorted(scored, key=lambda x: (-x[0], x[1])):
        if idx in chosen:
            continue
        pstr = get_page_str(idx)
        if used + len(pstr) + 24 > max_chars:
            continue
        chosen.add(idx)
        used += len(pstr) + 24

    sorted_pages = sorted(chosen)
    out = "\n".join(f"\n--- [PAGE {i + 1}] ---\n{get_page_str(i)}" for i in sorted_pages)
    return out, tbl_count_total, sorted_pages


def extract_drhp_packets_v2(pdf_path: str, mode: str = "fast") -> DeepDRHPPackets:
    """mode='fast': crisp single packets + real find_tables() Markdown on financial/peer/BRLM pages.
       mode='deep': TOC-guided section ranges, NO 5,500-char page cut, higher budgets + Forensic dossier!
    """
    is_deep = (mode or "fast").lower() == "deep"
    doc = pymupdf.open(pdf_path)
    total_pages = len(doc)
    raw_pages = [page.get_text("text") or "" for page in doc]

    total_chars = sum(len(t) for t in raw_pages)
    avg_chars = (total_chars / total_pages) if total_pages else 0.0
    if avg_chars < 150.0:
        doc.close()
        return DeepDRHPPackets(total_pages, avg_chars, True, "", "")

    company_hint = _guess_company("\n".join(raw_pages[:4]))
    peer_hint = _guess_peers(raw_pages)
    toc_map = _parse_toc_from_doc(doc, raw_pages)

    # Budgets scale cleanly between Fast and Deep mode (NO per-page 5,500 cut in Deep mode!)
    cap_per_page = None if is_deep else 9_000
    biz_budget = 140_000 if is_deep else 85_000
    ind_budget = 75_000 if is_deep else 50_000
    fin_budget = 210_000 if is_deep else 135_000
    risk_budget = 135_000 if is_deep else 90_000
    brlm_budget = 85_000 if is_deep else 58_000

    # Boost pages inside TOC-detected ranges
    def toc_range(key: str, fallback: tuple[int, int] | None = None) -> tuple[int, int] | None:
        return toc_map.get(key) or fallback

    biz_patterns = [
        (r"red herring prospectus|draft red herring prospectus|bid/offer|book built|offer structure", 25),
        (r"objects of the (?:offer|issue)|net proceeds|fresh issue.*offer for sale|equity shares.*aggregating", 28),
        (r"installed capacity|capacity utilisation|utilization|mtpa|kmpa|tpd|metric ton|order book|production capacity", 34),
        (r"top (?:1|5|10|five|ten) customer|top (?:1|5|10|five|ten) supplier|repeat customer|customer concentration|supplier concentration", 32),
        (r"export|domestic|geograph|country[- ]wise|state[- ]wise|revenue breakup|product[- ]wise|revenue mix", 26),
        (r"our business|segment|product portfolio|milling|manufacturing|by-?product|basmati|non-?basmati|formulation|api\b", 18),
        (r"our promoters|shareholding pattern|selling shareholder|waca|weighted average cost|pre-?offer.*post-?offer", 24),
        (r"registrar to the offer|credit rating|monitoring agency|statutory auditor|cin\s*:|isin\s*:", 24),
        (r"repayment|pre-?payment|working capital requirement|term loan|rate of interest|sanctioned amount", 20),
    ]
    ind_patterns = [
        (r"industry overview|market size|total addressable market|\btam\b|global.*market|indian.*market", 34),
        (r"\bcagr\b|forecast|projected|expected to grow|usd\s+\d|billion|crore.*by\s+fy\s?20", 30),
        (r"careedge|care analytics|frost & sullivan|crisil|technopak|dun & bradstreet|icra analytics|redseer", 28),
        (r"growth driver|key driver|government initiative|pli\b|policy support|tailwind|demand driver|seasonality", 22),
        (r"credit rating|crisil\s+bbb|care\s+bbb|icra\s+bbb|crisil\s+a|care\s+a|acuite|brickwork", 32),
    ]
    fin_patterns = [
        (r"restated (?:consolidated |standalone )?(?:summary )?statement of (?:profit and loss|assets and liabilities|cash flows)", 42),
        (r"summary (?:statement )?of (?:assets and liabilities|profit and loss|cash flows)|summary financial information", 34),
        (r"basis for (?:the )?(?:offer|issue) price|key performance indicator|\bkpi\b", 30),
        (r"comparison with listed|listed (?:industry )?peers|peer group|face value.*closing price.*p/e", 30),
        (r"trade receivables|trade payables|inventories|cash and cash equivalents|other bank balances|borrowings|total equity|net worth", 22),
        (r"cash flow from operating activities|purchase of property|capital expenditure|net cash generated|investing activities", 24),
        (r"financial indebtedness|capitalisation statement|secured.*unsecured.*borrowings|sanctioned amount", 24),
        (r"emphasis of matter|stock statement|quarterly return|discrepanc|letter of credit|lc acceptance|borrowings.*rate", 24),
        (r"revenue from operations|cost of materials|finance costs|depreciation|ebitda|profit before tax|profit after tax|earnings per share", 20),
        (r"repayment.*borrowings|pre-?payment.*loan|sanctioned|interest rate", 18),
    ]
    risk_patterns = [
        (r"contingent liabilities|capital commitment|bank guarantee|letter of credit|claims against the company", 30),
        (r"outstanding litigation|criminal proceeding|direct tax|indirect tax|sebi.*action|show cause|customs|dri|summons|enforcement", 28),
        (r"related party transaction|ind as 24|remuneration.*relatives|unsecured loan.*director|conflict of interest|non-?compete", 26),
        (r"internal risk factor|risk factor\s+\d+|material adverse effect|concentration risk|working capital intensive", 20),
        (r"emphasis of matter|statutory dues|delayed payment|gst|epf|roc filing|fire noc|trademark|expired lease|bad debt|write-?off", 26),
        (r"emphasis|disclaimer|qualified opinion|audit report|struck off|wilful defaulter|pledge|personal guarantee", 24),
        (r"our business|competitive strength|our strength|key strength|entry barrier|pre-?qualification", 16),
    ]
    brlm_patterns = [
        (r"price information of past issues", 48),
        (r"summary statement of disclosure", 42),
        (r"track record.*(?:past issues|lead manager|book running)|listing price|opening price.*issue price", 35),
        (r"30th calendar day|90th calendar day|180th calendar day|change in closing price", 40),
        (r"offer size.*issue price.*listing date|nifty|sensex.*benchmark", 25),
    ]

    # Parse native Markdown tables specifically on high-value numerical pages (fast & super accurate!)
    tbl_biz_rx = r"objects of the|installed capacity|capacity utili|shareholding pattern|top\s+(?:5|10|five|ten)"
    tbl_fin_rx = r"restated.*statement of|summary statement of|basis for.*price|comparison with listed|peer group|indebtedness|repayment.*loan"
    tbl_brlm_rx = r"price information of past issues|summary statement of disclosure|30th calendar day"

    # Must-keep TOC financial summary pages so Restated P&L / BS / CF are ALWAYS included!
    fin_must = []
    if "financials" in toc_map:
        st = toc_map["financials"][0]
        fin_must.extend(range(st, min(total_pages, st + 6)))

    biz_must = list(range(min(8, total_pages)))
    if "objects" in toc_map:
        biz_must.extend(range(toc_map["objects"][0], min(total_pages, toc_map["objects"][0] + 3)))

    p_biz, tc1, pg_biz = _pick_pages_with_tables(doc, raw_pages, biz_patterns, biz_must, None, biz_budget, tbl_biz_rx, cap_per_page)
    p_ind, tc2, pg_ind = _pick_pages_with_tables(doc, raw_pages, ind_patterns, None, toc_range("industry"), ind_budget, r"market size|cagr|forecast", cap_per_page)
    p_fin, tc3, pg_fin = _pick_pages_with_tables(doc, raw_pages, fin_patterns, fin_must, None, fin_budget, tbl_fin_rx, cap_per_page)
    p_risk, tc4, pg_risk = _pick_pages_with_tables(doc, raw_pages, risk_patterns, None, None, risk_budget, r"contingent liabilities|related party|ind as 24", cap_per_page)
    p_brlm, tc5, pg_brlm = _pick_pages_with_tables(
        doc, raw_pages, brlm_patterns, None,
        (max(0, total_pages - 160), total_pages), brlm_budget, tbl_brlm_rx, cap_per_page,
    )
    if len(p_brlm) < 1500:
        p_brlm, tc5_b, pg_brlm = _pick_pages_with_tables(doc, raw_pages, brlm_patterns, None, None, brlm_budget, tbl_brlm_rx, cap_per_page)
        tc5 += tc5_b

    # Build targeted Deep Forensic Dossier (Step 2 of 2-step forensic pass in Deep mode!)
    forensic_dossier = ""
    if is_deep:
        f_pats = [
            (r"related party|ind as 24|unsecured loan.*director|remuneration", 35),
            (r"emphasis of matter|stock statement|quarterly return|discrepanc|caro\b|internal control", 40),
            (r"window dressing|revenue recognition|exceptional item|other income|forex|ppe sale|bad debt", 30),
            (r"contingent liabilit|show cause|dri|customs|tax demand|criminal|sebi", 28),
            (r"cash flow from operating|working capital|trade receivables.*ageing|180 days|3 years", 32),
        ]
        forensic_dossier, _, _ = _pick_pages_with_tables(doc, raw_pages, f_pats, None, None, 110_000, r"related party|stock statement|ageing|contingent", None)

    chunks = [
        SectionChunk("business", min(pg_biz) + 1 if pg_biz else 1, max(pg_biz) + 1 if pg_biz else 1, p_biz),
        SectionChunk("industry", min(pg_ind) + 1 if pg_ind else 1, max(pg_ind) + 1 if pg_ind else 1, p_ind),
        SectionChunk("financials", min(pg_fin) + 1 if pg_fin else 1, max(pg_fin) + 1 if pg_fin else 1, p_fin),
        SectionChunk("risks", min(pg_risk) + 1 if pg_risk else 1, max(pg_risk) + 1 if pg_risk else 1, p_risk),
        SectionChunk("brlm", min(pg_brlm) + 1 if pg_brlm else 1, max(pg_brlm) + 1 if pg_brlm else 1, p_brlm),
    ]

    doc.close()
    return DeepDRHPPackets(
        total_pages=total_pages,
        avg_chars_per_page=avg_chars,
        is_scanned=False,
        company_hint=company_hint,
        peer_hint=peer_hint,
        toc_map=toc_map,
        table_pages_parsed=tc1 + tc2 + tc3 + tc4 + tc5,
        packet_biz=p_biz,
        packet_ind=p_ind,
        packet_fin=p_fin,
        packet_risk=p_risk,
        packet_brlm=p_brlm,
        forensic_dossier=forensic_dossier,
        chunks=chunks,
    )
