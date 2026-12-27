"""Row-Aware, Sign-Aware Evidence & Provenance Verification Engine.
Checks extracted key numbers & IDs against the EXACT matching semantic row on the cited
DRHP/RHP PDF page(s) using the document's raw reporting unit (lakhs / millions / crores).

Hardened guarantees:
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

# Strict semantic row-label patterns (rejects unrelated rows like 'other income' or 'non-current assets')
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

# Strip references like "Note 1.", "Note 23", "Ind AS 24", "(Ref: p.12)" before extracting financial values
_NOISE_RE = re.compile(
    r"\b(?:note|notes|annexure|schedule|section|ind\s*as|as\s+on|page|p\.)\s*[ivx\d]+(?:\.\d+)?\.?",
    re.I,
)
# Signed number token: accounting parens "(25.00)" / "(₹ 25.00)" OR leading sign "-25.00" / "−25.00" OR unsigned "250.00"
_SIGNED_NUM_RE = re.compile(
    r"(?P<paren>\(\s*(?:₹|rs\.?)?\s*\d[\d,]*(?:\.\d+)?\s*\))"
    r"|(?P<signed>[-\u2212\u2013]\s*(?:₹|rs\.?)?\s*\d[\d,]*(?:\.\d+)?)"
    r"|(?P<unsigned>\d[\d,]*(?:\.\d+)?)",
    re.I,
)


def _parse_page_numbers(ref: str | None, total_pages: int) -> list[int]:
    """Parses strings like 'p.82', 'p.82-84', '82, 83' -> sorted 1-indexed page ints."""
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
    """Extracts signed floats from a line, preserving accounting parentheses '(25.00)' -> -25.0!"""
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
    """True when a PDF wrapped table row put only numbers on the line right after the label."""
    stripped = re.sub(r"[₹$,.\-\u2212\u2013()%\s\d]|rs\.?|inr|cr\.?|lakhs?|mn", "", line or "", flags=re.I)
    return bool(re.search(r"\d", line or "")) and stripped == ""


def _row_numbers_for_field(page_text: str, field_key: str) -> list[float]:
    """Returns signed numbers ONLY from lines matching field_key's semantic row label (+ wrapped numeric line)."""
    inc_re, exc_re = FIELD_ROW_PATTERNS[field_key]
    lines = (page_text or "").splitlines()
    nums: list[float] = []
    borrowing_first_vals: list[float] = []

    for i, ln in enumerate(lines):
        if not inc_re.search(ln):
            continue
        if exc_re and exc_re.search(ln):
            continue
        row_nums = _extract_signed_numbers(ln)
        # If the PDF wrapped values onto the immediately following numeric-only line(s), include up to 2
        if not row_nums:
            for j in (i + 1, i + 2):
                if j < len(lines) and _is_value_only_line(lines[j]):
                    row_nums.extend(_extract_signed_numbers(lines[j]))
                elif j < len(lines) and lines[j].strip():
                    break
        nums.extend(row_nums)
        # For debt split across Non-Current & Current Borrowings rows, also track latest-col sum
        if field_key == "total_debt_cr" and row_nums:
            borrowing_first_vals.append(row_nums[0])

    if field_key == "total_debt_cr" and len(borrowing_first_vals) == 2:
        nums.append(round(borrowing_first_vals[0] + borrowing_first_vals[1], 2))
    return nums


def _matches_signed_in_crores(target_cr: float, row_nums_raw: list[float], unit: str) -> bool:
    """Strict sign-aware match in ₹ Crores with tight tolerance (never lets 1.4 match 1.0 or +25 match -25!)."""
    tol_cr = max(0.05, abs(target_cr) * 0.002)
    for raw_n in row_nums_raw:
        # Must agree on sign (strictly rejects Loss '(25.00)' matching Profit '+25.00'!)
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
    """Returns (evidence_items, provenance_summary).
    When no PDF is available, marks fields honestly as source='no_pdf' (never falsely verified!).
    """
    snap = report_data.get("snapshot") or {}
    fin = report_data.get("financials") or {}
    periods = fin.get("periods") or []
    full_fys = [p for p in periods if not p.get("is_stub")]
    fy_p = full_fys[0] if full_fys else (periods[0] if periods else None)

    has_pdf = bool(pdf_path and Path(pdf_path).exists())
    page_texts: list[str] = []
    if has_pdf:
        try:
            import pymupdf
            doc = pymupdf.open(str(pdf_path))
            page_texts = [pg.get_text("text") or "" for pg in doc]
            doc.close()
        except Exception:
            has_pdf = False
            page_texts = []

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

    # 2. Key latest FY financial metrics (strict row-label + sign-aware + tight tolerance!)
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
            if has_pdf and search_pages:
                for p1 in search_pages:
                    row_nums = _row_numbers_for_field(page_texts[p1 - 1], key)
                    if not row_nums:
                        continue
                    for u in units_to_try:
                        if _matches_signed_in_crores(f_cr, row_nums, u):
                            found_pg = p1
                            matched_unit = u
                            break
                    if found_pg:
                        break
            evidence.append({
                "field": f"{lbl}.{key}",
                "value": f_cr,
                "source": "pdf_verified" if found_pg else ("unverified" if has_pdf else "no_pdf"),
                "page": found_pg,
                "verified": bool(found_pg),
                "note": f"p.{found_pg} row-match ({matched_unit})" if found_pg else ("સંબંધિત row માં exact/sign match ન મળ્યો — જાતે ચકાસો" if has_pdf else "PDF ઉપલબ્ધ નથી"),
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
