"""Pre-seeds the verified Oswal Cables Limited 10-page report into SQLite on first launch.
Ensures the Terminal opens immediately with a complete Blue/White/Black working example.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from .calculations import compute_all_metrics
from .config import PROJECT_ROOT, REPORTS_DIR
from .database import create_report_job, get_report, get_setting, set_setting, update_report
from .report_renderer import render_report_html
from .schema import IPOReportData

DEMO_ID = "demo-oswal-cables-2026"


def get_oswal_seed_data() -> dict:
    return {
        "snapshot": {
            "company_name_gu": "ઓસ્વાલ કેબલ્સ લિમિટેડ",
            "company_name_en": "Oswal Cables Limited",
            "subtitle_gu": "હાઈ-વોલ્ટેજ કંડક્ટર્સ (765 kV સુધી) અને લો-વોલ્ટેજ પાવર કેબલ્સ (1.1 kV સુધી) • જયપુર, રાજસ્થાન (સ્થાપના 1971)",
            "category": "Mainboard",
            "document_type": "RHP",
            "report_date_gu": "રિપોર્ટ તારીખ: 25 ડિસેમ્બર 2026",
            "doc_ref_note": "RHP: 21 ડિસે 2026 (549 પાનાં)",
            "cin": "U31300RJ1971PLC001375",
            "isin": "INE2HP101027",
            "exchange": "NSE (Designated) & BSE",
            "face_value": 5.0,
            "price_band_low": 100.0,
            "price_band_high": 106.0,
            "lot_size": 141,
            "pre_ipo_shares_cr": 18.90,
            "fresh_issue_cr": 300.0,
            "ofs_shares_cr": 1.2736,
            "ofs_amount_cr": 135.0,
            "total_issue_cr": 435.0,
            "paid_up_capital_cr": 94.50,
            "qib_pct": 50.0,
            "nib_pct": 15.0,
            "retail_pct": 35.0,
            "anchor_max_of_qib_pct": 60.0,
            "brlm_name": "Pantomath Capital Advisors",
            "registrar_name": "MUFG Intime India Pvt Ltd",
            "auditor_name": "Vikas Jain & Associates",
            "monitoring_agency": "Crisil Ratings Limited",
            "industry_consultant": "Frost & Sullivan / D&B",
            "credit_rating": "CRISIL BBB+/Pos | A2",
            "pre_ipo_secondary_note": "7.0% @ ₹106 (₹140 Cr, 11 Dec'26)",
            "gmp_value": 5.47,
            "gmp_text": "~₹5.47 (+5.2%)",
            "subscription_status_gu": "હજુ IPO ઓપન થયો નથી (ઓપન: 28 ડિસે 2026)",
            "timeline": [
                {"date": "24 ડિસે 2026", "label": "એન્કર ✓", "active": False},
                {"date": "28 ડિસે 2026", "label": "IPO ઓપન", "active": True},
                {"date": "30 ડિસે 2026", "label": "IPO ક્લોઝ", "active": True},
                {"date": "31 ડિસે 2026", "label": "એલોટમેન્ટ", "active": False},
                {"date": "1 જાન્યુ 2027", "label": "રિફંડ/ડિમેટ", "active": False},
                {"date": "4 જાન્યુ 2027", "label": "લિસ્ટિંગ", "active": False},
            ],
            "allotment_date_iso": "2026-12-31",
        },
        "business": {
            "verticals": [
                {"title": "મેન્યુફેક્ચરિંગ", "share_pct": 87.0, "revenue_cr": 562.69, "description": "765 kV HV Conductors (ACSR, ACFR w/ Tokyo Rope MoU), LV Cables, RDSO રેલ્વે કેબલ", "tone": "blue"},
                {"title": "ટ્રેડિંગ (RM)", "share_pct": 6.2, "revenue_cr": 40.33, "description": "એલ્યુમિનિયમ/કોપર કાચા માલનો આર્બિટ્રેજ ટ્રેડિંગ બિઝનેસ (FY25: ₹90.05 Cr)", "tone": "black"},
                {"title": "EPC ટર્નકી", "share_pct": 5.0, "revenue_cr": 32.50, "description": "પાવર T&D ટર્નકી પ્રોજેક્ટ્સ (FY24: ₹0 થી સતત વધારો)", "tone": "blue"},
                {"title": "રિન્યુએબલ & BESS", "share_pct": None, "revenue_cr": None, "description": "વિન્ડ 4 MW + સોલાર 7.5 MW (~278% પાવર). નવું: 100 MW BESS (પૂર્વ અનુભવ નથી - RF 23)", "tone": "red"},
            ],
            "rev_mix_headers": ["H1 FY27 (6M)", "FY26", "FY25", "FY24"],
            "rev_mix_rows": [
                {"label": "મેન્યુફેક્ચરિંગ", "vals": ["₹562.69 (87.0%)", "₹519.66 (84.5%)", "₹519.90 (82.5%)", "₹432.06 (88.6%)"], "badge": "મજબૂત", "badge_tone": "green", "is_total": False},
                {"label": "ટ્રેડિંગ + EPC + અન્ય", "vals": ["₹84.15 (13.0%)", "₹95.11 (15.5%)", "₹110.52 (17.5%)", "₹55.69 (11.4%)"], "badge": "EPC ↑", "badge_tone": "blue", "is_total": False},
                {"label": "કુલ ઓપરેટિંગ આવક", "vals": ["₹646.84", "₹614.77", "₹630.42", "₹487.75"], "badge": "H1 ઉછાળો!", "badge_tone": "amber", "is_total": True},
                {"label": "એક્સપોર્ટ (24 દેશો)", "vals": ["₹432.90 (66.9%)", "₹249.35 (40.6%)", "₹218.93 (34.7%)", "₹268.56 (55.1%)"], "badge": "US 71.3%!", "badge_tone": "red", "is_total": False},
                {"label": "ડોમેસ્ટિક (20 રાજ્યો)", "vals": ["₹213.94 (33.1%)", "₹365.42 (59.4%)", "₹411.49 (65.3%)", "₹219.19 (44.9%)"], "badge": "RJ/UP/GJ", "badge_tone": "blue", "is_total": False},
            ],
            "rev_mix_ref": "RHP p.251–273",
            "geo_note": "H1માં US હિસ્સો ₹308.85 Cr!",
            "geo_mix": [
                {"period": "FY24", "export_pct": 55.1, "domestic_pct": 44.9},
                {"period": "FY25", "export_pct": 34.7, "domestic_pct": 65.3},
                {"period": "FY26", "export_pct": 40.6, "domestic_pct": 59.4},
                {"period": "H1 FY27", "export_pct": 66.9, "domestic_pct": 33.1},
            ],
            "top1_customer_pct": 21.6,
            "top5_customer_pct": 58.1,
            "top10_customer_pct": 78.8,
            "repeat_customer_pct": 79.3,
            "top10_supplier_pct": 84.8,
            "imported_rm_pct": 44.7,
            "capacity_note": "ડૅશ્ડ લાઈન = 85% બેન્ચમાર્ક",
            "capacity_rows": [
                {"unit_name": "જયપુર-I કેબલ", "capacity_label": "(28,200 → 1,46,200 KMPA!)", "prev_fy_label": "FY26", "prev_fy_pct": 40.3, "latest_label": "H1", "latest_pct": 87.2},
                {"unit_name": "જયપુર-I કંડક્ટર", "capacity_label": "(23,000 MTPA, +5k Mar'26)", "prev_fy_label": "FY26", "prev_fy_pct": 51.7, "latest_label": "H1", "latest_pct": 81.7},
                {"unit_name": "મેડક કંડક્ટર", "capacity_label": "(5,000 MTPA, તેલંગાણા)", "prev_fy_label": "FY26", "prev_fy_pct": 93.6, "latest_label": "H1", "latest_pct": 87.2},
            ],
            "objects": [
                {"title": "જયપુર Unit-II Capex", "amount_cr": 178.74, "share_pct": 59.6, "detail": "Yes Bank Bridge Loan ₹108.88 Cr + બાકી Capex ₹69.86 Cr. COD: 31 માર્ચ 2027. (Bank Appraisal નથી - RF 38)", "color": "#0A0F1C"},
                {"title": "દેવું ચૂકવણી (Object 2)", "amount_cr": 48.00, "share_pct": 16.0, "detail": "₹59.47 Cr લોન પૂલ (7.35%–9.75%) માંથી ચૂકવણી", "color": "#1D4ED8"},
                {"title": "GCP & ઓફર ખર્ચ", "amount_cr": 73.26, "share_pct": 24.4, "detail": "GCP ≤25% of Gross Proceeds", "color": "#60A5FA"},
            ],
            "shareholding": {
                "promoter_pre_pct": 60.75,
                "pg_pre_pct": 32.26,
                "public_pre_pct": 6.99,
                "promoter_post_pct": 52.83,
                "pg_post_pct": 22.21,
                "public_post_pct": 24.96,
                "promoters_summary": [
                    "પુનીત તલેરા (Chairman & WTD, 40) — 17+ વર્ષ અનુભવ",
                    "ગૌરવ તલેરા (MD, 35, UC Berkeley) — 10+ વર્ષ અનુભવ",
                    "નોંધ: કોઈ ડિરેક્ટરને લિસ્ટેડ કંપનીનો પૂર્વ અનુભવ નથી (RF 40).",
                ],
            },
            "order_book_note": "ઓર્ડર બુક RHP માં જાહેર કરવામાં આવી નથી (NA). પબ્લિક સેક્ટર ટેન્ડર હિસ્સો FY24ના 40.9% થી ઘટીને H1FY27માં 17.6% રહ્યો (સફળતા દર: H1 30.2%, FY26 14.5%).",
        },
        "financials": {
            "basis_note": "H1/FY26 Consol | FY25/24 Standalone • RHP p.76–78",
            "periods": [
                {"label": "H1 FY27", "days": 183, "is_stub": True, "revenue_cr": 646.84, "other_income_cr": 10.26, "cogs_cr": 473.87, "employee_cr": 8.44, "other_exp_cr": 97.12, "ebitda_cr": 67.42, "da_cr": 2.83, "finance_cost_cr": 15.47, "pbt_cr": 59.38, "tax_cr": 15.15, "pat_cr": 44.23, "net_worth_cr": 181.77, "total_debt_cr": 314.13, "cash_and_bank_cr": 18.54, "total_assets_cr": 806.80, "inventories_cr": 69.68, "receivables_cr": 370.04, "payables_cr": 212.57, "lc_acceptances_cr": 157.10, "cfo_cr": 7.10, "capex_cr": 65.08, "roe_reported_pct": 24.33, "roce_reported_pct": 13.53, "fixed_asset_turnover": 10.31, "current_ratio": 1.14, "dscr": 3.02},
                {"label": "FY26", "days": 365, "is_stub": False, "revenue_cr": 614.77, "other_income_cr": 11.70, "cogs_cr": 491.82, "employee_cr": 13.83, "other_exp_cr": 52.15, "ebitda_cr": 56.97, "da_cr": 4.80, "finance_cost_cr": 23.61, "pbt_cr": 40.25, "tax_cr": 11.32, "pat_cr": 28.93, "net_worth_cr": 137.45, "total_debt_cr": 233.32, "cash_and_bank_cr": 29.18, "total_assets_cr": 571.66, "inventories_cr": 89.66, "receivables_cr": 230.51, "payables_cr": 163.43, "lc_acceptances_cr": 106.89, "cfo_cr": -52.50, "capex_cr": 61.59, "roe_reported_pct": 21.05, "roce_reported_pct": 15.27, "fixed_asset_turnover": 9.74, "current_ratio": 1.09, "dscr": 0.90},
                {"label": "FY25", "days": 365, "is_stub": False, "revenue_cr": 630.42, "other_income_cr": 8.47, "cogs_cr": 527.45, "employee_cr": 11.99, "other_exp_cr": 37.36, "ebitda_cr": 53.63, "da_cr": 3.53, "finance_cost_cr": 18.74, "pbt_cr": 39.84, "tax_cr": 10.07, "pat_cr": 29.77, "net_worth_cr": 108.58, "total_debt_cr": 118.43, "cash_and_bank_cr": 23.93, "total_assets_cr": 342.50, "inventories_cr": 44.35, "receivables_cr": 123.11, "payables_cr": 96.62, "lc_acceptances_cr": 65.59, "cfo_cr": 49.22, "capex_cr": 11.97, "roe_reported_pct": 27.42, "roce_reported_pct": 24.67, "fixed_asset_turnover": 17.99, "current_ratio": 1.13, "dscr": 1.27},
                {"label": "FY24", "days": 365, "is_stub": False, "revenue_cr": 487.75, "other_income_cr": 16.71, "cogs_cr": 393.12, "employee_cr": 9.66, "other_exp_cr": 50.69, "ebitda_cr": 34.28, "da_cr": 2.40, "finance_cost_cr": 16.28, "pbt_cr": 32.31, "tax_cr": 5.57, "pat_cr": 26.74, "net_worth_cr": 78.95, "total_debt_cr": 104.34, "cash_and_bank_cr": 12.55, "total_assets_cr": 304.73, "inventories_cr": 22.18, "receivables_cr": 164.00, "payables_cr": 100.09, "lc_acceptances_cr": 47.02, "cfo_cr": 16.81, "capex_cr": 12.63, "roe_reported_pct": 33.87, "roce_reported_pct": 18.67, "fixed_asset_turnover": 14.99, "current_ratio": 1.06, "dscr": 2.04},
            ],
            "footnote": "*FY24માં ₹9.83 Cr એક વખતનો PPE વેચાણ નફો (PBTના 30.4%). H1 FY27માં US DDP C&F ખર્ચ ₹70.06 Cr. વ્યાજ કેપિટલાઈઝ (Note 31): H1 ₹3.13 Cr | FY26 ₹0.53 Cr.",
            "nov_debt_note": "30 નવે 2026 Indebtedness: Fund-Based ₹257.64 Cr | Non-Fund ₹228.13 Cr",
            "red_flags": [
                {"badge": "RED FLAG 1 • કેશ", "title": "નબળું CFO/PAT (15.9%)", "body": "FY24–H1FY27 સંચિત CFO ₹20.63 Cr vs PAT ₹129.67 Cr. FY26 CFO −₹52.50 Cr. Receivables ₹370 Cr અને LC Acceptances ₹157.1 Cr.", "tone": "red"},
                {"badge": "RED FLAG 2 • જમ્પ", "title": "H1 FY27 વિન્ડો ડ્રેસિંગ?", "body": "FY25→26માં આવક −2.5%, PAT −2.8% ઘટ્યા, પણ H1FY27 (6 માસ) માં જ PAT FY26નો 152.9%! US ઓર્ડર ટકાઉપણું H2FY27માં ખબર પડશે.", "tone": "red"},
                {"badge": "WATCH • ફોરેક્સ/OI", "title": "Other Income & Forex", "body": "ફોરેક્સ ગેઈન PBTના 15.6% (H1: ₹9.25 Cr) અને 21.3% (FY26: ₹8.57 Cr). FY24માં ₹9.83 Cr PPE ગેઈન.", "tone": "amber"},
            ],
        },
        "kpis": {
            "sector_kpis": [
                {"label": "ઓપરેટિંગ યુનિટ્સ", "value": "2 → 3", "note": "જયપુર-I, મેડક + Unit-II (Mar'27)", "tint": "blue"},
                {"label": "કેબલ ક્ષમતા (KMPA)", "value": "+418%", "note": "28,200 → 1,46,200 KMPA (5.2×)", "tint": "blue"},
                {"label": "એલ્યુમિનિયમ ભાવ", "value": "$1,978 → $3,031", "note": "પ્રતિ ટન (2020 → Oct 2026)", "tint": "white"},
                {"label": "કોપર ભાવ", "value": "$7,749 → $12,343", "note": "પ્રતિ ટન (2020 → Dec 2026)", "tint": "white"},
            ],
            "wc_note": "Payable Days માં LC Acceptances (₹157.10 Cr = 73.9% of Payables) સામેલ છે — LC વગરનો વાસ્તવિક કેશ સાઈકલ વધુ લાંબો છે.",
            "kpi_footnote": "*H1 FY27 ROE/ROCE non-annualized. EPS Pre-IPO 18.90 Cr શેર આધારે.",
        },
        "industry": {
            "source_note": "Frost & Sullivan, 16 Dec 2026 (RHP p.211–241)",
            "unit_label": "₹ હજાર કરોડ",
            "global_note": "(Global T&D: $52.5B → $64.9B, 5.4% CAGR)",
            "tam_bars": [
                {"name": "India T&D Conductor", "base_label": "₹16.9k", "base_val": 16.907, "forecast_label": "₹21.1k", "forecast_val": 21.116, "cagr_pct": 5.71, "highlight": False},
                {"name": "India Power Cables", "base_label": "₹30.3k", "base_val": 30.294, "forecast_label": "₹58.3k", "forecast_val": 58.312, "cagr_pct": 17.79, "highlight": True},
                {"name": "India Wires & Cables", "base_label": "₹99.0k", "base_val": 99.0, "forecast_label": "₹188.1k", "forecast_val": 188.104, "cagr_pct": 17.41, "highlight": True},
            ],
            "drivers": [
                {"headline": "₹9.15 લાખ Cr", "detail": "NEP ટ્રાન્સમિશન પ્લાન (FY32 સુધી)", "tint": "blue"},
                {"headline": "₹3.04 લાખ Cr", "detail": "RDSS સ્કીમ (માર્ચ 2028 સુધી)", "tint": "blue"},
                {"headline": "500 GW", "detail": "રિન્યુએબલ લક્ષ્ય 2030 & China+1", "tint": "white"},
                {"headline": "₹2.93 લાખ Cr", "detail": "રેલ્વે Capex FY27 + ડેટા સેન્ટર", "tint": "white"},
            ],
            "rhp_peer_pe_low": 19.4,
            "rhp_peer_pe_high": 63.8,
            "rhp_peer_pe_avg": 36.1,
            "live_peer_pe_avg": 28.4,
            "live_ev_ebitda_range": "~10.9x – 24.5x",
            "live_pb_range": "~1.6x – 8.4x",
            "seasonality_warning": "H1 FY27 પરનો 26.0x P/E માત્ર ત્યારે જ યોગ્ય ગણાય જો H2 FY27 માં પણ US નિકાસની એ જ ગતિ જળવાઈ રહે.",
        },
        "peers": {
            "rhp_ref": "RHP p.144, 147 + Live Dec 2026 Market Data",
            "peers": [
                {"name": "Dynamic Cables", "ticker_note": "NSE: DYCL ★", "live_mcap_cr": "₹1,563 Cr", "fy_rev_cr": "₹1,198 Cr", "cagr_text": "24.9% / 49.5%", "margins_text": "10.8% / 7.0%", "roe_roce_text": "18.5% / 25.1%", "de_ratio": "0.09x", "de_tone": "green", "rhp_pe": "19.37x", "live_pe": 16.7, "live_pe_text": "~16.7x", "live_pe_tone": "green", "ev_ebitda": "~10.9–11.2x", "pb_ratio": "~3.2x", "is_outlier": False, "is_closest": True},
                {"name": "Universal Cables", "ticker_note": "UNIVCABLES", "live_mcap_cr": "₹3,487 Cr", "fy_rev_cr": "₹3,023 Cr", "cagr_text": "22.3% / 22.8%", "margins_text": "8.6% / 5.4%", "roe_roce_text": "8.6% / 7.2%", "de_ratio": "0.62x", "de_tone": "plain", "rhp_pe": "22.84x", "live_pe": 16.1, "live_pe_text": "~16.1x", "live_pe_tone": "green", "ev_ebitda": "~17.1x", "pb_ratio": "~1.6–1.7x", "is_outlier": False, "is_closest": False},
                {"name": "Diamond Power", "ticker_note": "(Outlier)", "live_mcap_cr": "₹23,797 Cr", "fy_rev_cr": "₹1,910 Cr", "cagr_text": "135.9 / 204.8%", "margins_text": "11.7% / 8.3%", "roe_roce_text": "−26.2% / 10.6%", "de_ratio": "−4.19x", "de_tone": "plain", "rhp_pe": "140.1x", "live_pe": 89.5, "live_pe_text": "~89.5–90.8x", "live_pe_tone": "red", "ev_ebitda": "~77.7x", "pb_ratio": "~31–33x", "is_outlier": True, "is_closest": False},
                {"name": "Apar Industries", "ticker_note": "APARINDS", "live_mcap_cr": "~₹67,000 Cr", "fy_rev_cr": "₹22,902 Cr", "cagr_text": "19.1% / 8.8%", "margins_text": "8.2% / 4.3%", "roe_roce_text": "18.1% / 31.2%", "de_ratio": "0.16x", "de_tone": "plain", "rhp_pe": "63.80x", "live_pe": 48.6, "live_pe_text": "~48.6x", "live_pe_tone": "plain", "ev_ebitda": "~20.1–24.5x", "pb_ratio": "~7.9x", "is_outlier": False, "is_closest": False},
                {"name": "KEI Industries", "ticker_note": "KEI", "live_mcap_cr": "~₹33–35K Cr", "fy_rev_cr": "₹11,748 Cr", "cagr_text": "20.3% / 25.8%", "margins_text": "10.5% / 7.7%", "roe_roce_text": "13.8% / 21.3%", "de_ratio": "0.03x", "de_tone": "green", "rhp_pe": "38.56x", "live_pe": 32.0, "live_pe_text": "~32.0–33.1x", "live_pe_tone": "plain", "ev_ebitda": "~23.5–24.1x", "pb_ratio": "~4.7–5.0x", "is_outlier": False, "is_closest": False},
            ],
            "missing_peers": [
                {"name": "Polycab India", "live_mcap": "₹1.06–1.10L Cr", "live_pe": "~33.6–35.0x", "ev_ebitda": "~22.8–24.1x", "pb_ratio": "~8.2–8.4x", "profile": "માર્કેટ લીડર (W&C + FMEG)"},
                {"name": "RR Kabel", "live_mcap": "₹17.5–18K Cr", "live_pe": "~26.5–34.7x", "ev_ebitda": "~20.4–22.5x", "pb_ratio": "~3.6–5.9x", "profile": "મજબૂત B2C વાયર્સ બ્રાન્ડ"},
                {"name": "Finolex Cables", "live_mcap": "₹15.0–15.3K Cr", "live_pe": "~17.1–21.4x", "ev_ebitda": "~13.7–15.0x", "pb_ratio": "~2.4x", "profile": "દેવામુક્ત લેગસી પ્લેયર"},
                {"name": "Paramount Comm.", "live_mcap": "₹1,800+ Cr", "live_pe": "~25.5x", "ev_ebitda": "~8.1–14.5x", "pb_ratio": "~2.0x", "profile": "પાવર, ટેલિકોમ & રેલ્વે કેબલ્સ"},
            ],
            "head_to_head": {
                "peer_name": "Dynamic Cables (DYCL)",
                "oswal_lines": ["FY26 આવક: ₹615 Cr", "2Y PAT CAGR: 4.0%", "D/E: 1.70x (Post ~0.3x)", "Export: 24 દેશો (US 71%!)", "લાઈવ P/E: 79.6x FY26 / 26.0x H1", "EV/EBITDA: 42.9x FY26 / 18.1x H1"],
                "peer_lines": ["FY26 આવક: ₹1,198 Cr (બમણી!)", "2Y PAT CAGR: 49.5%", "D/E: 0.09x (લગભગ દેવામુક્ત)", "Export: 43+ દેશો (3→4 પ્લાન્ટ્સ)", "લાઈવ P/E: ~16.7x TTM", "EV/EBITDA: ~10.9–11.2x"],
                "conclusion": "બમણું કદ, શ્રેષ્ઠ CAGR અને દેવામુક્ત બેલેન્સ શીટ હોવા છતાં Dynamic Cables ~16.7x પર ટ્રેડ થાય છે — એટલે ઓસ્વાલની ₹106 પ્રાઈસિંગ સ્પષ્ટપણે આક્રમક છે.",
            },
            "transparency_note": "RHP P/E 17 Dec 2026 ના ભાવ & FY26 EPS આધારિત છે, જ્યારે લાઈવ P/E TTM કમાણી આધારિત છે.",
        },
        "moat_risks": {
            "moats": [
                {"code": "M1", "title": "55 વર્ષનો વારસો & પ્રી-ક્વોલિફિકેશન", "body": "1971 થી કાર્યરત; 765 kV HV કંડક્ટર્સ, RDSO-માન્ય રેલ્વે કેબલ્સ અને Tokyo Rope (Japan) સાથે ACFR MoU.", "tone": "blue"},
                {"code": "M2", "title": "~278% કેપ્ટિવ ગ્રીન પાવર ફાયદો", "body": "પોતાના વિન્ડ (4 MW) અને સોલાર પ્લાન્ટ્સ પોતાની વીજળી જરૂરિયાતના ~278% ઉત્પાદન કરે છે.", "tone": "blue"},
                {"code": "M3", "title": "High Repeat Customer Ratio (78–84%)", "body": "200+ cumulative ગ્રાહકો અને 24 દેશોમાં એક્સપોર્ટ હાજરી.", "tone": "black"},
                {"code": "M4", "title": "5× ક્ષમતા + દેવું ઘટાડો (Post-IPO)", "body": "₹300 Cr Fresh Issueથી D/E 1.73x → ~0.21–0.33x અને કેબલ ક્ષમતા 28,200 → 1,46,200 KMPA.", "tone": "black"},
                {"code": "M5", "title": "માર્કી સંસ્થાકીય વિશ્વાસ (@₹106)", "body": "ValueQuest & Malabar એ 11 Dec'26ના ₹106 પર ₹140 Cr રોક્યા અને એન્કર બુકમાં ફરી ભાગ લીધો.", "tone": "green"},
            ],
            "risks": [
                {"code": "R1", "title": "બેંક સ્ટોક-સ્ટેટમેન્ટ તફાવત: ₹105.15 Cr!", "body": "Note 35.13a (Sep 30, 2026): Payables બુક્સમાં ₹186.30 Cr vs બેંકમાં ₹291.46 Cr. Receivablesમાં +₹27.77 Cr તફાવત.", "tone": "red"},
                {"code": "R2", "title": "US એક્સપોર્ટ, ટેરિફ & DRI કસ્ટમ્સ", "body": "H1FY27 આવકના ~48% નોર્થ અમેરિકાથી. IEEPA ટેરિફ રિફંડ ₹5.24 Cr EoMમાં. Oct'26 DRI સમન્સ (₹0.24 Cr ફ્રોઝન).", "tone": "red"},
                {"code": "R3", "title": "ગ્રાહક/સપ્લાયર કેન્દ્રિતતા & ઓર્ડર બુક NA", "body": "Top-10 ગ્રાહકો 78.8%, Top-10 સપ્લાયર્સ 84.8%; લોંગ-ટર્મ કોન્ટ્રાક્ટ નથી અને ઓર્ડર બુક NA.", "tone": "red"},
                {"code": "R4", "title": "જૂના RoC ફાઈલિંગ & કમ્પ્લાયન્સ ખામીઓ", "body": "1971–2009 RoC / CRA (2011–17) ગાયબ (RF 15). GST વિલંબ (FY26 ₹6.78 Cr). જેસલમેર લીઝ 2023થી એક્સપાયર.", "tone": "amber"},
                {"code": "R5", "title": "RPT & કોન્ફ્લિક્ટ ઓફ ઇન્ટરેસ્ટ", "body": "5 PG કંપનીઓ રિન્યુએબલમાં નોન-કમ્પીટ વગર (RF 54); પર્સનલ ગેરંટી ₹643.57 Cr.", "tone": "amber"},
                {"code": "R6", "title": "અનુભવ વગરનો 100 MW BESS પ્રોજેક્ટ", "body": "બાદનુ, બીકાનેર BESS માટે ₹10.40 Cr પરફોર્મન્સ સિક્યોરિટી, શૂન્ય પૂર્વ અનુભવ (RF 23).", "tone": "amber"},
                {"code": "R7", "title": "ઓડિટ નોટ & ન્યાયિક વિવાદો", "body": "FY24 ₹4.60 Cr બેડ ડેટ્સ રાઈટ-ઓફ; RSEB/RRVPNL HC અપીલ ($151,215; 17 Jan 2027).", "tone": "slate"},
            ],
            "liabilities": [
                {"label": "Contingent Liabilities", "amount_cr": 2.68, "pct_of_nw": 1.47, "note": "નિયંત્રણમાં ✓", "color": "#059669"},
                {"label": "Direct + Indirect Tax કેસ", "amount_cr": 3.66, "pct_of_nw": 2.01, "note": "2 Direct + 2 Indirect", "color": "#3B82F6"},
                {"label": "Capital Commitments", "amount_cr": 53.23, "pct_of_nw": 29.29, "note": "Unit-II Capex", "color": "#1D4ED8"},
                {"label": "Outstanding BGs / LCs", "amount_cr": 119.93, "pct_of_nw": 65.98, "note": "Off-BS નોન-ફંડ", "color": "#0A0F1C"},
            ],
            "promoter_check_note": "પ્રમોટર્સ અથવા ડિરેક્ટર્સ સામે કોઈ ક્રિમિનલ કેસ કે SEBI કાર્યવાહી નથી. 3 struck-off કંપની લિંક્સ RHP (p.452) માં જાહેર કર્યા છે.",
        },
        "anchor": {
            "available": True,
            "date_label": "Anchor Book • 24 Dec 2026",
            "total_amount_cr": 130.50,
            "total_shares": 12311365,
            "anchor_price": 106.0,
            "investor_count": 7,
            "domestic_mf_pct": 53.64,
            "aif_pct": 42.15,
            "fii_sovereign_pct": 0.0,
            "corp_nbfc_pct": 4.22,
            "investors": [
                {"name": "Aditya Birla Sun Life MF (Small Cap Fund)", "category": "Domestic MF", "shares": 3301797, "amount_cr": 35.0, "share_pct": 26.82, "note": ""},
                {"name": "Bandhan MF (Large & Mid Cap Fund)", "category": "Domestic MF", "shares": 3301797, "amount_cr": 35.0, "share_pct": 26.82, "note": ""},
                {"name": "Carnelian Private Growth & Innovation Fund", "category": "Domestic AIF", "shares": 2358507, "amount_cr": 25.0, "share_pct": 19.16, "note": ""},
                {"name": "VQ Fastercap Fund II", "category": "Domestic AIF", "shares": 943431, "amount_cr": 10.0, "share_pct": 7.66, "note": "Pre-IPO"},
                {"name": "Malabar Midcap Fund", "category": "Domestic AIF", "shares": 943431, "amount_cr": 10.0, "share_pct": 7.66, "note": "Pre-IPO"},
                {"name": "Nuvama Crossover Opportunities Series IIIB", "category": "Domestic AIF", "shares": 943431, "amount_cr": 10.0, "share_pct": 7.66, "note": ""},
                {"name": "Gagandeep Credit Capital Pvt Ltd", "category": "Corporate / NBFC", "shares": 518971, "amount_cr": 5.5, "share_pct": 4.22, "note": ""},
            ],
            "quality_notes": [
                "Domestic MF હિસ્સો 53.64% છે (40–60%+ ગોલ્ડન બેન્ચમાર્ક!) — ABSL & Bandhan MF જેવા મજબૂત નામો.",
                "ValueQuest અને Malabar એ 11 Dec'26ના ₹106 પર ખરીદી કરી અને એન્કરમાં ફરી ₹10-10 Cr રોક્યા.",
                "કોઈ ગ્લોબલ સોવરેન ફંડ, મોટી FII, વીમા કે પેન્શન ફંડ નથી; કોઈ અજાણી મોરેશિયસ શેલ FPI દેખાઈ નથી.",
            ],
            "unlock_30d_date": "30 જાન્યુ 2027",
            "unlock_90d_date": "31 માર્ચ 2027",
            "lockin_note": "આ બંને તારીખોએ એન્કર વેચવાલીનું દબાણ આવી શકે છે (ખાસ કરીને 31 માર્ચ 2027 = Unit-II COD).",
        },
        "brlm": {
            "name": "Pantomath Capital Advisors",
            "total_3yr_ipos": 16,
            "yearly_breakdown": "FY25: 4 | FY26: 6 | FY27 YTD: 6",
            "ipos": [
                {"name": "Vikran Engineering", "issue_price": 97, "open_price": 99, "d30_pct": -0.81, "d90_pct": 5.40, "d180_pct": -29.42, "highlight": False, "note": ""},
                {"name": "Dev Accelerator", "issue_price": 61, "open_price": 61, "d30_pct": -28.90, "d90_pct": -29.57, "d180_pct": -39.34, "highlight": False, "note": ""},
                {"name": "Glottis", "issue_price": 129, "open_price": 88, "d30_pct": -43.67, "d90_pct": -52.22, "d180_pct": -66.80, "highlight": False, "note": ""},
                {"name": "Vidya Wires", "issue_price": 52, "open_price": 52.13, "d30_pct": -3.27, "d90_pct": -3.25, "d180_pct": 80.19, "highlight": True, "note": "સમાન સેક્ટર"},
                {"name": "Knack Packaging", "issue_price": 170, "open_price": 188, "d30_pct": 22.18, "d90_pct": 11.12, "d180_pct": None, "highlight": False, "note": ""},
                {"name": "Ardee Industries", "issue_price": 53, "open_price": 72, "d30_pct": -0.72, "d90_pct": -11.51, "d180_pct": None, "highlight": False, "note": ""},
                {"name": "Manika Plastech", "issue_price": 43, "open_price": 43, "d30_pct": 12.65, "d90_pct": 4.91, "d180_pct": None, "highlight": False, "note": ""},
                {"name": "NSE India", "issue_price": 1785, "open_price": 1800, "d30_pct": -6.52, "d90_pct": None, "d180_pct": None, "highlight": False, "note": "₹22,560 Cr"},
                {"name": "German Green Steel", "issue_price": 139, "open_price": 142, "d30_pct": -26.56, "d90_pct": None, "d180_pct": None, "highlight": False, "note": ""},
                {"name": "Zetwerk Mfg.", "issue_price": 151, "open_price": 159.25, "d30_pct": 13.00, "d90_pct": None, "d180_pct": None, "highlight": False, "note": "₹5,010 Cr"},
            ],
            "pricing_habit_title": "પ્રાઈસિંગ ટેવ (Pricing Habit)",
            "pricing_habit_body": "આક્રમક પ્રાઈસિંગ: તાજેતરના FY25–26 (1/6 @180d) અને FY26–27 (3/6 @30d) માં ટેબલ પર ખાસ ડિસ્કાઉન્ટ છોડતા નથી.",
            "case_study_title": "રસપ્રદ સરખામણી: Vidya Wires",
            "case_study_body": "Vidya Wires 90 દિવસ સુધી નેગેટિવ (−3.3%) રહ્યો, પણ 180 દિવસમાં +80.19% વધ્યો — ધીરજ અને યોગ્ય એન્ટ્રી કામ આવે છે.",
        },
        "verdict": {
            "short_term_badge": "ઓછો પોપ",
            "short_term_bullets": [
                "GMP (25 ડિસે 2026): ~₹0 થી ₹5.47 (+5.16%) → અંદાજિત લિસ્ટિંગ ~₹111.47 (બિનસત્તાવાર).",
                "સબસ્ક્રિપ્શન: હજુ ઓપન થયો નથી (28 ડિસે 2026). QIB & NII સબસ્ક્રિપ્શન જોવું ફરજિયાત.",
                "~5% GMP + Dynamic સામે મોંઘી પ્રાઈસિંગ + Pantomath +2.54% Open → મોટા લિસ્ટિંગ પોપની શક્યતા ઓછી.",
            ],
            "long_term_badge": "Execution",
            "long_term_bullets": [
                "Unit-II દ્વારા કેબલ ક્ષમતા 5.2× (1,46,200 KMPA) — 17.4–17.8% CAGR સેગમેન્ટમાં પ્રવેશ.",
                "ઓવરહેંગ: 30 જાન્યુ 2027 (₹65.25 Cr) અને 31 માર્ચ 2027 (₹65.25 Cr) ના એન્કર અનલોક.",
                "મુખ્ય શરત: US ટેરિફ, H2 FY27માં નફાની ટકાઉપણું અને માર્ચ 2027 સુધી Unit-II COD.",
            ],
            "debt_repayments": [
                {"source": "Object 2 (Term Loans Pool)", "amount_cr": 48.0, "interest_rate_pct": 8.66, "note": "₹59.47 Cr પૂલ", "is_capitalized_cwip": False},
                {"source": "Yes Bank Bridge Loan", "amount_cr": 108.88, "interest_rate_pct": 8.00, "note": "Floating", "is_capitalized_cwip": True},
            ],
            "tax_rate_pct": 25.168,
            "debt_footnote": "†Bridge Loan વ્યાજ હાલ CWIP માં કેપિટલાઈઝ થાય છે (H1FY27: ₹3.13 Cr), એટલે તેની ચૂકવણી COD (31 માર્ચ 2027) પછીના P&L બોજને રોકશે.",
            "verdict_headline": "સાવચેતીપૂર્વક — વોચલિસ્ટ / માત્ર સિલેક્ટિવ લોંગ-ટર્મ",
            "verdict_sub": "ટૂંકા ગાળાના લિસ્ટિંગ પોપ માટે હાલમાં ટાળવું (Wait & Watch — 29–30 Dec QIB સબસ્ક્રિપ્શન જુઓ)",
            "verdict_pill": "🟡 CAUTIOUS / SELECTIVE",
            "verdict_tone": "amber",
            "reasons": [
                {"title": "મોંઘું વેલ્યુએશન", "body": "FY26 પર 79.6x P/E અને H1 Ann. પર પણ 26.0x — Dynamic Cables (~16.7x) કરતાં +56% મોંઘો. Pantomath ના 70% IPOs 30 દિવસમાં નેગેટિવ.", "color": "#FCA5A5"},
                {"title": "ફોરેન્સિક & કેશ પ્રશ્નો", "body": "H1માં 153% PAT ઉછાળો, ~48% US આવક; FY26 CFO −₹52.5 Cr (સંચિત 15.9%); ₹105.15 Cr બેંક સ્ટોક તફાવત; ઓર્ડર બુક NA.", "color": "#FCD34D"},
                {"title": "મજબૂત લાંબા ગાળાની થીમ", "body": "5.2× કેબલ ક્ષમતા, D/E 1.73x → ~0.3x, ₹9.63 Cr/વર્ષ વ્યાજ બચત, 53.6% MF એન્કર & ValueQuest/Malabar સપોર્ટ.", "color": "#6EE7B7"},
            ],
            "scoreboard": [
                {"label": "બિઝનેસ & ગ્રોથ", "score": "7 / 10", "tone": "blue"},
                {"label": "કેશ & ફોરેન્સિક", "score": "4 / 10", "tone": "red"},
                {"label": "વેલ્યુએશન", "score": "5 / 10", "tone": "amber"},
                {"label": "એન્કર બુક", "score": "7.5 / 10", "tone": "green"},
                {"label": "BRLM & લિસ્ટિંગ", "score": "5 / 10", "tone": "dark"},
            ],
            "disclaimer_extra": "બધા આંકડા Oswal Cables Limited RHP (21 Dec 2026), BSE/NSE એન્કર ડેટા (24 Dec 2026) અને Python ચકાસણી આધારિત છે.",
        },
    }


def get_seed_report_ids() -> set[str]:
    """IDs whose files are tracked inside the repo and must NEVER be unlinked on delete."""
    import json
    ids = {DEMO_ID}
    seed_file = PROJECT_ROOT / "backend" / "data" / "seed_reports.json"
    if seed_file.exists():
        try:
            for item in json.loads(seed_file.read_text(encoding="utf-8")):
                if item.get("id"):
                    ids.add(str(item["id"]))
        except Exception:
            pass
    return ids


def mark_seed_deleted(report_id: str) -> None:
    import json
    raw = get_setting("deleted_seed_ids", "[]")
    try:
        arr = set(json.loads(raw))
    except Exception:
        arr = set()
    arr.add(str(report_id))
    set_setting("deleted_seed_ids", json.dumps(sorted(arr)))


def _get_deleted_seed_ids() -> set[str]:
    import json
    try:
        return set(json.loads(get_setting("deleted_seed_ids", "[]")))
    except Exception:
        return set()


def _resolve_seed_path(rel_val: str | None) -> str | None:
    if not rel_val:
        return None
    p = PROJECT_ROOT / rel_val
    if p.exists():
        return str(p)
    p2 = PROJECT_ROOT / "backend" / rel_val
    if p2.exists():
        return str(p2)
    return None


def ensure_all_seed_reports() -> None:
    """Seeds all sanitized reports from backend/data/seed_reports.json on fresh clones (ZERO API keys)."""
    import json
    seed_file = PROJECT_ROOT / "backend" / "data" / "seed_reports.json"
    if not seed_file.exists():
        return
    try:
        items = json.loads(seed_file.read_text(encoding="utf-8"))
    except Exception:
        return
    deleted_ids = _get_deleted_seed_ids()
    for item in items:
        rid = item.get("id")
        if not rid or rid in deleted_ids or get_report(rid):
            continue
        html_abs = _resolve_seed_path(item.get("html_rel") or item.get("html_path"))
        pdf_abs = _resolve_seed_path(item.get("pdf_rel") or item.get("pdf_path"))
        src_abs = _resolve_seed_path(item.get("source_pdf_rel") or item.get("source_pdf_path")) or ""
        try:
            create_report_job(
                company_name=item.get("company_name") or "IPO",
                slug=item.get("slug") or "ipo",
                category=item.get("category") or "Mainboard",
                document_type=item.get("document_type") or "RHP",
                source_filename=item.get("source_filename") or "",
                source_pdf_path=src_abs,
                model_used=item.get("model_used") or "Seeded Report",
                report_id=rid,
                is_demo=bool(item.get("is_demo") or rid == DEMO_ID),
            )
            update_report(
                rid,
                status="completed",
                progress=100,
                stage_message=item.get("stage_message") or "વેરિફાઈડ રિપોર્ટ તૈયાર છે!",
                verdict_label=item.get("verdict_label"),
                verdict_badge=item.get("verdict_badge"),
                price_band_low=item.get("price_band_low"),
                price_band_high=item.get("price_band_high"),
                issue_size_cr=item.get("issue_size_cr"),
                gmp_text=item.get("gmp_text"),
                html_path=html_abs,
                pdf_path=pdf_abs,
                report_json=json.dumps(item.get("report_data") or {}, ensure_ascii=False),
            )
        except Exception:
            continue


def ensure_demo_seeded() -> None:
    ensure_all_seed_reports()
    if DEMO_ID in _get_deleted_seed_ids() or get_report(DEMO_ID):
        return
    report_obj = IPOReportData.model_validate(get_oswal_seed_data())
    report_obj = compute_all_metrics(report_obj)

    html_dst = REPORTS_DIR / f"{DEMO_ID}_oswal_cables.html"
    pdf_dst = REPORTS_DIR / f"{DEMO_ID}_oswal_cables.pdf"

    # Prefer our hand-polished standalone HTML/PDF if present in project root
    root_html = PROJECT_ROOT / "oswal_cables_ipo_report.html"
    root_pdf = PROJECT_ROOT / "oswal_cables_ipo_report.pdf"
    if root_html.exists():
        shutil.copy2(root_html, html_dst)
    else:
        html_dst.write_text(render_report_html(report_obj), encoding="utf-8")

    pdf_saved = None
    if root_pdf.exists():
        shutil.copy2(root_pdf, pdf_dst)
        pdf_saved = str(pdf_dst)

    create_report_job(
        company_name="Oswal Cables Limited",
        slug="oswal_cables",
        category="Mainboard",
        document_type="RHP",
        source_filename="oswal_cables_ltd_mainboard_rhp_1797900332.pdf",
        source_pdf_path="",
        model_used="Verified Blueprint Demo",
        report_id=DEMO_ID,
        is_demo=True,
    )
    update_report(
        DEMO_ID,
        status="completed",
        progress=100,
        stage_message="સંપૂર્ણ 10-પાનાંનો વેરિફાઈડ ડેમો રિપોર્ટ તૈયાર છે!",
        verdict_label=report_obj.verdict.verdict_headline,
        verdict_badge=report_obj.verdict.verdict_pill,
        price_band_low=100.0,
        price_band_high=106.0,
        issue_size_cr=435.0,
        gmp_text="~₹5.47 (+5.2%)",
        html_path=str(html_dst),
        pdf_path=pdf_saved,
        report_json=report_obj.model_dump_json(),
    )
