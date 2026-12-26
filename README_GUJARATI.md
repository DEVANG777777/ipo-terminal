# 🚀 ઓટોમેટિક IPO Research Terminal (Blue / White / Black Edition)

કોઈ પણ **Mainboard** અથવા **SME IPO** નો **DRHP / RHP PDF** અપલોડ કરો — આ ટર્મિનલ **7 Parallel Workers (`Gemini 3.5 Flash-Lite` + `PyMuPDF` + લાઈવ ઇન્ટરનેટ ડેટા + Python ગણતરી એન્જિન + Headless Chrome PDF)** વડે **10-પાનાંનો Blue / White / Black ગુજરાતી રિસર્ચ રિપોર્ટ** ઓટોમેટિક બનાવી આપે છે.

## ✨ મુખ્ય ફીચર્સ
- **2 મોડ — `Fast` & `Deep Forensic`:**
  - **`Fast` મોડ (~45–60s):** 7 સમાંતર Workers + `PyMuPDF find_tables()` Markdown કોષ્ટક + Accounting Cross-Check (~4.2 લાખ chars હાઈ-સિગ્નલ પેકેટ્સ, ઓછો Gemini Quota).
  - **`Deep` મોડ (~90–180s):** Calibrated TOC-guided હાઈ-બજેટ સેક્શન્સ (~6.5–7.5 લાખ chars, 5,500-char પેજ કટ વગર!) + **2-Step Forensic Dossier** (CFO vs PAT, Pre-IPO જમ્પ, RPT, Bank Stock તફાવત — `[p.XX]` પેજ રેફરન્સ સાથે!). *(નોંધ: Free-Tier quota મર્યાદાને કારણે આખો 16–22 લાખ char RHP એક સાથે વાંચવામાં આવતો નથી; મુખ્ય વિભાગો TOC મુજબ પસંદ કરી ઊંડાણપૂર્વક ચકાસાય છે.)*
- **Deterministic Accounting Cross-Check (`accounting_checks.py`):**
  - `PBT − Tax + Associates ≈ PAT`, `Rev − Excise − OpEx ≈ EBITDA`, `EBITDA − D&A − Int + OI ≈ PBT`, `Balance Sheet (Assets = Equity + Liabilities)`, અને **10x Unit Mismatch** ઓટો-ચેક + ખોટું હોય તો ઓટો રી-રીડ! (જો એક પણ આંકડો ચકાસવા લાયક ન હોય તો `ok: false / status: unchecked` બતાવે છે — ખોટું `"OK"` નહીં!)
- **Missing = `NA` (`None`):** કોઈ નાણાકીય લાઈન ન મળે તો `0.0` (ખોટું "Debt-Free") બતાવવાને બદલે **`NA`** બતાવે છે.
- **Security Hardened:** `serve_spa` Path Traversal block, wildcard CORS હટાવ્યું, server restart પછી stuck jobs ઓટો-રિકવર, અને **API Key વગરનું** safe `seed_reports.json` (નવી clone માં તરત જ બધા **6 રિપોર્ટ્સ** UI માં દેખાશે!).
- **Golden Regression Tests:** `cd backend && python tests/golden_rhp_test.py` (4 વાસ્તવિક RHPs પર automated ચકાસણી).
- **ઓટોમેટિક લાઈવ ઇન્ટરનેટ એનરિચમેન્ટ (100% Free Public Sources):**
  - **Groww** (`Price Band`, `Lot Size`, `Issue Size`, `Timeline`, `Subscription Rates`, `Listing Price`)
  - **IPOMaster & safe IPOWatch** (`GMP`, `Est. Listing Price`)
  - **Transique Advisors** (`T-1 Anchor Book`: રોકાણકારો, કેટેગરી, શેર, `₹ Cr`, `%`, અને Red Flag એનાલિસિસ)
  - **Screener.in** (લાઈવ પીયર `MCap`, `P/E`, `P/B`, `EV/EBITDA`, `3Y CAGR`, `D/E` + Missing True Peers)
- **Deterministic SEBI Regex & Python Math Engine:**
  - `₹ Millions` / `₹ Lakhs` / `₹ Crores` ઓટો-ડિટેક્શન, `Pre-IPO Shares`, `QIB/NIB/Retail %`, `Credit Rating`, `Monitoring Agency`, `CAGRs`, `CCC`, `Post-IPO Valuation`, અને **Zero Mental Math Errors**!
- **No-Anchor / SME Support:** `QIB ≤ 5%` હોય ત્યારે પાનું 8 આપોઆપ **`IPO ક્વોટા & ફાળવણી માળખું`** (Donut Chart + sNII/bNII/Retail કોષ્ટક) માં બદલાઈ જાય છે.
- **Exact 10 A4 Pages PDF Export:** Headless Chrome દ્વારા માત્ર ~2–3 સેકન્ડમાં Crisp Gujarati PDF (35+ Anchor Investors માટે `Top 15 + Grouped`).

## 📄 સામેલ 6 IPO રિસર્ચ રિપોર્ટ્સ & RHP PDFs
આ રિપોઝિટરીમાં `backend/data/reports/` (6 વેરિફાઈડ 10-પાનાંના PDF/HTML રિપોર્ટ્સ) અને `backend/data/uploads/` (5 મૂળ RHP PDFs) સામેલ છે:
1. **Oswal Cables Limited** (`demo-oswal-cables-2026` • Mainboard RHP • [oswal_cables_ipo_report.pdf](oswal_cables_ipo_report.pdf))
2. **Carlsberg India Limited** (`backend/data/reports/13080665-..._carlsberg_india_limited.pdf`)
3. **Anjali LabTech Limited** (`backend/data/reports/51edad98-..._anjali_labtech_limited.pdf`)
4. **APPL Containers Limited** (`backend/data/reports/f4a15262-..._appl_containers_limited.pdf`)
5. **Shriram Food Industry Limited** (`backend/data/reports/9090ae05-..._shriram_food_industry_limited.pdf`)
6. **Ujin Pharma Limited** (`backend/data/reports/d07376dc-..._ujin_pharma_limited.pdf`)

*(નોંધ: સુરક્ષા માટે `backend/data/ipo_terminal.db` — જેમાં તમારી `GEMINI_API_KEY` હોય છે — `.gitignore` દ્વારા ક્યારેય upload કરવામાં આવતો નથી.)*

## 🛠️ ઇન્સ્ટોલેશન અને શરૂઆત
1. Backend dependencies ઇન્સ્ટોલ કરો:
   ```bash
   cd backend
   pip install -r requirements.txt
   ```
2. Frontend બિલ્ડ કરો (જરૂર હોય તો):
   ```bash
   cd frontend
   npm install
   npm run build
   ```
3. **`start_terminal.bat`** પર ડબલ-ક્લિક કરો અથવા ચલાવો:
   ```bash
   cd backend
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
4. બ્રાઉઝરમાં **`http://127.0.0.1:8000`** ખોલો અને **`Gemini & સેટિંગ્સ`** માં તમારી **`GEMINI_API_KEY`** સેવ કરો.

## 📁 ફોલ્ડર સ્ટ્રક્ચર
- `backend/` — `FastAPI` + `SQLite` + `PyMuPDF` 5-Packet Extractor + `Live Web Enricher` + `Calculations Engine` + `10-Page HTML/SVG Renderer` + `Chrome PDF Exporter`
- `frontend/` — `React` + `TypeScript` + `Vite` (Blue / White / Black ટર્મિનલ UI)
- `backend/data/reports/` — 6 જનરેટેડ 10-પાનાંના IPO રિસર્ચ રિપોર્ટ્સ (PDF + HTML)
- `backend/data/uploads/` — અપલોડ કરેલ મૂળ RHP PDFs
- `start_terminal.bat` — Windows એક-ક્લિક લોન્ચર
