"""Free, ultra-fast live Indian listed peer fetcher via Screener.in public pages.
Extracts: Market Cap, Price, P/E, P/B, ROCE, ROE, 3Y Sales CAGR, 3Y Profit CAGR,
Annual Operating Profit (EBITDA), Borrowings -> computed D/E & approx EV/EBITDA!
Zero paid Gemini search quota needed!
"""
from __future__ import annotations

import concurrent.futures
import re
from typing import Any

import httpx

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "text/html,application/json",
}


def _clean_num(s: str) -> float | None:
    s = re.sub(r"[^0-9.\-]", "", (s or "").replace(",", ""))
    try:
        return float(s) if s else None
    except ValueError:
        return None


def _last_row_val(section_html: str, row_label: str) -> float | None:
    """Extracts latest numeric column from a Screener table row, handling expandable
    `<button>Borrowings&nbsp;<span class="blue-icon">+</span></button>` markup cleanly!
    """
    label_low = row_label.strip().lower()
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", section_html, flags=re.S | re.I):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S | re.I)
        if len(tds) < 2:
            continue
        first_txt = re.sub(r"<[^>]+>", " ", tds[0])
        first_txt = first_txt.replace("&nbsp;", " ").replace("\xa0", " ")
        first_txt = re.sub(r"[\s+]+$", "", re.sub(r"\s+", " ", first_txt).strip()).lower()
        if first_txt == label_low or first_txt.startswith(f"{label_low} "):
            nums: list[float] = []
            for cell in tds[1:]:
                clean_cell = re.sub(r"<[^>]+>", "", cell).replace("&nbsp;", "").strip()
                v = _clean_num(clean_cell)
                if v is not None:
                    nums.append(v)
            if nums:
                return nums[-1]
    return None


def _extract_cagr(html_text: str, heading: str) -> float | None:
    m = re.search(rf"{re.escape(heading)}(.*?)</table>", html_text, flags=re.S | re.I)
    if not m:
        return None
    cells = re.findall(r"<td[^>]*>\s*([^<]+?)\s*</td>", m.group(1))
    for i, c in enumerate(cells):
        if "3 years" in c.lower() and i + 1 < len(cells):
            return _clean_num(cells[i + 1])
    for i, c in enumerate(cells):
        if "ttm" in c.lower() and i + 1 < len(cells):
            return _clean_num(cells[i + 1])
    return None


def _parse_screener_full(html_text: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    block = re.search(r'id="top-ratios"[^>]*>(.*?)</ul>', html_text, flags=re.S)
    if block:
        for li in re.findall(r"<li[^>]*>(.*?)</li>", block.group(1), flags=re.S):
            nm_m = re.search(r'class="name"[^>]*>(.*?)</span>', li, flags=re.S)
            if not nm_m:
                continue
            name = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", nm_m.group(1))).strip().lower()
            nums = re.findall(r'class="number"[^>]*>\s*([0-9,.\-]+)\s*</span>', li)
            val = _clean_num(nums[0]) if nums else None
            if "market cap" in name and val is not None:
                out["mcap_cr"] = val
            elif "current price" in name and val is not None:
                out["price"] = val
            elif "stock p/e" in name and val is not None:
                out["pe"] = val
            elif "book value" in name and val is not None:
                out["bv"] = val
            elif "roce" in name and val is not None:
                out["roce"] = val
            elif "roe" in name and val is not None:
                out["roe"] = val

    if out.get("price") and out.get("bv") and out["bv"] > 0:
        out["pb"] = round(out["price"] / out["bv"], 2)

    # 3-year CAGRs
    sc = _extract_cagr(html_text, "Compounded Sales Growth")
    pc = _extract_cagr(html_text, "Compounded Profit Growth")
    if sc is not None:
        out["sales_cagr_3y"] = sc
    if pc is not None:
        out["pat_cagr_3y"] = pc

    # Annual Profit & Loss section -> Annual Operating Profit (EBITDA) & OPM %
    pl_sec = re.search(r'id="profit-loss"(.*?)(?:id="balance-sheet"|</section>)', html_text, flags=re.S | re.I)
    if pl_sec:
        pl_html = pl_sec.group(1)
        op_ebitda = _last_row_val(pl_html, "Operating Profit")
        opm = _last_row_val(pl_html, "OPM %")
        sales = _last_row_val(pl_html, "Sales")
        np_val = _last_row_val(pl_html, "Net Profit")
        if op_ebitda is not None:
            out["ebitda_cr"] = op_ebitda
        if opm is not None:
            out["ebitda_margin_pct"] = opm
        if sales is not None and sales > 0:
            out["sales_cr"] = sales
            if np_val is not None:
                out["pat_margin_pct"] = round(np_val / sales * 100.0, 2)

    # Balance Sheet section -> Borrowings, Equity Capital, Reserves
    bs_sec = re.search(r'id="balance-sheet"(.*?)(?:id="cash-flow"|</section>)', html_text, flags=re.S | re.I)
    if bs_sec:
        bs_html = bs_sec.group(1)
        eq = _last_row_val(bs_html, "Equity Capital") or 0.0
        res = _last_row_val(bs_html, "Reserves") or 0.0
        debt = _last_row_val(bs_html, "Borrowings")
        nw = eq + res
        if debt is not None:
            out["debt_cr"] = debt
            if nw > 0:
                out["de_ratio"] = round(debt / nw, 2)
        if debt is not None and out.get("mcap_cr") and out.get("ebitda_cr") and out["ebitda_cr"] > 0:
            ev = out["mcap_cr"] + debt
            out["ev_ebitda"] = round(ev / out["ebitda_cr"], 1)

    return out


GENERIC_STOP_WORDS = {
    "limited", "ltd", "pvt", "private", "india", "indian", "the", "and",
    "foods", "food", "exports", "export", "industries", "industry", "agro",
    "pharma", "pharmaceuticals", "chemicals", "chemical", "cables", "wires",
    "enterprises", "infra", "international", "global", "group", "holdings",
    "finance", "services", "technologies", "tech", "company", "corp",
}


def _name_tokens(s: str) -> list[str]:
    return [w for w in re.sub(r"[^a-z0-9\s]", " ", (s or "").lower()).split() if len(w) >= 2]


def _hit_matches_query(query: str, hit_name: str) -> bool:
    """Strictly verifies a Screener search hit actually matches the requested company (prevents ₹6,847 Cr false matches!)."""
    q_clean = re.sub(r"[^a-z0-9]", "", re.sub(r"\b(limited|ltd|pvt|private)\b", "", query.lower()))
    h_clean = re.sub(r"[^a-z0-9]", "", re.sub(r"\b(limited|ltd|pvt|private)\b", "", hit_name.lower()))
    if not q_clean or not h_clean:
        return False
    # Exact merged prefix match handles "Chaman Lal Setia" == "Chamanlal Setia" seamlessly!
    if q_clean[:10] == h_clean[:10] or (len(q_clean) >= 6 and (q_clean in h_clean or h_clean in q_clean)):
        return True
    q_dist = [w for w in _name_tokens(query) if w not in GENERIC_STOP_WORDS]
    h_dist = [w for w in _name_tokens(hit_name) if w not in GENERIC_STOP_WORDS]
    if not q_dist:
        return False
    # At least 1 exact distinctive non-generic word prefix match AND first word match if >1 distinctive words
    h_joined = "".join(h_dist)
    q_joined = "".join(q_dist)
    if q_joined[:8] == h_joined[:8]:
        return True
    overlap = sum(1 for w in q_dist if w in h_dist or (len(w) >= 4 and w in h_joined))
    if len(q_dist) == 1:
        return overlap == 1
    return overlap >= 2


def fetch_one_peer(peer_name: str, symbol_hint: str = "") -> dict[str, Any] | None:
    clean_q = re.sub(r"\b(Limited|Ltd\.?|Pvt\.?|Private)\b", "", peer_name, flags=re.I).strip()
    if len(clean_q) < 3:
        return None
    words = clean_q.split()
    search_queries: list[str] = []
    if symbol_hint:
        search_queries.append(symbol_hint.strip())
    search_queries.append(clean_q)
    # Merge first two words for Indian names like "Chaman Lal Setia" -> "Chamanlal Setia"!
    if len(words) >= 2:
        search_queries.append("".join(words[:2]) + (" " + " ".join(words[2:]) if len(words) > 2 else ""))
        search_queries.append(" ".join(words[:2]))
        search_queries.append(words[0])

    try:
        with httpx.Client(headers=HEADERS, timeout=9.0, follow_redirects=True) as client:
            matched_hit = None
            for sq in search_queries:
                if len(sq) < 3:
                    continue
                sr = client.get("https://www.screener.in/api/company/search/", params={"q": sq})
                if sr.status_code != 200:
                    continue
                hits = sr.json()
                if not hits or not isinstance(hits, list):
                    continue
                for h in hits[:5]:
                    h_name = str(h.get("name") or "")
                    h_url = str(h.get("url") or "")
                    if symbol_hint and f"/{symbol_hint.upper()}/" in h_url.upper():
                        matched_hit = h
                        break
                    if _hit_matches_query(peer_name, h_name):
                        matched_hit = h
                        break
                if matched_hit:
                    break
            if not matched_hit or not matched_hit.get("url"):
                return None
            url = matched_hit["url"]
            page = client.get(f"https://www.screener.in{url}")
            if page.status_code != 200:
                return None
            ratios = _parse_screener_full(page.text)
            if not ratios:
                return None
            ratios["matched_name"] = matched_hit.get("name", peer_name)
            ratios["query_name"] = peer_name
            ratios["symbol"] = url.strip("/").split("/")[1] if "/" in url else ""
            return ratios
    except Exception:
        return None


def fetch_peers_live(peer_names: list[str], max_peers: int = 6) -> list[dict[str, Any]]:
    unique: list[str] = []
    for n in peer_names:
        ns = (n or "").strip()
        if ns and ns.lower() not in [u.lower() for u in unique]:
            unique.append(ns)
    targets = unique[:max_peers]
    if not targets:
        return []
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(fetch_one_peer, name) for name in targets]
        try:
            for fut in concurrent.futures.as_completed(futs, timeout=20):
                try:
                    r = fut.result()
                    if r:
                        results.append(r)
                except Exception:
                    pass
        except concurrent.futures.TimeoutError:
            # Return partial results gracefully instead of crashing the whole analysis!
            pass
    return results
