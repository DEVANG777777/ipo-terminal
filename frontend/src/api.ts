import type { ReportsResponse, ReportSummary, SettingsState } from './types'

const BASE = '/api'

export async function fetchReports(category = 'All', search = ''): Promise<ReportsResponse> {
  const params = new URLSearchParams()
  if (category && category !== 'All') params.set('category', category)
  if (search.trim()) params.set('search', search.trim())
  const res = await fetch(`${BASE}/reports?${params.toString()}`)
  if (!res.ok) throw new Error('રિપોર્ટ્સ લોડ કરવામાં ભૂલ આવી')
  const data = await res.json()
  return {
    reports: data.reports || [],
    summary: data.summary || { total: (data.reports || []).length, mainboard: 0, sme: 0, completed: 0 },
  }
}

export async function fetchReport(id: string): Promise<ReportSummary & { report_data?: Record<string, unknown> }> {
  const res = await fetch(`${BASE}/reports/${id}`)
  if (!res.ok) throw new Error('રિપોર્ટ મળ્યો નથી')
  return res.json()
}

export async function uploadDrhp(formData: FormData): Promise<{ id: string; status: string }> {
  const res = await fetch(`${BASE}/reports/analyze`, {
    method: 'POST',
    body: formData,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'અપલોડ નિષ્ફળ ગયું' }))
    throw new Error(err.detail || 'અપલોડ નિષ્ફળ ગયું')
  }
  return res.json()
}

export async function retryReport(id: string): Promise<void> {
  const res = await fetch(`${BASE}/reports/${id}/retry`, { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'ફરી શરૂ કરવામાં ભૂલ' }))
    throw new Error(err.detail || 'ફરી શરૂ કરવામાં ભૂલ')
  }
}

export async function enrichReportWeb(id: string): Promise<void> {
  const res = await fetch(`${BASE}/reports/${id}/enrich-web`, { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'લાઈવ અપડેટમાં ભૂલ' }))
    throw new Error(err.detail || 'લાઈવ અપડેટમાં ભૂલ')
  }
}

export async function regeneratePdf(id: string): Promise<void> {
  const res = await fetch(`${BASE}/reports/${id}/regenerate-pdf`, { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'PDF બનવામાં ભૂલ' }))
    throw new Error(err.detail || 'PDF બનવામાં ભૂલ')
  }
}

export async function deleteReport(id: string): Promise<void> {
  const res = await fetch(`${BASE}/reports/${id}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('ડિલીટ કરવામાં ભૂલ આવી')
}

export async function fetchSettings(): Promise<SettingsState> {
  const res = await fetch(`${BASE}/settings`)
  if (!res.ok) throw new Error('સેટિંગ્સ લોડ થયા નથી')
  return res.json()
}

export async function saveSettings(payload: { gemini_api_key?: string; default_model?: string }): Promise<SettingsState> {
  const res = await fetch(`${BASE}/settings`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'સેવ કરવામાં ભૂલ' }))
    throw new Error(err.detail || 'સેવ કરવામાં ભૂલ')
  }
  return res.json()
}
