"""Free, ultra-fast live Indian IPO fetcher (Groww __NEXT_DATA__ + IPOWatch GMP + RHP Regex).
Automatically populates Price Band, Lot Size, Issue Size, Fresh/OFS split, Dates, Timeline,
ISIN, Face Value, Registrar, Subscription Status, Listing Price, and unofficial GMP for ANY Mainboard or SME IPO!
Zero paid API quota needed (~0.8s!).
"""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

import httpx
import pymupdf

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/json",
}

MONTHS_GU = {
    1: "જાન્યુ", 2: "ફેબ્રુ", 3: "માર્ચ", 4: "એપ્રિલ",
    5: "મે", 6: "જૂન", 7: "જુલાઈ", 8: "ઓગસ્ટ",
    9: "સપ્ટે", 10: "ઓક્ટો", 11: "નવે", 12: "ડિસે",
}

BAD_GMP_DATE_PAT = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|202\d)\b", re.I)


def _fmt_iso_gu(iso_str: str | None) -> str:
    if not iso_str:
        return "TBD"
    try:
        dt = date.fromisoformat(str(iso_str)[:10])
        return f"{dt.day} {MONTHS_GU[dt.month]} {dt.year}"
    except ValueError:
        return str(iso_str)[:10]


def _slug_candidates(company_name: str) -> list[str]:
    clean = re.sub(r"[^a-zA-Z0-9\s]", " ", company_name or "").lower()
    words = [w for w in clean.split() if w]
    no_suffix = [w for w in words if w not in ("limited", "ltd", "private", "pvt", "the", "ipo", "rhp", "drhp", "mainboard", "sme")]
    no_india = [w for w in no_suffix if w not in ("india",)]
    cands: list[str] = []
    for arr in (no_suffix, no_india, words):
        if not arr:
            continue
        base = "-".join(arr)
        for s in (f"{base}-ipo", base):
            if s not in cands:
                cands.append(s)
    return cands[:6]


def _parse_indian_number(raw: str) -> float | None:
    """Converts Indian comma-grouped share count like '2,12,00,000' -> float in CRORES (2.12)."""
    digits = re.sub(r"[^0-9.]", "", raw.replace(",", ""))
    try:
        val = float(digits)
        return round(val / 1e7, 4) if val > 1e5 else None
    except ValueError:
        return None


def extract_cover_shares_regex(pdf_path: str) -> dict[str, Any]:
    """Deterministically reads Fresh / OFS / Total Equity Shares directly from RHP/DRHP Page 1."""
    out: dict[str, Any] = {}
    try:
        doc = pymupdf.open(pdf_path)
        text = "\n".join(doc[i].get_text("text") or "" for i in range(min(3, len(doc))))
        doc.close()
        flat = re.sub(r"\s+", " ", text)

        m_fresh = re.search(
            r"Fresh\s+Issue\s+(?:and\s+Offer\s+for\s+Sale\s+)?Up\s+to\s+([0-9,]+)\s+Equity\s+Shares",
            flat,
            flags=re.I,
        )
        m_ofs = re.search(
            r"Equity\s+Shares[^\d]{0,40}Up\s+to\s+([0-9,]+)\s+Equity\s+Shares\s+of\s+face\s+value",
            flat,
            flags=re.I,
        )
        elig_idx = flat.lower().find("details of the public offer")
        if elig_idx == -1:
            elig_idx = flat.lower().find("fresh issue")
        scope = flat[elig_idx : elig_idx + 1200] if elig_idx != -1 else flat[:2500]
        all_sh = re.findall(r"Up\s+to\s+([0-9,]{5,})\s+Equity\s+Shares", scope, flags=re.I)
        parsed_cr = [x for x in (_parse_indian_number(n) for n in all_sh) if x is not None and x > 0]
        uniq: list[float] = []
        for x in parsed_cr:
            if not uniq or abs(uniq[-1] - x) > 0.0001:
                uniq.append(x)

        if len(uniq) >= 3 and abs((uniq[0] + uniq[1]) - uniq[2]) < 0.02:
            out["fresh_shares_cr"] = uniq[0]
            out["ofs_shares_cr"] = uniq[1]
            out["total_shares_cr"] = uniq[2]
        elif len(uniq) == 2 and uniq[1] > uniq[0]:
            out["fresh_shares_cr"] = uniq[0]
            out["total_shares_cr"] = uniq[1]
        elif m_fresh:
            fv = _parse_indian_number(m_fresh.group(1))
            if fv:
                out["fresh_shares_cr"] = fv
        if m_ofs and "ofs_shares_cr" not in out:
            ov = _parse_indian_number(m_ofs.group(1))
            if ov and ov != out.get("fresh_shares_cr"):
                out["ofs_shares_cr"] = ov

        m_cin = re.search(r"\b([UL]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6})\b", flat)
        if m_cin:
            out["cin"] = m_cin.group(1)
        m_fv = re.search(r"face\s+value\s+(?:of\s+)?(?:₹|Rs\.?\s*)(\d+(?:\.\d+)?)", flat, flags=re.I)
        if m_fv:
            out["face_value"] = float(m_fv.group(1))
        if "red herring prospectus" in flat.lower() and "draft red herring" not in flat[:250].lower():
            out["document_type"] = "RHP"
        elif "draft red herring prospectus" in flat.lower():
            out["document_type"] = "DRHP"
    except Exception:
        pass
    return out


def fetch_groww_ipo(company_name: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    with httpx.Client(headers=HEADERS, timeout=10.0, follow_redirects=True) as client:
        for slug in _slug_candidates(company_name):
            try:
                r = client.get(f"https://groww.in/ipo/{slug}")
                if r.status_code != 200 or "__NEXT_DATA__" not in r.text:
                    continue
                m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', r.text, flags=re.S)
                if not m:
                    continue
                nd = json.loads(m.group(1))
                ipo = nd.get("props", {}).get("pageProps", {}).get("ipoData")
                if not isinstance(ipo, dict) or not ipo.get("companyName"):
                    continue

                out["source"] = f"groww.in/ipo/{slug}"
                out["company_name"] = ipo.get("companyName")
                out["symbol"] = ipo.get("symbol")
                out["category"] = "SME" if ipo.get("isSme") else "Mainboard"
                if ipo.get("minPrice"):
                    out["price_band_low"] = float(ipo["minPrice"])
                if ipo.get("maxPrice"):
                    out["price_band_high"] = float(ipo["maxPrice"])
                if ipo.get("lotSize"):
                    out["lot_size"] = int(ipo["lotSize"])
                if ipo.get("issueSize"):
                    out["total_issue_cr"] = round(float(ipo["issueSize"]) / 1e7, 2)
                if ipo.get("faceValue"):
                    out["face_value"] = float(ipo["faceValue"])
                if ipo.get("isin"):
                    out["isin"] = str(ipo["isin"])
                if ipo.get("registrar"):
                    out["registrar_name"] = str(ipo["registrar"])

                sd = ipo.get("startDate")
                ed = ipo.get("endDate")
                ad = ipo.get("allotmentDate")
                ld = ipo.get("listingDate")
                if ad:
                    out["allotment_date_iso"] = str(ad)[:10]

                timeline = []
                if sd:
                    timeline.append({"date": _fmt_iso_gu(sd), "label": "IPO ઓપન", "active": True})
                if ed:
                    timeline.append({"date": _fmt_iso_gu(ed), "label": "IPO ક્લોઝ", "active": True})
                if ad:
                    timeline.append({"date": _fmt_iso_gu(ad), "label": "એલોટમેન્ટ", "active": False})
                if ld:
                    timeline.append({"date": _fmt_iso_gu(ld), "label": "લિસ્ટિંગ", "active": False})
                if timeline:
                    out["timeline"] = timeline

                # Subscription status (Groww returns a LIST of dicts in 2026+, keep dict fallback!)
                sub = ipo.get("subscriptionRates")
                sub_parts: list[str] = []
                if isinstance(sub, list):
                    for item in sub:
                        if isinstance(item, dict) and isinstance(item.get("subscriptionRate"), (int, float)):
                            cat = str(item.get("category") or item.get("categoryName") or "").upper()
                            if cat:
                                sub_parts.append(f"{cat}: {item['subscriptionRate']:.2f}x")
                elif isinstance(sub, dict) and sub:
                    for k, v in sub.items():
                        if isinstance(v, (int, float)):
                            sub_parts.append(f"{k}: {v:.2f}x")

                # Listing price & exchange (if already listed)
                listing = ipo.get("listing")
                list_note = ""
                if isinstance(listing, dict) and listing.get("listingPrice"):
                    lp = float(listing["listingPrice"])
                    exchanges = "/".join(listing.get("listedOn") or [])
                    cap = out.get("price_band_high") or out.get("price_band_low")
                    if cap and cap > 0:
                        lg = (lp - cap) / cap * 100.0
                        list_note = f"લિસ્ટિંગ: ₹{lp:g} ({lg:+.1f}%{f', {exchanges}' if exchanges else ''})"
                    else:
                        list_note = f"લિસ્ટિંગ: ₹{lp:g}{f' ({exchanges})' if exchanges else ''}"

                if sub_parts and list_note:
                    out["subscription_status_gu"] = " | ".join(sub_parts) + " • " + list_note
                elif sub_parts:
                    out["subscription_status_gu"] = " | ".join(sub_parts)
                elif list_note:
                    out["subscription_status_gu"] = list_note
                elif sd:
                    out["subscription_status_gu"] = f"હજુ ઓપન થયો નથી / લાઈવ અપડેટ બાકી (ઓપન: {_fmt_iso_gu(sd)})"

                plist = ipo.get("peerList")
                if isinstance(plist, list):
                    out["peer_names"] = [p.get("name") or p.get("companyName") for p in plist if isinstance(p, dict) and (p.get("name") or p.get("companyName"))]

                add = ipo.get("additionalInfo")
                if isinstance(add, list):
                    out["additional_info"] = add
                return out
            except Exception:
                continue
    return out


def fetch_ipowatch_gmp(company_name: str) -> dict[str, Any]:
    """Safely extracts GMP only from columns whose header explicitly says 'GMP' (never date/price cells)."""
    out: dict[str, Any] = {}
    short = re.sub(r"\b(limited|ltd|private|pvt|india|industry|industries)\b", "", company_name or "", flags=re.I).strip()
    tokens = [t.lower() for t in short.split() if len(t) >= 3]
    if not tokens:
        return out
    try:
        with httpx.Client(headers=HEADERS, timeout=10.0, follow_redirects=True) as client:
            r = client.get("https://ipowatch.in/ipo-grey-market-premium-latest-ipo-gmp/")
            if r.status_code != 200:
                return out
            rows = re.findall(r"<tr[^>]*>.*?</tr>", r.text, flags=re.S | re.I)
            gmp_idx = gain_idx = None
            for row in rows:
                cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", td)).strip() for td in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, flags=re.S | re.I)]
                low_cells = [c.lower() for c in cells]
                if any("gmp" in c for c in low_cells):
                    gmp_idx = next((i for i, c in enumerate(low_cells) if "gmp" in c), None)
                    gain_idx = next((i for i, c in enumerate(low_cells) if "gain" in c or "est" in c), None)
                    continue
                if gmp_idx is None or gmp_idx >= len(cells):
                    continue
                first_low = low_cells[0] if low_cells else ""
                if not all(tok in first_low for tok in tokens[:2]):
                    continue
                gmp_cell = cells[gmp_idx]
                if not gmp_cell or BAD_GMP_DATE_PAT.search(gmp_cell):
                    continue
                gain_cell = cells[gain_idx] if (gain_idx is not None and gain_idx < len(cells) and not BAD_GMP_DATE_PAT.search(cells[gain_idx])) else ""
                m_num = re.search(r"([\-+]?\s*\d+(?:\.\d+)?)", gmp_cell.replace(",", ""))
                if m_num:
                    out["gmp_value"] = float(m_num.group(1).replace(" ", ""))
                    out["gmp_text"] = f"{gmp_cell} ({gain_cell})" if gain_cell and gain_cell != "-" else gmp_cell
                    break
    except Exception:
        pass
    return out


def fetch_all_live_ipo_info(company_name: str, pdf_path: str | None = None) -> dict[str, Any]:
    """Combines RHP Cover Regex + Groww JSON + safe IPOWatch GMP in ~0.8s."""
    merged: dict[str, Any] = {}
    if pdf_path:
        merged.update(extract_cover_shares_regex(pdf_path))
    groww = fetch_groww_ipo(company_name)
    if groww:
        merged.update(groww)
    gmp = fetch_ipowatch_gmp(company_name)
    if gmp:
        merged.update(gmp)
    return merged
