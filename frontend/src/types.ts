export interface ModelOption {
  id: string
  name: string
  description: string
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
  created_at: string
  updated_at: string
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
}
