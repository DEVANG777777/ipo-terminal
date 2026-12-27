# 🚀 ઓટોમેટિક IPO Research Terminal (Blue / White / Black Edition)

કોઈ પણ **Mainboard** અથવા **SME IPO** નો **DRHP / RHP PDF** અપલોડ કરો — આ ટર્મિનલ **7 Parallel Workers (`Gemini 3.5 Flash-Lite` + `PyMuPDF` + લાઈવ ઇન્ટરનેટ ડેટા + Python ગણતરી એન્જિન + Headless Chrome PDF)** વડે **10-પાનાંનો Blue / White / Black ગુજરાતી રિસર્ચ રિપોર્ટ** ઓટોમેટિક બનાવી આપે છે.

## ✨ મુખ્ય ફીચર્સ
- **2 મોડ — `Fast` & `Deep Forensic`:**
  - **`Fast` મોડ (~45–60s):** 7 સમાંતર Workers + `PyMuPDF find_tables()` Markdown કોષ્ટક + Accounting Cross-Check (~4.2 લાખ chars હાઈ-સિગ્નલ પેકેટ્સ, ઓછો Gemini Quota).
  - **`Deep` મોડ (~90–180s):** Calibrated TOC-guided હાઈ-બજેટ સેક્શન્સ (~6.5–7.5 લાખ chars, 5,500-char પેજ કટ વગર!) + **2-Step Forensic Dossier** (CFO vs PAT, Pre-IPO જમ્પ, RPT, Bank Stock તફાવત — `[p.XX]` પેજ રેફરન્સ સાથે!). *(નોંધ: Free-Tier quota મર્યાદાને કારણે આખો 16–22 લાખ char RHP એક સાથે વાંચવામાં આવતો નથી; મુખ્ય વિભાગો TOC મુજબ પસંદ કરી ઊંડાણપૂર્વક ચકાસાય છે.)*
- **Deterministic Accounting Cross-Check (`accounting_checks.py`):**
  - `PBT − Tax + Associates ≈ PAT`, `Rev − Excise − OpEx ≈ EBITDA`, `EBITDA − D&A − Int + OI ≈ PBT`, `Balance Sheet (Assets = Equity + Liabilities)`, અને **10x Unit Mismatch** ઓટો-ચેક + ખોટું હોય તો ઓટો રી-રીડ! (જો એક પણ આંકડો ચકાસવા લાયક ન હોય તો `ok: false / status: unchecked` બતાવે છે — ખોટું `"OK"` નહીં!)
- **Missing = `NA` (`None`):** કોઈ નાણાકીય લાઈન ન મળે તો `0.0` (ખોટું "Debt-Free") બતાવવાને બદલે **`NA`** બતાવે છે.
- **Security Hardened:** `serve_spa` Path Traversal block, wildcard CORS હટાવ્યું, server restart પછી stuck jobs ઓટો-રિકવર, અને **API Key વગરનું** safe `seed_reports.json` (નવી clone માં Oswal Cables demo તરત જ UI માં દેખાશે!).
- **Engine Architecture v2 (6-Step Upgrade):**
  - **Benchmark Suite (`backend/benchmarks/run_benchmark.py`):** Starter cases પર exact field check (`30/30 = 100%`: Oswal demo + 2 synthetic regex/unit/quota fixtures — આ full real-RHP financial extraction accuracy નથી; 10–15 asli RHP financial cases ઉમેરવા બાકી છે).
  - **Evidence / Provenance (`app/provenance.py`):** દરેક મુખ્ય આંકડો/CIN/ISIN ને exact semantic row label + sign-aware `(25.00)` + tight tolerance સાથે cited PDF page પર ચકાસે છે — `Row-Check: X/Y PDF પર મળ્યા` / `Z Unverified` badge Page 3 પર દેખાય છે.
  - **Single Unit Converter (`app/units.py`):** `lakhs`/`millions`/`thousands`/`crores` રૂપાંતરણ એક જ જગ્યાએ; `anchor_max_of_qib_pct` અને `tax_rate_pct` સહિત silent defaults હટાવ્યા.
  - **Dated SEBI Rules (`backend/config/sebi_rules.yaml`):** SME 2-lot rule, Dec 22, 2026 revision નોંધ, anchor thresholds, lock-in days, અને tax rate હવે code બદલ્યા વગર YAML માંથી update કરી શકાય.
  - **Staged Pipeline (`app/pipeline/`):** `extract.json` → `clean.json` → `validate.json` → `calculate.json` → `render.json` local સાચવે છે, અને `POST /api/reports/{id}/rerender` દ્વારા **Gemini ફરી call કર્યા વગર** HTML/PDF re-render થાય છે.
  - **Deterministic Python Scorecard (`app/scorecard.py`):** 5-pillar scores (`Business`, `Cash/Forensic`, `Valuation`, `Anchor`, `BRLM`) fixed Python નિયમોથી ગણાય છે — **એકસરખા input આંકડા** પર દર વખતે exact એકસરખો score મળે છે (Gemini અલગ આંકડો વાંચે તો score બદલાશે).
- **Automated Tests:** `cd backend && python benchmarks/run_benchmark.py`, `python tests/test_architecture_v2.py`, `python tests/golden_rhp_test.py`, અને `python tests/test_parsers_and_api.py`.
- **ઓટોમેટિક લાઈવ ઇન્ટરનેટ એનરિચમેન્ટ (100% Free Public Sources):**
  - **Groww** (`Price Band`, `Lot Size`, `Issue Size`, `Timeline`, `Subscription Rates`, `Listing Price`)
  - **IPOMaster & safe IPOWatch** (`GMP`, `Est. Listing Price`)
  - **Transique Advisors** (`T-1 Anchor Book`: રોકાણકારો, કેટેગરી, શેર, `₹ Cr`, `%`, અને Red Flag એનાલિસિસ)
  - **Screener.in** (લાઈવ પીયર `MCap`, `P/E`, `P/B`, `EV/EBITDA`, `3Y CAGR`, `D/E` + Missing True Peers)
- **Deterministic SEBI Regex & Python Math Engine:**
  - `₹ Millions` / `₹ Lakhs` / `₹ Crores` ઓટો-ડિટેક્શન, `Pre-IPO Shares`, `QIB/NIB/Retail %`, `Credit Rating`, `Monitoring Agency`, `CAGRs`, `CCC`, `Post-IPO Valuation`, અને **Zero Mental Math Errors**!
- **No-Anchor / SME Support:** `QIB ≤ 5%` હોય ત્યારે પાનું 8 આપોઆપ **`IPO ક્વોટા & ફાળવણી માળખું`** (Donut Chart + sNII/bNII/Retail કોષ્ટક) માં બદલાઈ જાય છે.
- **Exact 10 A4 Pages PDF Export:** Headless Chrome દ્વારા માત્ર ~2–3 સેકન્ડમાં Crisp Gujarati PDF (35+ Anchor Investors માટે `Top 15 + Grouped`).

## 📄 સામેલ વેરિફાઈડ ડેમો રિપોર્ટ
આ રિપોઝિટરીમાં ફક્ત **Oswal Cables Limited** નો વેરિફાઈડ 10-પાનાંનો ડેમો રિપોર્ટ સામેલ છે (`oswal_cables_ipo_report.pdf` અને `backend/data/reports/demo-oswal-cables-2026_oswal_cables.*`).
તમે અપલોડ કરેલ નવા DRHP/RHP PDFs (`backend/data/uploads/`) અને નવા જનરેટેડ રિપોર્ટ્સ (`backend/data/reports/`) `.gitignore` દ્વારા ફક્ત તમારા PC પર લોકલ રહેશે — GitHub માં upload નહીં થાય.

*(નોંધ: સુરક્ષા માટે `backend/data/ipo_terminal.db` — જેમાં તમારી `GEMINI_API_KEY` હોય છે — `.gitignore` દ્વારા ક્યારેય upload કરવામાં આવતો નથી.)*

## 🖥️ Windows Desktop App (અલગ App વિન્ડો — બ્રાઉઝર વગર!)
- **`start_desktop.bat`** પર ડબલ-ક્લિક કરો અથવા **Desktop shortcut** બનાવવા એક વાર ચલાવો:
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\create_desktop_shortcut.ps1
  ```
- આનાથી તમારા Desktop પર કસ્ટમ **`IPO Terminal`** આઈકન બની જશે (Unicode/Gujarati Desktop પાથ સાથે પણ કામ કરે છે!).
- App વિન્ડો **`pywebview` (Microsoft Edge WebView2)** માં address bar/tabs વગર ખૂલે છે (`ALLOW_DOWNLOADS` ચાલુ છે જેથી PDF સીધું ડાઉનલોડ થાય), અને **વિન્ડો બંધ કરતાં બેકએન્ડ સર્વર આપમેળે બંધ થઈ જાય છે.** *(WebView2 ન હોય તો આપમેળે Edge/Chrome `--app` મોડમાં ખૂલે છે.)*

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
- `backend/data/reports/` — જનરેટેડ 10-પાનાંના IPO રિસર્ચ રિપોર્ટ્સ (PDF + HTML; GitHub માં ફક્ત Oswal demo)
- `backend/data/uploads/` — અપલોડ કરેલ મૂળ DRHP/RHP PDFs (local only, gitignored)
- `start_terminal.bat` — Windows એક-ક્લિક લોન્ચર
