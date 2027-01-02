import type { CompareItem, ReportDetail, ReportsResponse, SettingsState } from './types'

const BASE = '/api'
export const SAFE_BACKUP_URL = `${BASE}/backup/export`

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

export async function fetchReport(id: string): Promise<ReportDetail> {
  const res = await fetch(`${BASE}/reports/${id}`)
  if (!res.ok) throw new Error('રિપોર્ટ મળ્યો નથી')
  return res.json()
}

export async function fetchCompareReports(ids: string[]): Promise<CompareItem[]> {
  const params = new URLSearchParams({ ids: ids.join(',') })
  const res = await fetch(`${BASE}/reports/compare?${params.toString()}`)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'સરખામણી લોડ કરવામાં ભૂલ' }))
    throw new Error(err.detail || 'સરખામણી લોડ કરવામાં ભૂલ')
  }
  const data = await res.json()
  return data.items || []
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

export async function cancelReport(id: string): Promise<void> {
  const res = await fetch(`${BASE}/reports/${id}/cancel`, { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'રદ કરવામાં ભૂલ' }))
    throw new Error(err.detail || 'રદ કરવામાં ભૂલ')
  }
}

export async function enrichReportWeb(id: string): Promise<{ pdf_warning?: string | null }> {
  const res = await fetch(`${BASE}/reports/${id}/enrich-web`, { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'લાઈવ અપડેટમાં ભૂલ' }))
    throw new Error(err.detail || 'લાઈવ અપડેટમાં ભૂલ')
  }
  return res.json()
}

export async function rerenderReport(id: string): Promise<void> {
  const res = await fetch(`${BASE}/reports/${id}/rerender`, { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Re-render નિષ્ફળ' }))
    throw new Error(err.detail || 'Re-render નિષ્ફળ')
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

export async function saveSettings(payload: {
  gemini_api_key?: string
  clear_api_key?: boolean
  default_model?: string
}): Promise<SettingsState> {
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
