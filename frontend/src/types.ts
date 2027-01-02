export interface ModelOption {
  id: string
  name: string
  description: string
}

export interface SebiUpcomingRevision {
  rule: string
  approved_date: string
  effective_from: string
  new_min_amount_rs: number
  new_structure: string
}

export interface SebiRulesSummary {
  version: string
  effective_from: string
  mainboard_min_lots: number
  sme_min_lots: number
  sme_min_amount_rs: number
  upcoming_revisions: SebiUpcomingRevision[]
}

export interface EvidenceItem {
  field: string
  value?: unknown
  source: 'pdf_verified' | 'derived_from_pnl' | 'unverified' | 'no_pdf' | string
  page?: number | null
  verified: boolean
  note?: string
}

export interface ProvenanceSummary {
  has_pdf: boolean
  total: number
  verified: number
  derived?: number
  unverified: number
  verified_pct: number
}

export interface AccountingChecks {
  ok?: boolean
  status?: string
  checked_count?: number
  passed?: string[]
  warnings?: string[]
  errors?: string[]
  missing_fields?: number
  badges?: Array<{ label: string; tone: string }>
}

export interface ScorecardItem {
  label: string
  score: string
  tone: string
}

export interface ScorecardData {
  items: ScorecardItem[]
  reasons: Record<string, string>
  method?: string
}

export interface ReportSummary {
  id: string
  company_name: string
  slug: string
  category: 'Mainboard' | 'SME' | string
  document_type: 'DRHP' | 'RHP' | string
  status: 'queued' | 'processing' | 'completed' | 'failed'
  progress: number
  stage_message: string
  error_message?: string | null
  verdict_label?: string | null
  verdict_badge?: string | null
  price_band_low?: number | null
  price_band_high?: number | null
  issue_size_cr?: number | null
  gmp_text?: string | null
  source_filename?: string | null
  model_used?: string | null
  is_demo: boolean
  has_html: boolean
  has_pdf: boolean
  has_stages?: boolean
  created_at: string
  updated_at: string
}

export interface ReportDetail extends ReportSummary {
  report_data?: {
    evidence?: EvidenceItem[]
    provenance_summary?: ProvenanceSummary
    accounting_checks?: AccountingChecks
    computed?: { scorecard?: ScorecardData; [k: string]: unknown }
    [k: string]: unknown
  } | null
}

export interface CompareItem {
  id: string
  company_name: string
  category: string
  document_type: string
  is_demo: boolean
  price_band_low?: number | null
  price_band_high?: number | null
  issue_size_cr?: number | null
  fresh_pct?: number | null
  ofs_pct?: number | null
  post_mcap_cr?: number | null
  retail_min_amt?: number | null
  gmp_text?: string | null
  gmp_premium_pct?: number | null
  est_listing_price?: number | null
  fy_label?: string
  fy_rev_cr?: number | null
  fy_pat_cr?: number | null
  ebitda_margin_pct?: number | null
  roe_pct?: number | null
  roce_pct?: number | null
  rev_cagr_pct?: number | null
  pat_cagr_pct?: number | null
  cum_cfo_pat_pct?: number | null
  pre_de?: number | null
  post_de?: number | null
  pe_fy_post?: number | null
  pe_stub_post?: number | null
  ev_ebitda_fy?: number | null
  pb_post?: number | null
  anchor_mf_pct?: number | null
  anchor_count?: number | null
  brlm_open_pos?: number | null
  brlm_open_count?: number | null
  ac_status?: string | null
  prov_verified?: number | null
  prov_total?: number | null
  verdict_badge?: string | null
  verdict_label?: string | null
  scoreboard?: ScorecardItem[]
}

export interface ReportStats {
  total: number
  mainboard: number
  sme: number
  completed: number
}

export interface ReportsResponse {
  reports: ReportSummary[]
  summary: ReportStats
}

export interface SettingsState {
  has_api_key: boolean
  masked_api_key: string
  default_model: string
  available_models: ModelOption[]
  browser_available: boolean
  browser_path: string | null
  sebi_rules?: SebiRulesSummary
}
