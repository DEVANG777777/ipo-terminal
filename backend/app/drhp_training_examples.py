"""Curated Golden Few-Shot Training Rules for ANY Indian Mainboard or SME DRHP/RHP.
Teaches Gemini exact SEBI ICDR conventions across ALL sectors:
  Manufacturing, Food/Agro, Pharma, IT/SaaS, NBFC/Banking, EPC/Infra, Retail, Energy, Chemicals.
"""
from __future__ import annotations

UNIVERSAL_UNIT_TRAINING = """
=== CRITICAL TRAINING RULES (INDIAN SEBI DRHP/RHP) ===
1. **UNIT CONVERSION (ZERO MISTAKES!):**
   - આ દસ્તાવેજમાં મુખ્ય નાણાકીય યુનિટ detected છે: **{financial_unit}** (÷ `{divisor}` કરીને ₹ કરોડમાં મૂકો!).
   - ચેક કરો: જો કોષ્ટકના મથાળે `(₹ in millions)` હોય તો `÷ 10` → Cr. `(₹ in lakhs)` હોય તો `÷ 100` → Cr. `(₹ in crores)` હોય તો × `1` → Cr. `(₹ in thousands)` હોય તો `÷ 10000` → Cr.
   - **કૌંસવાળા આંકડા** `(525.01)` = **નેગેટિવ `-525.01`** (ખાસ કરીને CFO, FCF, Loss, Change in Inventory!).
   - **Shares vs Rupees:** `fresh_issue_cr`, `ofs_amount_cr`, `total_issue_cr` = **ફક્ત ₹ કરોડ રકમ**; `Up to 2,12,00,000 Equity Shares` = **`fresh_shares_cr: 2.12`** (ક્યારેય ₹2.12 Cr ન લખો!).

2. **MULTI-SECTOR ADAPTATION (કોઈ પણ ઇન્ડસ્ટ્રી માટે યોગ્ય KPIs!):**
   - Manufacturing / Cables / Agro / Chemicals / Pharma: Capacity Utilization (%), Plant-wise mix, Top 1/5/10 Customer & Supplier %, Imported RM %, Repeat Customer %.
   - IT / SaaS / Digital / BPO: Attrition %, Revenue/Employee, Export % (US/EU), Top Client %, Recurring/ARR %, Utilization %.
   - NBFC / MFI / Banking / HFC: AUM, NIM %, GNPA / NNPA %, CAR %, Credit Cost %, Cost-to-Income %.
   - EPC / Infra / Defence / Railways: Order Book (₹ Cr), Order Book-to-Revenue ratio (x), Bid Win Rate %, Govt vs Private %.
   - Retail / Consumer / D2C / Hospitals: Store/Bed Count, SSSG %, ARPOB / Occupancy %, Inventory Turnover.
   - જો કોઈ સેક્ટરમાં Capacity લાગુ ન પડે (દા.ત. IT/NBFC), તો `capacity_rows: []` રાખીને `kpis.sector_kpis` માં એ સેક્ટરના 4 સાચા KPIs ભરો!

3. **GOLDEN MICRO-EXAMPLE (Ind AS / Restated Statement Mapping):**
   - `Revenue from Operations` = line "Revenue from operations" (Other income અલગ રાખો!).
   - `COGS` = `Cost of materials consumed` + `Purchases of stock-in-trade` + `Changes in inventories` (+ direct manufacturing exp if reported).
   - `EBITDA` = `PBT + Finance Costs + Depreciation & Amortisation - Other Income` (જો Restated KPI ટેબલમાં સીધું EBITDA હોય તો તે જ લો!).
   - `Net Worth` = `Total Equity` (`Equity share capital + Other equity`).
   - `Total Debt` = `Non-current borrowings + Current borrowings` (Lease liabilities અલગ).
   - `Cash & Bank` = `Cash and cash equivalents + Bank balances other than cash and cash equivalents` (margin FDs સહિત!).
   - `Capex` = Cash Flow Investing activities માંથી `Purchase of PPE / CWIP / Intangibles` (હકારાત્મક સંખ્યા તરીકે!).

4. **SME vs MAINBOARD RULES:**
   - Mainboard Reg 6(1): `50% QIB / 15% NIB / 35% Retail`. Reg 6(2): `75% / 15% / 10%`. Custom (e.g. `1% QIB / 29% NIB / 70% Retail`) — Python regex થી નક્કી થયેલ exact ક્વોટા વાપરો!
   - SME IPO (NSE Emerge / BSE SME): Fixed price અથવા Book built, Market Maker portion, ઉચ્ચ Lot Size (₹1–2 લાખ+ મિનિમમ) — બધું exact PDF મુજબ!
"""


def format_training_block(facts: dict) -> str:
    return UNIVERSAL_UNIT_TRAINING.format(
        financial_unit=facts.get("financial_unit", "unknown"),
        divisor=facts.get("financial_unit_divisor", 1.0),
    )
