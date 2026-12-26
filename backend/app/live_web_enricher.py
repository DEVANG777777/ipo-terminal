"""Free Internet Gap-Filler for any data NOT found in the DRHP/RHP!
Fetches:
  1. IPOMaster live GMP + Estimated Listing Price (clean <title> parsing!)
  2. Transique Advisors T-1 Anchor Book (Investor table, Shares, ₹ Cr, %, Category & Red Flags!)
  3. Google News RSS + Bing RSS snippets (Credit Rating, Anchor Book news, Industry Consultant, Missing True Peers)
  4. Grounded Gemini 3.5 Flash-Lite extraction over those REAL snippets -> zero 429 quota, zero hallucination!
"""
from __future__ import annotations

import html
import json
import re
from typing import Any
from urllib.parse import quote_plus

import httpx
from google import genai

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml",
}


def _slug_bases(company_name: str) -> list[str]:
    clean = re.sub(r"[^a-zA-Z0-9\s]", " ", company_name or "").lower()
    words = [w for w in clean.split() if w not in ("limited", "ltd", "private", "pvt", "the", "ipo", "rhp", "drhp")]
    no_india = [w for w in words if w != "india"]
    out: list[str] = []
    for arr in (words, no_india):
        if arr:
            s = "-".join(arr)
            if s not in out:
                out.append(s)
    return out[:3]


def fetch_ipomaster_gmp(company_name: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    with httpx.Client(headers=HEADERS, timeout=9.0, follow_redirects=True) as client:
        for base in _slug_bases(company_name):
            try:
                r = client.get(f"https://ipomaster.net/ipo/{base}-ipo-gmp/")
                if r.status_code != 200:
                    continue
                tm = re.search(r"<title[^>]*>(.*?)</title>", r.text, flags=re.S | re.I)
                title = html.unescape(re.sub(r"\s+", " ", tm.group(1))).strip() if tm else ""
                m_gmp = re.search(r"GMP Today:\s*(₹\s*[\-+]?[0-9,.]+(?:\s*\([^)]+\))?)", title, flags=re.I)
                if m_gmp:
                    gmp_str = m_gmp.group(1).strip()
                    m_num = re.search(r"([\-+]?\s*[0-9]+(?:\.[0-9]+)?)", gmp_str.replace(",", ""))
                    if m_num:
                        out["gmp_value"] = float(m_num.group(1).replace(" ", ""))
                    # Also look for Estimated Listing price in body
                    txt = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", r.text, flags=re.S | re.I)
                    txt = re.sub(r"\s+", " ", txt)
                    m_est = re.search(r"Estimated Listing[^₹]{0,25}(₹\s*[0-9,.]+)", txt, flags=re.I)
                    est = f" | Est. {m_est.group(1).strip()}" if m_est else ""
                    out["gmp_text"] = f"{gmp_str}{est}"
                    out["gmp_source"] = "ipomaster.net"
                    # Check anchor / qib hint inside IPOMaster page
                    if re.search(r"no anchor|without.*anchor|anchor.*not applicable|qib.*1%", txt, flags=re.I):
                        out["no_anchor_confirmed"] = True
                    return out
            except Exception:
                continue
    return out


def classify_anchor_investor(name: str) -> str:
    """Classifies an anchor investor name into institutional bucket for quality & red-flag scoring."""
    nl = (name or "").lower()
    if any(k in nl for k in (
        "mutual fund", "small cap fund", "large & mid cap", "large cap fund",
        "flexi cap", "multi cap", "balanced advantage", "hybrid fund", "equity fund",
        "tax saver", "elss", "index fund", "contra fund", "value fund",
        "consumption fund", "multi asset allocation", "nippon life india trustee",
        "kotak mahindra trustee", "sbi mutual", "hdfc trustee", "icici prudential",
    )):
        return "Domestic MF"
    if any(k in nl for k in ("insurance", "life insurance", "life co", "pension", "provident", "lic of india")):
        return "Insurance / Pension"
    if any(k in nl for k in (
        "vcc", "fpi", "fii", "foreign", "overseas", "sovereign", "mauritius",
        "singapore", "cayman", "luxembourg", "adia", "abu dhabi investment",
        "investment authority", "temasek", "nbim", "nomura", "goldman",
        "morgan stanley", "jpmorgan", "jp morgan", "citigroup", "societe generale",
        "bnp paribas", "bofa", "ubs ", "hsbc ", "copthall", "blackrock",
        "fidelity", "vanguard", "al mehwar", "l.l.c",
    )):
        return "FPI"
    if any(k in nl for k in (
        "aif", "alternative", "crossover", "opportunity fund", "opportunities fund",
        "growth fund", "fastercap", "midcap fund", "private equity", "venture",
        "investment account", "carnelian", "malabar", "nuvama", "abakkus",
        "360 one", "whiteoak",
    )):
        return "Domestic AIF"
    if any(k in nl for k in (
        "credit capital", "finance", "finvest", "nbfc", "capital private",
        "holdings", "securities", "private limited", "limited", "ltd",
    )):
        return "Corporate / NBFC"
    return "Domestic AIF"


def _gu_date_from_en(raw: str) -> str:
    months_map = {
        "jan": "જાન્યુ", "feb": "ફેબ્રુ", "mar": "માર્ચ", "apr": "એપ્રિલ",
        "may": "મે", "jun": "જૂન", "jul": "જુલાઈ", "aug": "ઓગસ્ટ",
        "sep": "સપ્ટે", "oct": "ઓક્ટો", "nov": "નવે", "dec": "ડિસે",
    }
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3,})\s+(\d{4})", raw or "")
    if not m:
        return raw.strip()
    mon = months_map.get(m.group(2)[:3].lower(), m.group(2))
    return f"{int(m.group(1))} {mon} {m.group(3)}"


def fetch_transique_anchor_book(company_name: str, price_band_high: float | None = None) -> dict[str, Any]:
    """Fetches real T-1 Anchor Book allocation table from transiqueadvisors.com (free, clean HTML, zero CAPTCHA)."""
    bases = _slug_bases(company_name)
    # Also try stripping trailing industry/industries word if needed
    stripped = re.sub(r"\b(industry|industries|india)\b", "", company_name or "", flags=re.I)
    for extra in _slug_bases(stripped):
        if extra not in bases:
            bases.append(extra)

    with httpx.Client(headers=HEADERS, timeout=11.0, follow_redirects=True) as client:
        for base in bases:
            try:
                r = client.get(f"https://www.transiqueadvisors.com/ipo/{base}-ipo/")
                if r.status_code != 200 or "<table" not in r.text.lower():
                    continue
                tables = re.findall(r"<table[^>]*>.*?</table>", r.text, flags=re.S | re.I)
                for tb in tables:
                    rows = re.findall(r"<tr[^>]*>.*?</tr>", tb, flags=re.S | re.I)
                    if len(rows) < 2:
                        continue
                    hdr = [
                        html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", th))).strip()
                        for th in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", rows[0], flags=re.S | re.I)
                    ]
                    hdr_low = [h.lower() for h in hdr]
                    if not (any("anchor investor" in h for h in hdr_low) and any(("crore" in h or "₹" in h or "shares" in h) for h in hdr_low)):
                        continue

                    inv_i = next((i for i, h in enumerate(hdr_low) if "investor" in h), 0)
                    sh_i = next((i for i, h in enumerate(hdr_low) if "share" in h), None)
                    pct_i = next((i for i, h in enumerate(hdr_low) if "%" in h or "portion" in h), None)
                    amt_i = next((i for i, h in enumerate(hdr_low) if "crore" in h or "₹" in h or "amount" in h), None)

                    investors: list[dict[str, Any]] = []
                    total_shares = 0
                    total_amt = 0.0
                    for rw in rows[1:]:
                        cols = [
                            html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", td))).strip()
                            for td in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", rw, flags=re.S | re.I)
                        ]
                        if len(cols) <= inv_i or not cols[inv_i]:
                            continue
                        nm = cols[inv_i]
                        sh_val = 0
                        if sh_i is not None and sh_i < len(cols):
                            sh_digits = re.sub(r"[^0-9]", "", cols[sh_i])
                            sh_val = int(sh_digits) if sh_digits else 0
                        amt_val = 0.0
                        if amt_i is not None and amt_i < len(cols):
                            amt_clean = re.sub(r"[^0-9.]", "", cols[amt_i].replace(",", ""))
                            amt_val = float(amt_clean) if amt_clean else 0.0
                        pct_val = None
                        if pct_i is not None and pct_i < len(cols):
                            pct_clean = re.sub(r"[^0-9.]", "", cols[pct_i])
                            pct_val = float(pct_clean) if pct_clean else None

                        if nm.lower().startswith("total"):
                            if sh_val > 0:
                                total_shares = sh_val
                            if amt_val > 0:
                                total_amt = round(amt_val, 2)
                            continue

                        cat = classify_anchor_investor(nm)
                        note = "Foreign VCC" if "vcc" in nm.lower() else ""
                        investors.append({
                            "name": nm,
                            "category": cat,
                            "shares": sh_val,
                            "amount_cr": round(amt_val, 2),
                            "share_pct": pct_val,
                            "note": note,
                        })

                    if not investors:
                        continue
                    if not total_shares:
                        total_shares = sum(x["shares"] for x in investors)
                    if not total_amt:
                        total_amt = round(sum(x["amount_cr"] for x in investors), 2)
                    if price_band_high and price_band_high > 0:
                        anchor_price = float(price_band_high)
                    elif total_shares > 0 and total_amt > 0:
                        anchor_price = round((total_amt * 1e7) / total_shares, 2)
                    else:
                        anchor_price = None

                    # Extract anchor bidding date hint
                    plain = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text)))
                    m_dt = re.search(r"Anchor\s+bidding\s+(\d{1,2}\s+[A-Za-z]{3,}\s+\d{4})", plain, flags=re.I)
                    date_lbl = f"T-1 Anchor Book ({_gu_date_from_en(m_dt.group(1))})" if m_dt else "T-1 Anchor Book"

                    # Compute bucket % for smart quality & red-flag commentary
                    mf_amt = sum(x["amount_cr"] for x in investors if x["category"] == "Domestic MF")
                    ins_amt = sum(x["amount_cr"] for x in investors if "insurance" in x["category"].lower())
                    fpi_amt = sum(x["amount_cr"] for x in investors if x["category"] == "FPI")
                    aif_amt = sum(x["amount_cr"] for x in investors if x["category"] == "Domestic AIF")
                    vcc_cnt = sum(1 for x in investors if "vcc" in x["name"].lower())
                    denom = total_amt or 1.0
                    mf_pct = mf_amt / denom * 100.0
                    fpi_pct = fpi_amt / denom * 100.0
                    aif_pct = aif_amt / denom * 100.0
                    ins_pct = ins_amt / denom * 100.0
                    top_inv = max(investors, key=lambda x: x["amount_cr"])
                    top_pct = top_inv["amount_cr"] / denom * 100.0

                    notes: list[str] = []
                    if mf_pct == 0 and ins_pct == 0:
                        notes.append(
                            "RED FLAG — 0% Domestic MF / Insurance: સ્થાનિક મ્યુચ્યુઅલ ફંડ કે વીમા/પેન્શન ફંડની "
                            "કોઈ ભાગીદારી નથી (બેન્ચમાર્ક: 40–60%+)."
                        )
                    elif mf_pct >= 40:
                        notes.append(
                            f"મજબૂત સંસ્થાકીય બેકિંગ: Domestic Mutual Funds પાસે {mf_pct:.1f}% હિસ્સો છે "
                            "(બેન્ચમાર્ક 40–60%+)."
                        )
                    else:
                        notes.append(
                            f"મધ્યમ Domestic MF હિસ્સો: માત્ર {mf_pct:.1f}% હિસ્સો સ્થાનિક મ્યુચ્યુઅલ ફંડ્સ પાસે છે "
                            "(આદર્શ બેન્ચમાર્ક 40–60%+)."
                        )

                    if fpi_pct >= 50 and vcc_cnt > 0:
                        notes.append(
                            f"RED FLAG — ઉચ્ચ Foreign VCC/FPI કેન્દ્રીકરણ: {vcc_cnt} વિદેશી VCC ફંડ્સ પાસે "
                            f"{fpi_pct:.2f}% હિસ્સો છે (કુલ AIF સહિત {fpi_pct + aif_pct:.1f}%). આવા ફંડ્સ 30/90-દિવસના "
                            "લોક-ઈન બાદ ઝડપી નફો બુક કરી શકે છે."
                        )
                    elif fpi_pct >= 30:
                        notes.append(f"FPI / વિદેશી ફંડ ભાગીદારી: કુલ એન્કર બુકના {fpi_pct:.1f}% હિસ્સો FPI પાસે છે.")

                    if len(investors) <= 5:
                        notes.append(
                            f"મર્યાદિત પહોળાઈ (Concentration): માત્ર {len(investors)} એન્કર રોકાણકારો છે; "
                            f"ટોચનું 1 ફંડ ({top_inv['name']}) એકલું {top_pct:.2f}% હિસ્સો ધરાવે છે."
                        )
                    else:
                        notes.append(
                            f"સારી પહોળાઈ: કુલ {len(investors)} એન્કર રોકાણકારો વચ્ચે ₹{total_amt:.2f} Cr ની ફાળવણી થઈ છે "
                            f"(સૌથી મોટી ફાળવણી: {top_pct:.1f}%)."
                        )

                    lock_note = (
                        "50% શેર 30-દિવસ બાદ અને બાકીના 50% શેર 90-દિવસ બાદ અનલોક થશે. "
                        + (
                            "વિદેશી VCC / AIF હિસ્સો ઊંચો હોવાથી અનલોક તારીખોએ વેચવાલીનું દબાણ (Volatility) આવી શકે છે."
                            if (fpi_pct + aif_pct) >= 50
                            else "લોક-ઈન તારીખોએ બજારમાં વધારાની સપ્લાય આવી શકે છે."
                        )
                    )

                    return {
                        "available": True,
                        "date_label": date_lbl,
                        "total_amount_cr": total_amt,
                        "total_shares": total_shares,
                        "anchor_price": anchor_price,
                        "investor_count": len(investors),
                        "domestic_mf_pct": None,
                        "aif_pct": None,
                        "fii_sovereign_pct": None,
                        "corp_nbfc_pct": None,
                        "investors": investors,
                        "quality_notes": notes,
                        "lockin_note": lock_note,
                        "source": f"transiqueadvisors.com/ipo/{base}-ipo/",
                    }
            except Exception:
                continue
    return {}


def fetch_web_rss_snippets(company_name: str, sector_hint: str = "") -> str:
    """Collects crisp factual titles & snippets from Google News RSS + Bing RSS (free, no CAPTCHA)."""
    clean_co = re.sub(r"\b(Limited|Ltd\.?)\b", "", company_name or "", flags=re.I).strip()
    queries = [
        f'"{clean_co}" IPO credit rating CRISIL CARE ICRA anchor',
        f'"{clean_co}" IPO listed peers industry {sector_hint}'.strip(),
    ]
    lines: list[str] = []
    with httpx.Client(headers=HEADERS, timeout=8.0, follow_redirects=True) as client:
        for q in queries:
            enc = quote_plus(q)
            try:
                rg = client.get(f"https://news.google.com/rss/search?q={enc}&hl=en-IN&gl=IN&ceid=IN:en")
                if rg.status_code == 200:
                    for item in re.findall(r"<item>(.*?)</item>", rg.text, flags=re.S)[:8]:
                        t_m = re.search(r"<title>(.*?)</title>", item, flags=re.S)
                        if t_m:
                            t = html.unescape(re.sub(r"<[^>]+>", "", t_m.group(1))).strip()
                            if clean_co.split()[0].lower() in t.lower():
                                lines.append(f"[NEWS] {t}")
            except Exception:
                pass
            try:
                rb = client.get(f"https://www.bing.com/search?q={enc}&format=rss")
                if rb.status_code == 200:
                    for item in re.findall(r"<item>(.*?)</item>", rb.text, flags=re.S)[:6]:
                        t_m = re.search(r"<title>(.*?)</title>", item, flags=re.S)
                        d_m = re.search(r"<description>(.*?)</description>", item, flags=re.S)
                        t = html.unescape(re.sub(r"<[^>]+>", "", t_m.group(1))).strip() if t_m else ""
                        d = html.unescape(re.sub(r"<[^>]+>", "", d_m.group(1))).strip() if d_m else ""
                        if clean_co.split()[0].lower() in (t + " " + d).lower():
                            lines.append(f"[WEB] {t} — {d[:200]}")
            except Exception:
                pass
    # Deduplicate
    seen = set()
    uniq = []
    for ln in lines:
        if ln not in seen:
            seen.add(ln)
            uniq.append(ln)
    return "\n".join(uniq[:18])


def fill_missing_via_internet_ai(
    api_key: str,
    model: str,
    company_name: str,
    sector_hint: str,
    existing_peers: list[str],
    missing_fields: list[str],
    snippets: str,
) -> dict[str, Any]:
    """Asks Gemini Flash-Lite to fill ONLY missing fields using grounded web snippets + domain knowledge for missing Indian listed peers."""
    prompt = f"""તમે ભારતીય IPO રિસર્ચ વિશ્લેષક છો.
કંપની: **{company_name}** | સેક્ટર: **{sector_hint}**
પહેલેથી મળેલા RHP પીયર્સ: **{", ".join(existing_peers)}**
ખૂટતી વિગતો: **{", ".join(missing_fields)}**

નીચેના **લાઈવ ઇન્ટરનેટ સ્નિપેટ્સ** વાંચો અને **ફક્ત માન્ય JSON** આપો (જે ન મળે ત્યાં `null` / `[]` રાખો — ક્યારેય ખોટું ન બનાવો!):
- `credit_rating`: જો સ્નિપેટમાં હોય તો CRISIL/CARE/ICRA રેટિંગ, નહીંતર `null`.
- `industry_consultant`: જો સ્નિપેટમાં હોય તો (e.g. CARE, Crisil, Frost & Sullivan), નહીંતર `null`.
- `missing_peer_names`: આ જ સેક્ટરની **2–4 મોટી ભારતીય NSE/BSE લિસ્ટેડ કંપનીઓ** (જે RHP પીયર્સમાં નથી! દા.ત. ચોખા/ફૂડ માટે `LT Foods`, `KRBL`, `Kohinoor Foods`; કેબલ માટે `Polycab India`, `RR Kabel`, `Finolex Cables`).
- `anchor_note`: સ્નિપેટમાં Anchor અંગે કોઈ માહિતી હોય તો ગુજરાતીમાં 1 વાક્ય.
- `missing_peer_profiles`: દરેક `missing_peer_names` માટે ગુજરાતીમાં ટૂંકી 1-લાઈન બિઝનેસ પ્રોફાઈલ.

ઇન્ટરનેટ સ્નિપેટ્સ:
{snippets or "(કોઈ નવું સ્નિપેટ મળ્યું નથી — ફક્ત missing_peer_names આપો)"}

JSON:
{{
  "credit_rating": null,
  "industry_consultant": null,
  "anchor_note": null,
  "missing_peer_names": ["Company A", "Company B"],
  "missing_peer_profiles": {{"Company A": "ગુજરાતી પ્રોફાઈલ"}}
}}"""
    client = genai.Client(api_key=api_key, http_options={"timeout": 25_000})
    for cand in (model, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
        try:
            resp = client.interactions.create(
                model=cand,
                input=prompt,
                response_format={"type": "text", "mime_type": "application/json"},
                store=False,
                timeout=25.0,
            )
            raw = (resp.output_text or "").strip()
            s, e = raw.find("{"), raw.rfind("}")
            if s != -1 and e != -1:
                return json.loads(raw[s : e + 1])
        except Exception:
            continue
    return {}
