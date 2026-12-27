"""Column-Aware, Row-Aware, Sign-Aware Evidence & Provenance Verification Engine.
Checks extracted key numbers & IDs against the EXACT matching semantic row AND exact
matching fiscal-period column (e.g. FY26 vs FY25) on the cited DRHP/RHP PDF page(s).

Hardened guarantees:
  • Column-aware: FY25's '180.00' NEVER verifies as FY26 revenue when header is 'FY26 | FY25'!
  • Unknown column = unverified: if the period column cannot be determined unambiguously, returns unverified.
  • Sign-aware: Loss '(25.00)' or '-25.00' NEVER verifies as profit '+25.00'!
  • Row-aware: 'Revenue 250.00' NEVER verifies as 'Total Assets 250.00'!
  • Tight tolerance & Note-number filtering: 'Note 1.' NEVER verifies as 'EBITDA 1.4'!
  • Honest when PDF is missing: marks source='no_pdf', verified=False!
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .units import normalize_unit, to_crores

FIELD_ROW_PATTERNS: dict[str, tuple[re.Pattern[str], re.Pattern[str] | None]] = {
    "revenue_cr": (
        re.compile(r"\brevenue\s+from\s+operations\b|\btotal\s+revenue\b|^\s*(?:i\.?\s*)?revenue\b", re.I),
        re.compile(r"\bother\s+income\b|\bother\s+operating\b|\bcost\s+of\b", re.I),
    ),
    "ebitda_cr": (
        re.compile(r"\bebitda\b|\boperating\s+profit\b", re.I),
        re.compile(r"\bebitda\s+margin\b|\bopm\b", re.I),
    ),
    "pat_cr": (
        re.compile(
            r"\bprofit\s*/?\s*\(?\s*loss\s*\)?\s+(?:after\s+tax|for\s+the\s+(?:period|year))\b"
            r"|\bprofit\s+(?:after\s+tax|for\s+the\s+(?:period|year))\b"
            r"|\bloss\s+(?:after\s+tax|for\s+the\s+(?:period|year))\b"
            r"|\brestated\s+profit\s+for\b"
            r"|\bpat\b",
            re.I,
        ),
        re.compile(r"\bother\s+comprehensive\b|\battributable\s+to\b|\bbefore\s+tax\b|\bmargin\b|\bper\s+share\b", re.I),
    ),
    "net_worth_cr": (
        re.compile(r"\btotal\s+equity\b|\bnet\s+worth\b|\bequity\s+attributable\b", re.I),
        re.compile(r"\btotal\s+equity\s+and\s+liabilities\b|\bshare\s+capital\b|\bper\s+share\b|\breturn\s+on\b", re.I),
    ),
    "total_debt_cr": (
        re.compile(r"\btotal\s+borrowings\b|\bborrowings\b|\btotal\s+debt\b", re.I),
        re.compile(r"\bdebt\s*/\s*equity\b|\bdebt\s+to\s+equity\b|\brepayment\b", re.I),
    ),
    "total_assets_cr": (
        re.compile(r"^\s*(?:[ivx\d]+\.?\s*)?total\s+assets\b|\btotal\s+assets\s*(?:[:₹(]|\d|$)", re.I),
        re.compile(r"\bnon[-\s]?current\s+assets\b|\bcurrent\s+assets\b|\btotal\s+equity\b", re.I),
    ),
}

_NOISE_RE = re.compile(
    r"\b(?:note|notes|annexure|schedule|section|ind\s*as|as\s+on|page|p\.)\s*[ivx\d]+(?:\.\d+)?\.?",
    re.I,
)
_SIGNED_NUM_RE = re.compile(
    r"(?P<paren>\(\s*(?:₹|rs\.?)?\s*\d[\d,]*(?:\.\d+)?\s*\))"
    r"|(?P<signed>[-\u2212\u2013]\s*(?:₹|rs\.?)?\s*\d[\d,]*(?:\.\d+)?)"
    r"|(?P<unsigned>\d[\d,]*(?:\.\d+)?)",
    re.I,
)
_HEADER_PERIOD_RE = re.compile(
    r"(?:(?:six|three|nine)\s+month[^,]{0,25}(?:sep|september|jun|june|dec|december)\s+\d{1,2},?\s*\d{4})"
    r"|(?:(?:h[12]|q[1-4])\s*'?\s*fy\s*'?\s*\d{2,4})"
    r"|(?:(?:fy|fiscal)\s*'?\s*\d{2,4}(?:\s*[-/]\s*\d{2,4})?)"
    r"|(?:march\s+31,?\s*\d{4})"
    r"|(?:(?:sep|september|jun|june|dec|december)\s+\d{1,2},?\s*\d{4})",
    re.I,
)


def _period_signature(label: str) -> tuple[bool, str | None]:
    """Returns (is_stub, ending_4digit_year) for labels like 'FY26', 'Fiscal 2026', 'March 31, 2026', 'H1 FY27'."""
    tl = re.sub(r"\s+", " ", (label or "").lower()).strip()
    is_stub = bool(re.search(r"\b(?:h[12]|q[1-4]|six\s+month|three\s+month|nine\s+month|sep|september|jun|june|dec|december)\b", tl))
    # Handle "2025-26" -> ending year "2026"
    m_rng = re.search(r"20(\d{2})\s*[-/]\s*(\d{2,4})", tl)
    if m_rng:
        end_part = m_rng.group(2)
        yr = end_part if len(end_part) == 4 else f"20{end_part}"
        return (is_stub, yr)
    m4 = re.search(r"\b(20\d{2})\b", tl)
    if m4:
        return (is_stub, m4.group(1))
    m2 = re.search(r"(?:fy|fiscal)\s*'?\s*(\d{2})\b", tl)
    if m2:
        return (is_stub, f"20{m2.group(1)}")
    return (is_stub, None)


def _header_matches_period(header_cell: str, period_label: str) -> bool:
    h_stub, h_yr = _period_signature(header_cell)
    p_stub, p_yr = _period_signature(period_label)
    if not h_yr or not p_yr or h_yr != p_yr:
        return False
    if h_stub != p_stub:
        return False
    # If stub, also ensure quarter/half token aligns when both specify one
    if p_stub:
        hl, pl = header_cell.lower(), period_label.lower()
        for grp in (("h1", "sep", "six month"), ("q1", "jun", "three month"), ("9m", "dec", "nine month")):
            if any(t in pl for t in grp) and not any(t in hl for t in grp):
                return False
    return True


def _parse_page_numbers(ref: str | None, total_pages: int) -> list[int]:
    if not ref:
        return []
    nums: list[int] = []
    for m in re.finditer(r"(\d{1,4})(?:\s*[-–]\s*(\d{1,4}))?", str(ref)):
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        for p in range(max(1, min(a, b)), min(total_pages, max(a, b)) + 1):
            if p not in nums:
                nums.append(p)
    return nums[:12]


def _extract_signed_numbers(text: str) -> list[float]:
    cleaned = _NOISE_RE.sub(" ", text or "")
    out: list[float] = []
    for m in _SIGNED_NUM_RE.finditer(cleaned):
        if m.group("paren"):
            digits = re.sub(r"[^0-9.]", "", m.group("paren"))
            if digits:
                try:
                    out.append(-abs(float(digits)))
                except ValueError:
                    pass
        elif m.group("signed"):
            digits = re.sub(r"[^0-9.]", "", m.group("signed"))
            if digits:
                try:
                    out.append(-abs(float(digits)))
                except ValueError:
                    pass
        elif m.group("unsigned"):
            digits = m.group("unsigned").replace(",", "")
            try:
                out.append(float(digits))
            except ValueError:
                pass
    return out


def _is_value_only_line(line: str) -> bool:
    stripped = re.sub(r"[₹$,.\-\u2212\u2013()%\s\d]|rs\.?|inr|cr\.?|lakhs?|mn", "", line or "", flags=re.I)
    return bool(re.search(r"\d", line or "")) and stripped == ""


def _column_numbers_from_tables(tables: list[list[list[Any]]], field_key: str, period_label: str) -> list[float]:
    """Extracts signed numbers strictly from the cell belonging to period_label's column in PyMuPDF tables."""
    inc_re, exc_re = FIELD_ROW_PATTERNS[field_key]
    out: list[float] = []
    for tbl in tables:
        if not tbl or len(tbl) < 2:
            continue
        target_col: int | None = None
        hdr_row_idx = 0
        for r_idx in range(min(3, len(tbl))):
            row = [re.sub(r"\s+", " ", str(c or "")).strip() for c in tbl[r_idx]]
            matches = [c_idx for c_idx, cell in enumerate(row) if _header_matches_period(cell, period_label)]
            if len(matches) == 1:
                target_col = matches[0]
                hdr_row_idx = r_idx
                break
        if target_col is None:
            continue

        borrowing_vals: list[float] = []
        for row_raw in tbl[hdr_row_idx + 1 :]:
            row = [re.sub(r"\s+", " ", str(c or "")).strip() for c in row_raw]
            if target_col >= len(row):
                continue
            label_blob = " ".join(row[: min(2, target_col)])
            if not inc_re.search(label_blob):
                continue
            if exc_re and exc_re.search(label_blob):
                continue
            cell_nums = _extract_signed_numbers(row[target_col])
            if len(cell_nums) == 1:
                val = cell_nums[0]
                out.append(val)
                if field_key == "total_debt_cr":
                    borrowing_vals.append(val)
        if field_key == "total_debt_cr" and len(borrowing_vals) == 2:
            out.append(round(borrowing_vals[0] + borrowing_vals[1], 2))
    return out


def _column_numbers_from_text_lines(page_text: str, field_key: str, period_label: str) -> list[float]:
    """Fallback for borderless text tables: only accepts when header period columns map unambiguously."""
    inc_re, exc_re = FIELD_ROW_PATTERNS[field_key]
    lines = (page_text or "").splitlines()
    # Find unambiguous period header line(s)
    header_cols: list[str] = []
    header_idx = -1
    for i, ln in enumerate(lines):
        found = [m.group(0).strip() for m in _HEADER_PERIOD_RE.finditer(ln)]
        if len(found) >= 1 and any(_period_signature(f)[1] for f in found):
            # Ignore body narrative sentences mentioning dates
            if len(ln) <= 160 and (len(found) >= 2 or re.search(r"\b(?:particulars|fy|fiscal)\b", ln, re.I)):
                header_cols = found
                header_idx = i
                break
    if not header_cols:
        return []
    col_matches = [idx for idx, h in enumerate(header_cols) if _header_matches_period(h, period_label)]
    if len(col_matches) != 1:
        return []
    target_idx = col_matches[0]
    n_cols = len(header_cols)

    out: list[float] = []
    borrowing_vals: list[float] = []
    for i in range(header_idx + 1, len(lines)):
        ln = lines[i]
        if not inc_re.search(ln):
            continue
        if exc_re and exc_re.search(ln):
            continue
        row_nums = _extract_signed_numbers(ln)
        if not row_nums:
            for j in (i + 1, i + 2):
                if j < len(lines) and _is_value_only_line(lines[j]):
                    row_nums.extend(_extract_signed_numbers(lines[j]))
                elif j < len(lines) and lines[j].strip():
                    break
        # Strictly require exact column count alignment so FY25 can NEVER shift into FY26!
        if len(row_nums) == n_cols:
            val = row_nums[target_idx]
            out.append(val)
            if field_key == "total_debt_cr":
                borrowing_vals.append(val)
    if field_key == "total_debt_cr" and len(borrowing_vals) == 2:
        out.append(round(borrowing_vals[0] + borrowing_vals[1], 2))
    return out


def _matches_signed_in_crores(target_cr: float, row_nums_raw: list[float], unit: str) -> bool:
    tol_cr = max(0.05, abs(target_cr) * 0.002)
    for raw_n in row_nums_raw:
        if target_cr != 0 and raw_n != 0 and (target_cr > 0) != (raw_n > 0):
            continue
        cand_cr = to_crores(raw_n, unit)
        if cand_cr is not None and abs(target_cr - cand_cr) <= tol_cr:
            return True
    return False


def verify_report_evidence(
    report_data: dict[str, Any],
    pdf_path: str | None = None,
    unit_hint: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    snap = report_data.get("snapshot") or {}
    fin = report_data.get("financials") or {}
    periods = fin.get("periods") or []
    full_fys = [p for p in periods if not p.get("is_stub")]
    fy_p = full_fys[0] if full_fys else (periods[0] if periods else None)

    has_pdf = bool(pdf_path and Path(pdf_path).exists())
    page_texts: list[str] = []
    extracted_tables_cache: dict[int, list[list[list[Any]]]] = {}
    doc = None
    if has_pdf:
        try:
            import pymupdf
            doc = pymupdf.open(str(pdf_path))
            page_texts = [pg.get_text("text") or "" for pg in doc]
        except Exception:
            has_pdf = False
            page_texts = []
            doc = None

    def _tables_for(p1: int) -> list[list[list[Any]]]:
        if p1 not in extracted_tables_cache:
            tbls: list[list[list[Any]]] = []
            if doc is not None and 1 <= p1 <= len(doc):
                pg = doc[p1 - 1]
                try:
                    # Guard against dense vector charts hanging MuPDF
                    if 2 <= len(pg.get_drawings()) <= 1100:
                        tf = pg.find_tables()
                        for t in (tf.tables if tf else [])[:6]:
                            tbls.append(t.extract())
                except Exception:
                    pass
            extracted_tables_cache[p1] = tbls
        return extracted_tables_cache[p1]

    try:
        total_pages = len(page_texts)
        norm_hint = normalize_unit(unit_hint)
        units_to_try = [norm_hint] if norm_hint != "unknown" else ["crores", "lakhs", "millions"]
        evidence: list[dict[str, Any]] = []

        # 1. Identity fields (CIN, ISIN) — cover pages 1..8
        for field_name, val in (("snapshot.cin", snap.get("cin")), ("snapshot.isin", snap.get("isin"))):
            if not val or str(val).upper() in ("NA", "N/A", "TBD"):
                continue
            found_pg = None
            if has_pdf:
                v_str = str(val).strip()
                for p1 in range(1, min(total_pages, 8) + 1):
                    if v_str in page_texts[p1 - 1]:
                        found_pg = p1
                        break
            evidence.append({
                "field": field_name,
                "value": str(val),
                "source": "pdf_verified" if found_pg else ("unverified" if has_pdf else "no_pdf"),
                "page": found_pg,
                "verified": bool(found_pg),
                "note": f"p.{found_pg} પર exact match" if found_pg else ("કવર પાનાં પર ન મળ્યું" if has_pdf else "PDF ઉપલબ્ધ નથી"),
            })

        # 2. Key latest FY financial metrics (strict row + period column + sign + tight tolerance!)
        if fy_p:
            lbl = str(fy_p.get("label") or "FY")
            cited = _parse_page_numbers(fy_p.get("page_ref"), total_pages) if has_pdf else []
            search_pages: list[int] = []
            if has_pdf:
                for cp in cited:
                    for p1 in range(max(1, cp), min(total_pages, cp + 10) + 1):
                        if p1 not in search_pages:
                            search_pages.append(p1)
                if not search_pages:
                    for idx, txt in enumerate(page_texts[:280]):
                        tl = txt.lower()
                        if "restated" in tl and ("profit and loss" in tl or "assets and liabilities" in tl):
                            search_pages.append(idx + 1)

            for key in ("revenue_cr", "ebitda_cr", "pat_cr", "net_worth_cr", "total_debt_cr", "total_assets_cr"):
                val_cr = fy_p.get(key)
                if val_cr is None:
                    continue
                try:
                    f_cr = float(val_cr)
                except (TypeError, ValueError):
                    continue
                found_pg = None
                matched_unit = None
                match_mode = None
                if has_pdf and search_pages:
                    for p1 in search_pages:
                        tbls = _tables_for(p1)
                        col_nums = _column_numbers_from_tables(tbls, key, lbl) if tbls else []
                        mode_used = "table-col"
                        if not col_nums:
                            col_nums = _column_numbers_from_text_lines(page_texts[p1 - 1], key, lbl)
                            mode_used = "text-col"
                        if not col_nums:
                            continue
                        for u in units_to_try:
                            if _matches_signed_in_crores(f_cr, col_nums, u):
                                found_pg = p1
                                matched_unit = u
                                match_mode = mode_used
                                break
                        if found_pg:
                            break
                evidence.append({
                    "field": f"{lbl}.{key}",
                    "value": f_cr,
                    "source": "pdf_verified" if found_pg else ("unverified" if has_pdf else "no_pdf"),
                    "page": found_pg,
                    "verified": bool(found_pg),
                    "note": f"p.{found_pg} {match_mode} ({matched_unit})" if found_pg else ("સંબંધિત row/column ({}) માં exact/sign match ન મળ્યો".format(lbl) if has_pdf else "PDF ઉપલબ્ધ નથી"),
                })

        total = len(evidence)
        verified = sum(1 for e in evidence if e["verified"])
        unverified = total - verified
        summary = {
            "has_pdf": has_pdf,
            "total": total,
            "verified": verified,
            "unverified": unverified,
            "verified_pct": round(verified / total * 100.0, 1) if total > 0 else 0.0,
        }
        return evidence, summary
    finally:
        if doc is not None:
            doc.close()
