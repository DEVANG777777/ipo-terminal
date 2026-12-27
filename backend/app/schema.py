from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class TimelineStep(BaseModel):
    date: str = "TBD"
    label: str = ""
    active: bool = False


class Snapshot(BaseModel):
    company_name_gu: str
    company_name_en: str
    subtitle_gu: str = ""
    category: str = "Mainboard"  # Mainboard | SME
    document_type: str = "DRHP"  # DRHP | RHP
    report_date_gu: str = ""
    doc_ref_note: str = ""
    cin: str = "NA"
    isin: str = "NA"
    exchange: str = "NSE & BSE"
    face_value: Optional[float] = None
    price_band_low: Optional[float] = None
    price_band_high: Optional[float] = None
    lot_size: Optional[int] = None
    pre_ipo_shares_cr: Optional[float] = None
    fresh_shares_cr: Optional[float] = None
    fresh_issue_cr: Optional[float] = None
    ofs_shares_cr: Optional[float] = None
    ofs_amount_cr: Optional[float] = None
    total_shares_cr: Optional[float] = None
    total_issue_cr: Optional[float] = None
    paid_up_capital_cr: Optional[float] = None
    qib_pct: Optional[float] = None
    nib_pct: Optional[float] = None
    retail_pct: Optional[float] = None
    anchor_max_of_qib_pct: Optional[float] = None
    brlm_name: str = "NA"
    registrar_name: str = "NA"
    auditor_name: str = "NA"
    monitoring_agency: str = "NA"
    industry_consultant: str = "NA"
    credit_rating: str = "NA"
    pre_ipo_secondary_note: str = ""
    gmp_value: Optional[float] = None
    gmp_text: str = "NA (બિનસત્તાવાર)"
    subscription_status_gu: str = "હજુ IPO ઓપન થયો નથી / ઉપલબ્ધ નથી"
    timeline: List[TimelineStep] = Field(default_factory=list)
    allotment_date_iso: Optional[str] = None  # YYYY-MM-DD for exact 30/90d anchor unlock


class BusinessVertical(BaseModel):
    title: str
    share_pct: Optional[float] = None
    revenue_cr: Optional[float] = None
    description: str
    tone: str = "blue"  # blue | black | red | green


class GeoMixRow(BaseModel):
    period: str
    export_pct: float
    domestic_pct: float
    export_cr: Optional[float] = None
    domestic_cr: Optional[float] = None


class CapacityRow(BaseModel):
    unit_name: str
    capacity_label: str
    prev_fy_label: str = "FY26"
    prev_fy_pct: Optional[float] = None
    latest_label: str = "H1"
    latest_pct: Optional[float] = None


class RevenueMixRow(BaseModel):
    label: str
    vals: List[str] = Field(default_factory=list)
    badge: str = ""
    badge_tone: str = "blue"  # green | blue | amber | red
    is_total: bool = False


class ObjectItem(BaseModel):
    title: str = "અન્ય હેતુ"
    amount_cr: Optional[float] = 0.0
    share_pct: Optional[float] = None
    detail: str = ""
    color: str = "#0A0F1C"
    source_page: str = ""


class ShareholdingRow(BaseModel):
    promoter_pre_pct: float = 0.0
    pg_pre_pct: float = 0.0
    public_pre_pct: float = 0.0
    promoter_post_pct: Optional[float] = None
    pg_post_pct: Optional[float] = None
    public_post_pct: Optional[float] = None
    promoters_summary: List[str] = Field(default_factory=list)


class BusinessSection(BaseModel):
    verticals: List[BusinessVertical] = Field(default_factory=list)
    rev_mix_headers: List[str] = Field(default_factory=list)
    rev_mix_rows: List[RevenueMixRow] = Field(default_factory=list)
    rev_mix_ref: str = "DRHP / RHP"
    geo_note: str = ""
    geo_mix: List[GeoMixRow] = Field(default_factory=list)
    top1_customer_pct: Optional[float] = None
    top5_customer_pct: Optional[float] = None
    top10_customer_pct: Optional[float] = None
    repeat_customer_pct: Optional[float] = None
    top10_supplier_pct: Optional[float] = None
    imported_rm_pct: Optional[float] = None
    capacity_note: str = "ડૅશ્ડ લાઈન = 85% બેન્ચમાર્ક"
    capacity_rows: List[CapacityRow] = Field(default_factory=list)
    objects: List[ObjectItem] = Field(default_factory=list)
    shareholding: ShareholdingRow = Field(default_factory=ShareholdingRow)
    order_book_note: str = "ઓર્ડર બુક RHP/DRHP માં જાહેર કરવામાં આવી નથી (NA)."


class FinancialPeriod(BaseModel):
    label: str  # e.g. "H1 FY27", "FY26", "FY25", "FY24"
    days: int = 365  # 183 for H1 stub, 365 for full FY
    is_stub: bool = False
    revenue_cr: Optional[float] = None
    other_income_cr: Optional[float] = None
    cogs_cr: Optional[float] = None
    employee_cr: Optional[float] = None
    other_exp_cr: Optional[float] = None
    ebitda_cr: Optional[float] = None  # excluding Other Income
    da_cr: Optional[float] = None
    finance_cost_cr: Optional[float] = None
    share_of_associates_cr: Optional[float] = None  # equity-method associate/JV profit (+) or loss (-)
    excise_duty_cr: Optional[float] = None  # e.g. breweries/spirits reporting gross revenue incl. excise duty
    pbt_cr: Optional[float] = None
    tax_cr: Optional[float] = None
    pat_cr: Optional[float] = None
    net_worth_cr: Optional[float] = None
    total_debt_cr: Optional[float] = None  # fund-based borrowings
    total_liabilities_cr: Optional[float] = None  # non-current + current liabilities (for A = E + L cross-check)
    cash_and_bank_cr: Optional[float] = None  # cash + other bank bal / margin FDs
    total_assets_cr: Optional[float] = None
    inventories_cr: Optional[float] = None
    receivables_cr: Optional[float] = None
    payables_cr: Optional[float] = None
    lc_acceptances_cr: Optional[float] = None
    cfo_cr: Optional[float] = None
    capex_cr: Optional[float] = None  # positive number representing PPE/CWIP outflow
    roe_reported_pct: Optional[float] = None
    roce_reported_pct: Optional[float] = None
    fixed_asset_turnover: Optional[float] = None
    current_ratio: Optional[float] = None
    dscr: Optional[float] = None
    page_ref: str = ""


class ForensicCard(BaseModel):
    badge: str
    title: str
    body: str
    tone: str = "red"  # red | amber | blue | green
    source_page: str = ""


class FinancialsSection(BaseModel):
    basis_note: str = "Restated Financial Information (₹ કરોડમાં)"
    periods: List[FinancialPeriod] = Field(default_factory=list)  # Newest first! [H1, FY26, FY25, FY24]
    footnote: str = ""
    nov_debt_note: str = ""
    red_flags: List[ForensicCard] = Field(default_factory=list)
    page_refs: dict = Field(default_factory=dict)  # e.g. {"pnl": "p.97", "bs": "p.98", "cf": "p.99"}


class SectorKpiCard(BaseModel):
    label: str
    value: str
    note: str
    tint: str = "blue"  # blue | white | dark


class KpiSection(BaseModel):
    sector_kpis: List[SectorKpiCard] = Field(default_factory=list)
    wc_note: str = ""
    kpi_footnote: str = ""


class IndustryTamBar(BaseModel):
    name: str
    base_label: str
    base_val: float
    forecast_label: str
    forecast_val: float
    cagr_pct: float
    highlight: bool = False


class GrowthDriver(BaseModel):
    headline: str
    detail: str
    tint: str = "blue"  # blue | white


class IndustrySection(BaseModel):
    source_note: str = "Industry Report (DRHP / RHP)"
    unit_label: str = "₹ હજાર કરોડ"
    global_note: str = ""
    tam_bars: List[IndustryTamBar] = Field(default_factory=list)
    drivers: List[GrowthDriver] = Field(default_factory=list)
    rhp_peer_pe_low: Optional[float] = None
    rhp_peer_pe_high: Optional[float] = None
    rhp_peer_pe_avg: Optional[float] = None
    live_peer_pe_avg: Optional[float] = None
    live_ev_ebitda_range: str = "NA"
    live_pb_range: str = "NA"
    seasonality_warning: str = ""


class PeerRow(BaseModel):
    name: str
    ticker_note: str = ""
    live_mcap_cr: Optional[str] = None
    fy_rev_cr: Optional[str] = None
    cagr_text: str = "NA"
    margins_text: str = "NA"
    roe_roce_text: str = "NA"
    de_ratio: str = "NA"
    de_tone: str = "plain"  # green | plain | amber | red
    rhp_pe: str = "—"
    live_pe: Optional[float] = None
    live_pe_text: str = "NA"
    live_pe_tone: str = "plain"
    ev_ebitda: str = "NA"
    pb_ratio: str = "NA"
    is_outlier: bool = False
    is_closest: bool = False


class MissingPeerRow(BaseModel):
    name: str
    live_mcap: str = "NA"
    live_pe: str = "NA"
    ev_ebitda: str = "NA"
    pb_ratio: str = "NA"
    profile: str = ""


class HeadToHead(BaseModel):
    peer_name: str
    oswal_lines: List[str] = Field(default_factory=list)
    peer_lines: List[str] = Field(default_factory=list)
    conclusion: str = ""


class PeersSection(BaseModel):
    rhp_ref: str = "RHP + Live Market Data"
    peers: List[PeerRow] = Field(default_factory=list)
    missing_peers: List[MissingPeerRow] = Field(default_factory=list)
    head_to_head: Optional[HeadToHead] = None
    transparency_note: str = "RHP P/E FY26 EPS આધારિત છે, જ્યારે લાઈવ P/E TTM કમાણી આધારિત હોય છે."


class TextItem(BaseModel):
    code: str
    title: str
    body: str
    tone: str = "blue"  # blue | black | green | red | amber | slate
    source_page: str = ""


class LiabilityBar(BaseModel):
    label: str
    amount_cr: float
    pct_of_nw: Optional[float] = None
    note: str = ""
    color: str = "#1D4ED8"


class MoatRisksSection(BaseModel):
    moats: List[TextItem] = Field(default_factory=list)
    risks: List[TextItem] = Field(default_factory=list)
    liabilities: List[LiabilityBar] = Field(default_factory=list)
    promoter_check_note: str = ""


class AnchorInvestor(BaseModel):
    name: str
    category: str  # Domestic MF | Domestic AIF | FII | Sovereign | Insurance | Corporate / NBFC
    shares: int = 0
    amount_cr: float = 0.0
    share_pct: Optional[float] = None
    note: str = ""


class AnchorSection(BaseModel):
    available: bool = False
    date_label: str = "T-1 Anchor Book"
    total_amount_cr: Optional[float] = None
    total_shares: Optional[int] = None
    anchor_price: Optional[float] = None
    investor_count: Optional[int] = None
    domestic_mf_pct: Optional[float] = None
    insurance_pct: Optional[float] = None
    aif_pct: Optional[float] = None
    fii_sovereign_pct: Optional[float] = None
    corp_nbfc_pct: Optional[float] = None
    investors: List[AnchorInvestor] = Field(default_factory=list)
    quality_notes: List[str] = Field(default_factory=list)
    unlock_30d_date: str = "TBD (+30 દિવસ)"
    unlock_90d_date: str = "TBD (+90 દિવસ)"
    lockin_note: str = ""


class BrlmIpoRow(BaseModel):
    name: str
    issue_price: float
    open_price: float
    d30_pct: Optional[float] = None
    d90_pct: Optional[float] = None
    d180_pct: Optional[float] = None
    highlight: bool = False
    note: str = ""


class BrlmSection(BaseModel):
    name: str = "NA"
    total_3yr_ipos: Optional[int] = None
    yearly_breakdown: str = ""
    ipos: List[BrlmIpoRow] = Field(default_factory=list)
    pricing_habit_title: str = "પ્રાઈસિંગ ટેવ (Pricing Habit)"
    pricing_habit_body: str = ""
    case_study_title: str = "રસપ્રદ સરખામણી"
    case_study_body: str = ""


class DebtRepaymentItem(BaseModel):
    source: str
    amount_cr: float
    interest_rate_pct: float
    note: str = ""
    is_capitalized_cwip: bool = False


class VerdictReason(BaseModel):
    title: str
    body: str
    color: str = "#FCA5A5"


class ScoreItem(BaseModel):
    label: str
    score: str
    tone: str = "blue"  # blue | red | amber | green | dark


class VerdictSection(BaseModel):
    short_term_badge: str = "વોચ કરો"
    short_term_bullets: List[str] = Field(default_factory=list)
    long_term_badge: str = "Execution"
    long_term_bullets: List[str] = Field(default_factory=list)
    debt_repayments: List[DebtRepaymentItem] = Field(default_factory=list)
    tax_rate_pct: Optional[float] = None
    debt_footnote: str = ""
    verdict_headline: str = "સાવચેતીપૂર્વક — વોચલિસ્ટ / સિલેક્ટિવ"
    verdict_sub: str = ""
    verdict_pill: str = "🟡 CAUTIOUS / SELECTIVE"
    verdict_tone: str = "amber"  # green | amber | red
    reasons: List[VerdictReason] = Field(default_factory=list)
    scoreboard: List[ScoreItem] = Field(default_factory=list)
    disclaimer_extra: str = ""


class FieldEvidence(BaseModel):
    field: str
    value: Optional[object] = None
    source: str = "unverified"  # pdf_verified | unverified | no_pdf | regex | web
    page: Optional[int] = None
    verified: bool = False
    note: str = ""


class IPOReportData(BaseModel):
    snapshot: Snapshot
    business: BusinessSection = Field(default_factory=BusinessSection)
    financials: FinancialsSection = Field(default_factory=FinancialsSection)
    kpis: KpiSection = Field(default_factory=KpiSection)
    industry: IndustrySection = Field(default_factory=IndustrySection)
    peers: PeersSection = Field(default_factory=PeersSection)
    moat_risks: MoatRisksSection = Field(default_factory=MoatRisksSection)
    anchor: AnchorSection = Field(default_factory=AnchorSection)
    brlm: BrlmSection = Field(default_factory=BrlmSection)
    verdict: VerdictSection = Field(default_factory=VerdictSection)
    analysis_mode: str = "fast"  # fast | deep
    accounting_checks: dict = Field(default_factory=dict)  # Deterministic A=E+L, PBT-Tax=PAT checks
    evidence: List[FieldEvidence] = Field(default_factory=list)  # Source + page proof per key field
    provenance_summary: dict = Field(default_factory=dict)  # Verified vs unverified counts
    computed: dict = Field(default_factory=dict)  # Filled deterministically by calculations.py
