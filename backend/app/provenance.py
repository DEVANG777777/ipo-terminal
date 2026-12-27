"""Evidence & Provenance Verification Engine.
Checks extracted key numbers & IDs against the cited DRHP/RHP PDF page(s) using the
document's raw reporting unit (lakhs / millions / crores). Flags unverified values honestly!
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .units import from_crores, normalize_unit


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


def _extract_numeric_tokens(text: str) -> list[float]:
    """Extracts floats from Indian/international comma-formatted PDF text."""
    out: list[float] = []
    for raw in re.findall(r"\d[\d,]*(?:\.\d+)?", text or ""):
        try:
            out.append(float(raw.replace(",", "")))
        except ValueError:
            continue
    return out


def _number_found_in_text(target_raw: float, page_nums_cache: list[float]) -> bool:
    tol = max(0.6, abs(target_raw) * 0.005)
    for num in page_nums_cache:
        if abs(abs(target_raw) - num) <= tol:
            return True
    return False


def verify_report_evidence(
    report_data: dict[str, Any],
    pdf_path: str | None = None,
    unit_hint: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Returns (evidence_items, provenance_summary).
    When no PDF is available, marks fields honestly as source='unverified' (never falsely verified!).
    """
    snap = report_data.get("snapshot") or {}
    fin = report_data.get("financials") or {}
    periods = fin.get("periods") or []
    full_fys = [p for p in periods if not p.get("is_stub")]
    fy_p = full_fys[0] if full_fys else (periods[0] if periods else None)

    has_pdf = bool(pdf_path and Path(pdf_path).exists())
    page_texts: list[str] = []
    page_num_tokens: dict[int, list[float]] = {}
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

    def _tokens_for(p1: int) -> list[float]:
        if p1 not in page_num_tokens:
            page_num_tokens[p1] = _extract_numeric_tokens(page_texts[p1 - 1])
        return page_num_tokens[p1]

    # Candidate units to test if unit_hint is unknown (tries exact hint first!)
    norm_hint = normalize_unit(unit_hint)
    units_to_try = [norm_hint] if norm_hint != "unknown" else ["crores", "lakhs", "millions"]

    evidence: list[dict[str, Any]] = []

    # 1. Identity fields (CIN, ISIN) — cover pages 1..6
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

    # 2. Key latest FY financial metrics
    if fy_p:
        lbl = str(fy_p.get("label") or "FY")
        cited = _parse_page_numbers(fy_p.get("page_ref"), total_pages) if has_pdf else []
        # Also allow fallback window around cited pages (±6 for printed vs PDF offset)
        search_pages: list[int] = []
        if has_pdf:
            for cp in cited:
                for p1 in range(max(1, cp), min(total_pages, cp + 10) + 1):
                    if p1 not in search_pages:
                        search_pages.append(p1)
            # If no page_ref was saved, scan first 250 pages lightly only for restated keywords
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
                    toks = _tokens_for(p1)
                    for u in units_to_try:
                        raw_target = from_crores(f_cr, u)
                        if raw_target is not None and _number_found_in_text(raw_target, toks):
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
                "note": f"p.{found_pg} ({matched_unit})" if found_pg else ("PDF પાનાંમાં exact match ન મળ્યો — જાતે ચકાસો" if has_pdf else "PDF ઉપલબ્ધ નથી"),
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
