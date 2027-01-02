import React, { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  Archive,
  CheckCircle2,
  Download,
  ExternalLink,
  FileSearch,
  FileText,
  FileUp,
  GitCompare,
  KeyRound,
  LayoutDashboard,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  TrendingUp,
  ArrowLeft,
  Menu,
  X,
  Zap,
} from 'lucide-react'
import {
  cancelReport,
  deleteReport,
  enrichReportWeb,
  fetchCompareReports,
  fetchReport,
  fetchReports,
  fetchSettings,
  regeneratePdf,
  rerenderReport,
  retryReport,
  SAFE_BACKUP_URL,
  saveSettings,
  uploadDrhp,
} from './api'
import type { CompareItem, ReportDetail, ReportStats, ReportSummary, SettingsState } from './types'

type View = 'dashboard' | 'upload' | 'compare' | 'viewer' | 'settings'

export default function App() {
  const [view, setView] = useState<View>('dashboard')
  const [reports, setReports] = useState<ReportSummary[]>([])
  const [summary, setSummary] = useState<ReportStats>({ total: 0, mainboard: 0, sme: 0, completed: 0 })
  const [selectedReport, setSelectedReport] = useState<ReportDetail | null>(null)
  const [evidenceOpen, setEvidenceOpen] = useState<boolean>(false)
  const [compareIds, setCompareIds] = useState<string[]>([])
  const [compareItems, setCompareItems] = useState<CompareItem[]>([])
  const [compareBusy, setCompareBusy] = useState<boolean>(false)
  const modelInitializedRef = useRef<boolean>(false)
  const [categoryFilter, setCategoryFilter] = useState<string>('All')
  const [searchQuery, setSearchQuery] = useState<string>('')
  const [debouncedSearch, setDebouncedSearch] = useState<string>('')
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false)
  const [settings, setSettings] = useState<SettingsState | null>(null)
  const [loading, setLoading] = useState<boolean>(true)
  const [toast, setToast] = useState<{ type: 'green' | 'red' | 'blue'; text: string } | null>(null)
  const toastTimerRef = useRef<number | null>(null)

  // Upload state
  const [file, setFile] = useState<File | null>(null)
  const [dragActive, setDragActive] = useState(false)
  const [upCompany, setUpCompany] = useState('')
  const [upCategory, setUpCategory] = useState<'Mainboard' | 'SME'>('Mainboard')
  const [upDocType, setUpDocType] = useState<'DRHP' | 'RHP'>('DRHP')
  const [upMode, setUpMode] = useState<'fast' | 'deep'>('fast')
  const [upModel, setUpModel] = useState('gemini-3.5-flash-lite')
  const [upLow, setUpLow] = useState('')
  const [upHigh, setUpHigh] = useState('')
  const [upLot, setUpLot] = useState('')
  const [upGmp, setUpGmp] = useState('')
  const [upAllot, setUpAllot] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  // Settings form
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [modelInput, setModelInput] = useState('gemini-3.5-flash-lite')
  const [savingSettings, setSavingSettings] = useState(false)
  const [regenBusy, setRegenBusy] = useState(false)
  const [rerenderBusy, setRerenderBusy] = useState(false)
  const [enrichBusy, setEnrichBusy] = useState(false)
  const [viewerBust, setViewerBust] = useState(0)
  const [zoom, setZoom] = useState<number>(() => {
    const saved = Number(window.localStorage.getItem('ipo_zoom') || '1')
    return Number.isFinite(saved) && saved >= 0.6 && saved <= 2.0 ? saved : 1.0
  })
  const [zoomPillVisible, setZoomPillVisible] = useState(false)
  const zoomTimerRef = useRef<number | null>(null)
  const zoomRef = useRef<number>(zoom)
  const viewerIframeRef = useRef<HTMLIFrameElement | null>(null)

  const applyZoom = useCallback((nextRaw: number, showBadge = true) => {
    const next = Math.round(Math.max(0.6, Math.min(2.0, nextRaw)) * 10) / 10
    zoomRef.current = next
    setZoom(next)
    window.localStorage.setItem('ipo_zoom', String(next))
    const pyw = (window as unknown as { pywebview?: { api?: { set_zoom?: (f: number) => Promise<number> } } }).pywebview
    if (pyw?.api?.set_zoom) {
      document.documentElement.style.zoom = ''
      pyw.api.set_zoom(next).catch(() => {
        document.documentElement.style.zoom = String(next)
      })
    } else {
      document.documentElement.style.zoom = String(next)
    }
    if (showBadge) {
      setZoomPillVisible(true)
      if (zoomTimerRef.current) window.clearTimeout(zoomTimerRef.current)
      zoomTimerRef.current = window.setTimeout(() => setZoomPillVisible(false), 1200)
    }
  }, [])

  // Apply persisted zoom on mount & once pywebview bridge is ready
  useEffect(() => {
    const onReady = () => applyZoom(zoomRef.current, false)
    window.addEventListener('pywebviewready', onReady)
    if (zoomRef.current !== 1.0) applyZoom(zoomRef.current, false)
    return () => window.removeEventListener('pywebviewready', onReady)
  }, [applyZoom])

  // Global Ctrl/Cmd + (+ / = / - / 0 / MouseWheel) zoom handler (reads zoomRef so never stale inside iframe!)
  const attachZoomListeners = useCallback(
    (win: Window) => {
      const onKeyDown = (e: KeyboardEvent) => {
        if (!(e.ctrlKey || e.metaKey) || e.altKey) return
        if (e.key === '+' || e.key === '=' || e.code === 'NumpadAdd') {
          e.preventDefault()
          applyZoom(zoomRef.current + 0.1)
        } else if (e.key === '-' || e.key === '_' || e.code === 'NumpadSubtract') {
          e.preventDefault()
          applyZoom(zoomRef.current - 0.1)
        } else if (e.key === '0' || e.code === 'Numpad0') {
          e.preventDefault()
          applyZoom(1.0)
        }
      }
      const onWheel = (e: WheelEvent) => {
        if (!(e.ctrlKey || e.metaKey)) return
        e.preventDefault()
        applyZoom(zoomRef.current + (e.deltaY < 0 ? 0.1 : -0.1))
      }
      win.addEventListener('keydown', onKeyDown, { passive: false })
      win.addEventListener('wheel', onWheel, { passive: false })
      return () => {
        win.removeEventListener('keydown', onKeyDown)
        win.removeEventListener('wheel', onWheel)
      }
    },
    [applyZoom],
  )

  useEffect(() => attachZoomListeners(window), [attachZoomListeners])

  const handleIframeLoad = () => {
    const iw = viewerIframeRef.current?.contentWindow
    if (!iw) return
    try {
      const w = iw as unknown as { __ipoZoomCleanup?: () => void }
      if (w.__ipoZoomCleanup) w.__ipoZoomCleanup()
      w.__ipoZoomCleanup = attachZoomListeners(iw)
    } catch {
      /* ignore cross-origin */
    }
  }

  const notify = useCallback((type: 'green' | 'red' | 'blue', text: string) => {
    setToast({ type, text })
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current)
    toastTimerRef.current = window.setTimeout(() => setToast(null), 5000)
  }, [])

  const navigate = (next: View) => {
    setView(next)
    setMobileMenuOpen(false)
  }

  // Debounce search input (300ms) so every keystroke doesn't spam the API
  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedSearch(searchQuery), 300)
    return () => window.clearTimeout(t)
  }, [searchQuery])

  const loadReports = useCallback(async () => {
    try {
      const data = await fetchReports(categoryFilter, debouncedSearch)
      setReports(data.reports)
      setSummary(data.summary)
    } catch (e) {
      notify('red', e instanceof Error ? e.message : 'ડેટા લોડ કરવામાં ભૂલ')
    } finally {
      setLoading(false)
    }
  }, [categoryFilter, debouncedSearch, notify])

  const loadSettings = useCallback(async () => {
    try {
      const s = await fetchSettings()
      setSettings(s)
      setModelInput(s.default_model)
      if (!modelInitializedRef.current) {
        setUpModel(s.default_model)
        modelInitializedRef.current = true
      }
    } catch {
      /* ignore */
    }
  }, [])

  useEffect(() => {
    loadSettings()
  }, [loadSettings])

  useEffect(() => {
    loadReports()
  }, [loadReports])

  // Auto-poll whenever any report is queued or processing
  useEffect(() => {
    const active = reports.some((r) => r.status === 'queued' || r.status === 'processing')
    if (!active) return
    const timer = window.setInterval(() => {
      loadReports()
    }, 3000)
    return () => window.clearInterval(timer)
  }, [reports, loadReports])

  // Unfiltered Dashboard Stats from backend summary
  const totalCount = summary.total
  const mainboardCount = summary.mainboard
  const smeCount = summary.sme
  const completedCount = summary.completed

  const handleOpenReport = async (r: ReportSummary) => {
    setSelectedReport(r)
    setEvidenceOpen(false)
    setMobileMenuOpen(false)
    setView('viewer')
    try {
      const full = await fetchReport(r.id)
      setSelectedReport(full)
    } catch {
      /* keep summary */
    }
  }

  const refreshSelected = async (id: string) => {
    try {
      const fresh = await fetchReport(id)
      setSelectedReport(fresh)
    } catch {
      /* ignore */
    }
  }

  const handleToggleCompare = (id: string) => {
    setCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id)
      if (prev.length >= 4) {
        notify('blue', 'એકસાથે મહત્તમ 4 IPO સરખાવી શકાય છે.')
        return prev
      }
      return [...prev, id]
    })
  }

  const handleRunCompare = async (idsToUse?: string[]) => {
    const target = idsToUse || compareIds
    if (target.length < 2) {
      notify('blue', 'સરખામણી માટે ઓછામાં ઓછા 2 પૂર્ણ IPO પસંદ કરો.')
      return
    }
    setCompareBusy(true)
    try {
      const items = await fetchCompareReports(target)
      setCompareItems(items)
    } catch (e) {
      notify('red', e instanceof Error ? e.message : 'સરખામણી લોડ નિષ્ફળ')
    } finally {
      setCompareBusy(false)
    }
  }

  const handleCancelJob = async (r: ReportSummary) => {
    try {
      await cancelReport(r.id)
      notify('blue', `"${r.company_name}" નું વિશ્લેષણ રદ કર્યું.`)
      await loadReports()
    } catch (e) {
      notify('red', e instanceof Error ? e.message : 'રદ કરવામાં ભૂલ')
    }
  }

  const handleRerender = async (id: string) => {
    setRerenderBusy(true)
    try {
      await rerenderReport(id)
      setViewerBust((x) => x + 1)
      notify('green', '⚡ Gemini વગર calculate.json માંથી HTML & PDF તરત Re-render થઈ ગયા!')
      await Promise.all([loadReports(), refreshSelected(id)])
    } catch (e) {
      notify('red', e instanceof Error ? e.message : 'Re-render નિષ્ફળ')
    } finally {
      setRerenderBusy(false)
    }
  }

  const handleDelete = async (r: ReportSummary) => {
    if (!window.confirm(`"${r.company_name}" નો રિપોર્ટ ડિલીટ કરવો છે?`)) return
    try {
      await deleteReport(r.id)
      notify('green', 'રિપોર્ટ ડિલીટ થઈ ગયો.')
      if (selectedReport?.id === r.id) {
        setSelectedReport(null)
        setView('dashboard')
      }
      loadReports()
    } catch (e) {
      notify('red', e instanceof Error ? e.message : 'ડિલીટ નિષ્ફળ')
    }
  }

  const handleRegenPdf = async (id: string) => {
    setRegenBusy(true)
    try {
      await regeneratePdf(id)
      notify('green', 'PDF ફરીથી તૈયાર થઈ ગઈ છે!')
      await Promise.all([loadReports(), refreshSelected(id)])
    } catch (e) {
      notify('red', e instanceof Error ? e.message : 'PDF બનાવવામાં ભૂલ')
    } finally {
      setRegenBusy(false)
    }
  }

  const handleEnrichWeb = async (id: string) => {
    setEnrichBusy(true)
    try {
      const res = await enrichReportWeb(id)
      setViewerBust((x) => x + 1)
      if (res?.pdf_warning) {
        notify('blue', res.pdf_warning)
      } else {
        notify('green', 'ઇન્ટરનેટ પરથી ખૂટતો લાઈવ ડેટા (GMP / EV/EBITDA / CAGR / Missing Peers) અપડેટ થઈ ગયો!')
      }
      await Promise.all([loadReports(), refreshSelected(id)])
    } catch (e) {
      notify('red', e instanceof Error ? e.message : 'લાઈવ અપડેટમાં ભૂલ')
    } finally {
      setEnrichBusy(false)
    }
  }

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file) {
      notify('red', 'મહેરબાની કરીને DRHP અથવા RHP PDF ફાઈલ પસંદ કરો.')
      return
    }
    if (!settings?.has_api_key) {
      notify('red', 'પહેલાં સેટિંગ્સમાં તમારી Gemini API Key સેવ કરો.')
      setView('settings')
      return
    }
    const lowNum = upLow.trim() ? Number(upLow) : null
    const highNum = upHigh.trim() ? Number(upHigh) : null
    const lotNum = upLot.trim() ? Number(upLot) : null
    if (lowNum !== null && (!Number.isFinite(lowNum) || lowNum <= 0)) {
      notify('red', 'Price Band Low શૂન્યથી મોટી માન્ય સંખ્યા હોવી જોઈએ.')
      return
    }
    if (highNum !== null && (!Number.isFinite(highNum) || highNum <= 0)) {
      notify('red', 'Price Band High શૂન્યથી મોટી માન્ય સંખ્યા હોવી જોઈએ.')
      return
    }
    if (lowNum !== null && highNum !== null && lowNum > highNum) {
      notify('red', 'Price Band Low એ Price Band High કરતાં ઓછો અથવા બરાબર હોવો જોઈએ.')
      return
    }
    if (lotNum !== null && (!Number.isFinite(lotNum) || !Number.isInteger(lotNum) || lotNum <= 0)) {
      notify('red', 'Lot Size શૂન્યથી મોટો પૂર્ણાંક (whole number) હોવો જોઈએ.')
      return
    }
    setSubmitting(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      fd.append('category', upCategory)
      fd.append('document_type', upDocType)
      fd.append('analysis_mode', upMode)
      fd.append('company_name', upCompany)
      fd.append('model', upModel)
      if (upLow) fd.append('price_band_low', upLow)
      if (upHigh) fd.append('price_band_high', upHigh)
      if (upLot) fd.append('lot_size', upLot)
      if (upGmp) fd.append('gmp_text', upGmp)
      if (upAllot) fd.append('allotment_date_iso', upAllot)

      await uploadDrhp(fd)
      notify('green', 'PDF અપલોડ થઈ ગઈ! હવે Gemini ઓટોમેટિક 10-પાનાંનો રિપોર્ટ બનાવી રહ્યું છે...')
      setFile(null)
      setUpCompany('')
      setUpLow('')
      setUpHigh('')
      setUpLot('')
      setUpGmp('')
      setUpAllot('')
      await loadReports()
      setView('dashboard')
    } catch (err) {
      notify('red', err instanceof Error ? err.message : 'અપલોડ નિષ્ફળ ગયું')
    } finally {
      setSubmitting(false)
    }
  }

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault()
    setSavingSettings(true)
    try {
      const payload: { gemini_api_key?: string; default_model?: string } = {
        default_model: modelInput,
      }
      if (apiKeyInput.trim()) {
        payload.gemini_api_key = apiKeyInput.trim()
      }
      const updated = await saveSettings(payload)
      setSettings(updated)
      setApiKeyInput('')
      notify('green', 'સેટિંગ્સ સફળતાપૂર્વક સેવ થયા!')
    } catch (err) {
      notify('red', err instanceof Error ? err.message : 'સેવ કરવામાં ભૂલ')
    } finally {
      setSavingSettings(false)
    }
  }

  const statusBadge = (r: ReportSummary) => {
    if (r.status === 'completed') return <span className="badge b-green">✓ તૈયાર (10 પાનાં)</span>
    if (r.status === 'failed') return <span className="badge b-red">✕ ભૂલ આવી</span>
    return <span className="badge b-blue">⟳ ચાલુ ({r.progress}%)</span>
  }

  return (
    <div className="app-shell">
      {/* FLOATING ZOOM PILL */}
      {zoomPillVisible && (
        <div className="zoom-pill" role="status" aria-live="polite">
          🔍 {Math.round(zoom * 100)}%
        </div>
      )}

      {/* FLOATING TOAST — visible everywhere including full-screen Report Viewer! */}
      {toast && (
        <div className={`toast-float alert-${toast.type}`} role="status" aria-live="polite">
          {toast.type === 'green' ? <CheckCircle2 size={17} /> : <AlertCircle size={17} />}
          <span>{toast.text}</span>
          <button
            type="button"
            className="toast-close"
            aria-label="બંધ કરો"
            onClick={() => setToast(null)}
          >
            <X size={15} />
          </button>
        </div>
      )}

      {mobileMenuOpen && (
        <div className="mobile-backdrop" onClick={() => setMobileMenuOpen(false)} />
      )}

      {/* SIDEBAR (fixed drawer on <= 980px) */}
      <aside className={`sidebar ${mobileMenuOpen ? 'open' : ''}`}>
        <div className="brand-box" style={{ justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 11 }}>
            <div className="brand-logo">
              <TrendingUp size={22} color="#fff" strokeWidth={2.5} />
            </div>
            <div>
              <div className="brand-title">IPO Terminal</div>
              <div className="brand-sub">Blue • White • Black Edition</div>
            </div>
          </div>
          {mobileMenuOpen && (
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label="મેનૂ બંધ કરો"
              onClick={() => setMobileMenuOpen(false)}
            >
              <X size={17} />
            </button>
          )}
        </div>

        <button className={`nav-btn ${view === 'dashboard' ? 'active' : ''}`} onClick={() => navigate('dashboard')}>
          <LayoutDashboard size={17} /> ડેશબોર્ડ &amp; રિપોર્ટ્સ
        </button>
        <button className={`nav-btn nav-cta ${view === 'upload' ? 'active' : ''}`} onClick={() => navigate('upload')}>
          <FileUp size={17} /> + નવો DRHP / RHP અપલોડ
        </button>
        <button className={`nav-btn ${view === 'compare' ? 'active' : ''}`} onClick={() => navigate('compare')}>
          <GitCompare size={17} /> IPO સરખામણી ({compareIds.length})
        </button>
        <button className={`nav-btn ${view === 'settings' ? 'active' : ''}`} onClick={() => navigate('settings')}>
          <Settings size={17} /> Gemini &amp; સેટિંગ્સ
        </button>

        <div className="sidebar-status">
          <div style={{ fontWeight: 800, color: '#93C5FD', marginBottom: 4 }}>સિસ્ટમ સ્ટેટસ</div>
          <div className="status-row">
            <span>
              <span
                className="status-dot"
                style={{ background: settings?.has_api_key ? '#10b981' : '#f59e0b' }}
              />
              Gemini API Key
            </span>
            <b>{settings?.has_api_key ? 'કનેક્ટેડ' : 'બાકી'}</b>
          </div>
          <div className="status-row">
            <span>
              <span
                className="status-dot"
                style={{ background: settings?.browser_available ? '#10b981' : '#ef4444' }}
              />
              PDF Engine
            </span>
            <b>{settings?.browser_available ? 'Chrome ✓' : 'નથી'}</b>
          </div>
          <div className="status-row">
            <span>મોડેલ</span>
            <b style={{ color: '#dbeafe' }}>{settings?.default_model || 'gemini-3.5-flash-lite'}</b>
          </div>
        </div>
      </aside>

      {/* MAIN CONTENT */}
      <main className="main-area">
        {/* MOBILE TOP BAR (<= 980px) */}
        <div className="mobile-topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label="મેનૂ ખોલો"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu size={18} />
            </button>
            <div style={{ fontWeight: 800, fontSize: 14 }}>IPO Terminal</div>
          </div>
          <div style={{ fontSize: 10.5, color: '#93c5fd', fontWeight: 700 }}>
            {settings?.has_api_key ? '● API OK' : '○ API બાકી'}
          </div>
        </div>

        {view === 'viewer' && selectedReport ? (
          <div className="viewer-wrap">
            <div className="viewer-bar">
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <button className="btn btn-outline" style={{ padding: '6px 11px' }} onClick={() => navigate('dashboard')}>
                  <ArrowLeft size={14} /> પાછા
                </button>
                <div>
                  <div style={{ fontWeight: 800, fontSize: 14.5 }}>
                    {selectedReport.company_name}
                    <span className="badge b-blue" style={{ marginLeft: 8 }}>{selectedReport.category}</span>
                  </div>
                  <div style={{ fontSize: 10.5, color: '#93C5FD' }}>
                    {selectedReport.verdict_badge || ''} • 10-Page Blueprint Report
                  </div>
                </div>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <div className="zoom-controls" title="Zoom (Ctrl + / Ctrl - / Ctrl 0)">
                  <button type="button" className="zoom-btn" onClick={() => applyZoom(zoom - 0.1)} aria-label="Zoom out">−</button>
                  <button type="button" className="zoom-btn zoom-val" onClick={() => applyZoom(1.0)} aria-label="Reset zoom">{Math.round(zoom * 100)}%</button>
                  <button type="button" className="zoom-btn" onClick={() => applyZoom(zoom + 0.1)} aria-label="Zoom in">+</button>
                </div>
                <button
                  className="btn btn-outline"
                  onClick={() => setEvidenceOpen((v) => !v)}
                  title="PDF પુરાવા (Row-Check), Accounting Cross-Check & Scorecard જુઓ"
                >
                  <FileSearch size={14} /> પુરાવા
                </button>
                <button
                  className="btn btn-outline"
                  disabled={rerenderBusy || selectedReport.is_demo || !selectedReport.has_stages}
                  title={
                    selectedReport.is_demo
                      ? 'ડેમો રિપોર્ટ લૉક છે'
                      : !selectedReport.has_stages
                        ? 'Saved calculate.json ઉપલબ્ધ નથી'
                        : 'Gemini API વગર 3 સેકન્ડમાં HTML/PDF ફરીથી બનાવો'
                  }
                  onClick={() => handleRerender(selectedReport.id)}
                >
                  <Zap size={14} /> {rerenderBusy ? 'Re-render...' : 'Re-render'}
                </button>
                <button
                  className="btn btn-outline"
                  disabled={enrichBusy || selectedReport.is_demo}
                  title={selectedReport.is_demo ? 'વેરિફાઈડ ડેમો રિપોર્ટ ઓવરરાઈટ કરી શકાતો નથી' : undefined}
                  onClick={() => handleEnrichWeb(selectedReport.id)}
                >
                  <Sparkles size={14} /> {enrichBusy ? 'શોધાઈ રહ્યું છે...' : selectedReport.is_demo ? 'ડેમો (લૉક)' : 'ઇન્ટરનેટથી અપડેટ'}
                </button>
                <button
                  className="btn btn-outline"
                  disabled={regenBusy}
                  onClick={() => handleRegenPdf(selectedReport.id)}
                >
                  <RefreshCw size={14} /> {regenBusy ? 'બની રહ્યું છે...' : 'PDF ફરી બનાવો'}
                </button>
                <a
                  className="btn btn-dark"
                  href={`/api/reports/${selectedReport.id}/html?t=${viewerBust}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  <ExternalLink size={14} /> નવા ટેબમાં
                </a>
                {selectedReport.has_pdf ? (
                  <a
                    className="btn btn-primary"
                    href={`/api/reports/${selectedReport.id}/pdf`}
                    download
                  >
                    <Download size={14} /> PDF ડાઉનલોડ
                  </a>
                ) : (
                  <button className="btn btn-primary" disabled title="PDF બની નથી — પહેલા 'PDF ફરી બનાવો' દબાવો">
                    <Download size={14} /> PDF નથી
                  </button>
                )}
              </div>
            </div>
            <iframe
              ref={viewerIframeRef}
              onLoad={handleIframeLoad}
              key={`${selectedReport.id}-${viewerBust}`}
              className="viewer-iframe"
              title={selectedReport.company_name}
              src={`/api/reports/${selectedReport.id}/html?t=${viewerBust}`}
            />
            {evidenceOpen && (
              <>
                <div className="drawer-backdrop" onClick={() => setEvidenceOpen(false)} />
                <aside className="evidence-drawer" aria-label="પુરાવા અને ચકાસણી">
                  <div className="drawer-hdr">
                    <div>
                      <div style={{ fontWeight: 800, fontSize: 14 }}>🔍 પુરાવા &amp; ઓડિટ પેનલ</div>
                      <div style={{ fontSize: 10.5, color: '#93c5fd' }}>{selectedReport.company_name}</div>
                    </div>
                    <button type="button" className="mobile-menu-btn" aria-label="બંધ કરો" onClick={() => setEvidenceOpen(false)}>
                      <X size={16} />
                    </button>
                  </div>
                  <div className="drawer-body">
                    <div className="drawer-sec">
                      <div className="drawer-sec-title">🧮 Accounting Cross-Check</div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginBottom: 6 }}>
                        {(selectedReport.report_data?.accounting_checks?.badges || []).map((b, i) => (
                          <span key={i} className={`badge b-${b.tone === 'green' ? 'green' : b.tone === 'red' ? 'red' : b.tone === 'amber' ? 'amber' : 'blue'}`}>
                            {b.label}
                          </span>
                        ))}
                        {!(selectedReport.report_data?.accounting_checks?.badges || []).length && (
                          <span style={{ fontSize: 11, color: '#475569' }}>કોઈ Cross-Check ડેટા નથી.</span>
                        )}
                      </div>
                      {(selectedReport.report_data?.accounting_checks?.errors || []).map((err, i) => (
                        <div key={i} className="ev-note ev-err">✕ {err}</div>
                      ))}
                      {(selectedReport.report_data?.accounting_checks?.warnings || []).map((w, i) => (
                        <div key={i} className="ev-note ev-warn">⚠ {w}</div>
                      ))}
                    </div>

                    <div className="drawer-sec">
                      <div className="drawer-sec-title">
                        📄 PDF Row-Check પુરાવા{' '}
                        {selectedReport.report_data?.provenance_summary?.total ? (
                          <span className="badge b-blue">
                            {selectedReport.report_data.provenance_summary.verified}/{selectedReport.report_data.provenance_summary.total} Verified
                          </span>
                        ) : null}
                      </div>
                      {(selectedReport.report_data?.evidence || []).length === 0 ? (
                        <div style={{ fontSize: 11.2, color: '#475569' }}>આ રિપોર્ટ માટે PDF Row-Check પુરાવા ઉપલબ્ધ નથી (ડેમો અથવા PDF વગરનો રિપોર્ટ).</div>
                      ) : (
                        (selectedReport.report_data?.evidence || []).map((ev, idx) => (
                          <div key={idx} className="ev-row">
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                              <b style={{ fontSize: 11.2 }}>{ev.field}</b>
                              <span className={`badge ${ev.verified ? 'b-green' : ev.source === 'derived_from_pnl' ? 'b-blue' : 'b-amber'}`}>
                                {ev.verified ? '✓ Verified' : ev.source === 'derived_from_pnl' ? '≈ P&L Derived' : ev.source === 'no_pdf' ? 'No PDF' : '⚠ Unverified'}
                              </span>
                            </div>
                            <div style={{ fontSize: 11, color: '#0f172a', marginTop: 2 }}>
                              મૂલ્ય: <b>{String(ev.value ?? 'NA')}</b> {ev.page ? `• પાનું ${ev.page}` : ''}
                            </div>
                            {ev.note && <div style={{ fontSize: 10.2, color: '#475569', marginTop: 1 }}>{ev.note}</div>}
                          </div>
                        ))
                      )}
                    </div>

                    <div className="drawer-sec">
                      <div className="drawer-sec-title">🎯 Deterministic 5-Pillar Scorecard</div>
                      {(selectedReport.report_data?.computed?.scorecard?.items || []).length === 0 ? (
                        <div style={{ fontSize: 11.2, color: '#475569' }}>Scorecard ડેટા અપ્રાપ્ય.</div>
                      ) : (
                        (selectedReport.report_data?.computed?.scorecard?.items || []).map((sc, i) => (
                          <div key={i} className="ev-row">
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                              <b style={{ fontSize: 11.2 }}>{sc.label}</b>
                              <span className={`badge ${sc.tone === 'green' ? 'b-green' : sc.tone === 'red' ? 'b-red' : sc.tone === 'dark' ? 'b-black' : 'b-amber'}`}>
                                {sc.score}
                              </span>
                            </div>
                            {selectedReport.report_data?.computed?.scorecard?.reasons?.[sc.label] && (
                              <div style={{ fontSize: 10.2, color: '#475569', marginTop: 2 }}>
                                {selectedReport.report_data.computed.scorecard.reasons[sc.label]}
                              </div>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                </aside>
              </>
            )}
          </div>
        ) : (
          <>
            <header className="topbar">
              <div>
                <h1>
                  {view === 'dashboard' && '📊 IPO રિસર્ચ ટર્મિનલ'}
                  {view === 'upload' && '📤 નવો DRHP / RHP PDF અપલોડ કરો'}
                  {view === 'compare' && '⚖️ Side-by-Side IPO સરખામણી'}
                  {view === 'settings' && '⚙️ Gemini API & સિસ્ટમ સેટિંગ્સ'}
                </h1>
                <p>
                  {view === 'dashboard' && 'Mainboard અને SME IPO માટે ઓટોમેટિક 10-પાનાંના Blue / White / Black ગુજરાતી રિસર્ચ રિપોર્ટ્સ'}
                  {view === 'upload' && 'કોઈ પણ કંપનીનો DRHP/RHP PDF આપો — Gemini + Python એન્જિન + લાઈવ ડેટા સાથે આ જ ફોર્મેટમાં રિપોર્ટ બનશે'}
                  {view === 'compare' && '2 થી 4 પૂર્ણ IPO રિપોર્ટ્સના આંકડા, વેલ્યુએશન, કેશ ફ્લો અને સ્કોરકાર્ડની સીધી તુલના કરો'}
                  {view === 'settings' && 'તમારી Google Gemini API Key, SEBI નિયમો અને સુરક્ષિત Backup અહીં મેનેજ કરો'}
                </p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <a className="btn btn-outline" href={SAFE_BACKUP_URL} download title="API key વગર બધા રિપોર્ટ્સનો સુરક્ષિત ZIP બેકઅપ">
                  <Archive size={14} /> Backup ZIP
                </a>
                <button className="btn btn-outline" onClick={loadReports}>
                  <RefreshCw size={14} /> રિફ્રેશ
                </button>
                {view !== 'upload' && (
                  <button className="btn btn-primary" onClick={() => setView('upload')}>
                    <Sparkles size={14} /> નવો રિપોર્ટ બનાવો
                  </button>
                )}
              </div>
            </header>

            <div className="content-scroll">
              {/* ==================== DASHBOARD ==================== */}
              {view === 'dashboard' && (
                <>
                  {!settings?.has_api_key && (
                    <div className="alert alert-blue" style={{ justifyContent: 'space-between' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <KeyRound size={17} />
                        <span>
                          નવો DRHP અપલોડ કરવા માટે પહેલાં તમારી <b>Gemini API Key</b> સેટ કરો. (નીચે Oswal Cables નો વેરિફાઈડ ડેમો રિપોર્ટ તરત ખોલી શકો છો!)
                        </span>
                      </div>
                      <button className="btn btn-primary" onClick={() => setView('settings')}>
                        API Key સેટ કરો
                      </button>
                    </div>
                  )}

                  <div className="stats-grid">
                    <div className="stat-card dark">
                      <div className="stat-label">કુલ રિપોર્ટ્સ</div>
                      <div className="stat-value">{totalCount}</div>
                      <div className="stat-hint">તૈયાર: {completedCount} રિપોર્ટ્સ</div>
                    </div>
                    <div className="stat-card">
                      <div className="stat-label">Mainboard IPO</div>
                      <div className="stat-value">{mainboardCount}</div>
                      <div className="stat-hint">NSE &amp; BSE લિસ્ટિંગ</div>
                    </div>
                    <div className="stat-card" style={{ borderTopColor: '#0a0f1c' }}>
                      <div className="stat-label">SME IPO</div>
                      <div className="stat-value">{smeCount}</div>
                      <div className="stat-hint">NSE Emerge / BSE SME</div>
                    </div>
                    <div className="stat-card">
                      <div className="stat-label">રિપોર્ટ ફોર્મેટ</div>
                      <div className="stat-value" style={{ fontSize: 18, color: '#1d4ed8' }}>10 પાનાં A4</div>
                      <div className="stat-hint">Blue / White / Black + PDF</div>
                    </div>
                  </div>

                  <div className="filter-bar">
                    <div className="pill-tabs">
                      {['All', 'Mainboard', 'SME'].map((cat) => (
                        <button
                          key={cat}
                          className={`pill-tab ${categoryFilter === cat ? 'active' : ''}`}
                          onClick={() => setCategoryFilter(cat)}
                        >
                          {cat === 'All' ? 'બધા' : cat}
                        </button>
                      ))}
                    </div>
                    <div style={{ position: 'relative' }}>
                      <Search
                        size={15}
                        style={{ position: 'absolute', left: 10, top: 10, color: '#64748b' }}
                      />
                      <input
                        className="search-input"
                        placeholder="કંપનીનું નામ શોધો..."
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                      />
                    </div>
                  </div>

                  {loading ? (
                    <div className="panel">લોડ થઈ રહ્યું છે...</div>
                  ) : reports.length === 0 ? (
                    <div className="panel" style={{ textAlign: 'center', padding: 48 }}>
                      <FileText size={40} color="#1d4ed8" style={{ marginBottom: 10 }} />
                      <h3 style={{ marginBottom: 6 }}>હજુ કોઈ રિપોર્ટ નથી</h3>
                      <p style={{ color: '#475569', fontSize: 12.5, marginBottom: 16 }}>
                        તમારો પહેલો Mainboard અથવા SME DRHP/RHP PDF અપલોડ કરીને ઓટોમેટિક રિપોર્ટ બનાવો.
                      </p>
                      <button className="btn btn-primary" onClick={() => setView('upload')}>
                        + DRHP / RHP અપલોડ કરો
                      </button>
                    </div>
                  ) : (
                    reports.map((r) => (
                      <div key={r.id} className="report-card">
                        <div>
                          <div className="rc-title">
                            <span>{r.company_name}</span>
                            <span className="badge b-black">{r.category}</span>
                            <span className="badge b-blue">{r.document_type}</span>
                            {r.is_demo && <span className="badge b-amber">★ વેરિફાઈડ ડેમો</span>}
                            {statusBadge(r)}
                          </div>
                          <div className="rc-meta">
                            <span>પ્રાઈસ બેન્ડ: <b>{r.price_band_high ? `₹${r.price_band_low ?? ''}–₹${r.price_band_high}` : 'TBD'}</b></span>
                            <span>સાઈઝ: <b>{r.issue_size_cr ? `₹${r.issue_size_cr} Cr` : 'TBD'}</b></span>
                            <span>GMP*: <b>{r.gmp_text || 'NA'}</b></span>
                            <span>મોડેલ: <b>{r.model_used || '—'}</b></span>
                          </div>
                          {r.verdict_badge && r.status === 'completed' && (
                            <div style={{ marginTop: 8, fontSize: 11.4, fontWeight: 700, color: '#1e3a8a' }}>
                              {r.verdict_badge} — {r.verdict_label}
                            </div>
                          )}
                          {(r.status === 'queued' || r.status === 'processing') && (
                            <div>
                              <div className="progress-track">
                                <div className="progress-fill" style={{ width: `${r.progress}%` }} />
                              </div>
                              <div style={{ fontSize: 11, color: '#1d4ed8', fontWeight: 600, marginTop: 4 }}>
                                {r.stage_message}
                              </div>
                            </div>
                          )}
                          {r.status === 'failed' && r.error_message && (
                            <div style={{ marginTop: 6, fontSize: 11.2, color: '#991b1b', fontWeight: 600 }}>
                              ભૂલ: {r.error_message}
                            </div>
                          )}
                        </div>
                        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                          {(r.status === 'queued' || r.status === 'processing') && (
                            <button className="btn btn-danger" onClick={() => handleCancelJob(r)} title="ચાલુ વિશ્લેષણ રદ કરો">
                              <Square size={13} /> રદ કરો
                            </button>
                          )}
                          {r.status === 'failed' && !r.is_demo && (
                            <button
                              className="btn btn-primary"
                              onClick={async () => {
                                try {
                                  await retryReport(r.id)
                                  notify('green', 'ફરીથી વિશ્લેષણ શરૂ થયું!')
                                  loadReports()
                                } catch (e) {
                                  notify('red', e instanceof Error ? e.message : 'Retry નિષ્ફળ')
                                }
                              }}
                            >
                              <RefreshCw size={14} /> ફરી ચલાવો
                            </button>
                          )}
                          {r.status === 'completed' && (
                            <button
                              className={`btn ${compareIds.includes(r.id) ? 'btn-primary' : 'btn-outline'}`}
                              title="સરખામણી માટે પસંદ કરો"
                              onClick={() => handleToggleCompare(r.id)}
                            >
                              <GitCompare size={13} /> {compareIds.includes(r.id) ? 'પસંદ કરેલ' : 'સરખાવો'}
                            </button>
                          )}
                          {r.status === 'completed' && r.has_html && (
                            <button className="btn btn-dark" onClick={() => handleOpenReport(r)}>
                              <FileText size={14} /> રિપોર્ટ જુઓ
                            </button>
                          )}
                          {r.status === 'completed' && (
                            r.has_pdf ? (
                              <a className="btn btn-primary" href={`/api/reports/${r.id}/pdf`} download>
                                <Download size={14} /> PDF
                              </a>
                            ) : (
                              <button className="btn btn-primary" disabled title="PDF બની નથી">
                                <Download size={14} /> PDF નથી
                              </button>
                            )
                          )}
                          <button className="btn btn-danger" onClick={() => handleDelete(r)} title="ડિલીટ">
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </>
              )}

              {/* ==================== UPLOAD ==================== */}
              {view === 'upload' && (
                <form className="panel" onSubmit={handleUploadSubmit}>
                  <div className="panel-dark-hdr">
                    <h2 style={{ fontSize: 16, fontWeight: 800 }}>ઓટોમેટિક DRHP / RHP વિશ્લેષણ પાઈપલાઈન</h2>
                    <p style={{ fontSize: 11.2, color: '#bfdbfe', marginTop: 3 }}>
                      Step 1: Gemini + PyMuPDF Tables થી PDF ડેટા → Step 2: લાઈવ પબ્લિક સોર્સ (Screener.in, Groww, Transique Anchor, IPOMaster GMP, News RSS) → Step 3: Python ગણતરી → 10-પાનાંનો Blue/White/Black PDF
                    </p>
                  </div>

                  <div
                    className={`dropzone ${dragActive ? 'drag' : ''}`}
                    onClick={() => fileInputRef.current?.click()}
                    onDragOver={(e) => {
                      e.preventDefault()
                      setDragActive(true)
                    }}
                    onDragLeave={() => setDragActive(false)}
                    onDrop={(e) => {
                      e.preventDefault()
                      setDragActive(false)
                      const dropped = e.dataTransfer.files?.[0]
                      if (dropped && dropped.name.toLowerCase().endsWith('.pdf')) {
                        setFile(dropped)
                      } else {
                        notify('red', 'માત્ર .PDF ફાઈલ જ અપલોડ કરો.')
                      }
                    }}
                  >
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".pdf"
                      hidden
                      onChange={(e) => setFile(e.target.files?.[0] || null)}
                    />
                    <FileUp size={36} color="#1d4ed8" style={{ marginBottom: 8 }} />
                    {file ? (
                      <>
                        <div style={{ fontSize: 14, fontWeight: 800, color: '#0a0f1c' }}>{file.name}</div>
                        <div style={{ fontSize: 11.5, color: '#1d4ed8', fontWeight: 600, marginTop: 3 }}>
                          {(file.size / (1024 * 1024)).toFixed(2)} MB — બદલવા માટે ક્લિક કરો
                        </div>
                      </>
                    ) : (
                      <>
                        <div style={{ fontSize: 14, fontWeight: 800, color: '#0a0f1c' }}>
                          DRHP અથવા RHP PDF અહીં ખેંચીને મૂકો (અથવા ક્લિક કરો)
                        </div>
                        <div style={{ fontSize: 11.2, color: '#475569', marginTop: 4 }}>
                          500+ પાનાંના Mainboard અને SME બંને PDF સપોર્ટેડ છે (મહત્તમ 120 MB)
                        </div>
                      </>
                    )}
                  </div>

                  <div className="form-grid">
                    <div className="field">
                      <label>કંપનીનું નામ (વૈકલ્પિક — PDF માંથી ઓટોમેટિક પણ લેશે)</label>
                      <input
                        placeholder="દા.ત. ABC Industries Limited"
                        value={upCompany}
                        onChange={(e) => setUpCompany(e.target.value)}
                      />
                    </div>
                    <div className="field">
                      <label>IPO કેટેગરી</label>
                      <select value={upCategory} onChange={(e) => setUpCategory(e.target.value as 'Mainboard' | 'SME')}>
                        <option value="Mainboard">Mainboard IPO (NSE &amp; BSE)</option>
                        <option value="SME">SME IPO (NSE Emerge / BSE SME)</option>
                      </select>
                    </div>
                    <div className="field">
                      <label>દસ્તાવેજ પ્રકાર</label>
                      <select value={upDocType} onChange={(e) => setUpDocType(e.target.value as 'DRHP' | 'RHP')}>
                        <option value="DRHP">DRHP (Draft Red Herring Prospectus)</option>
                        <option value="RHP">RHP (Red Herring Prospectus)</option>
                      </select>
                    </div>
                    <div className="field">
                      <label>વિશ્લેષણ મોડ (Fast vs Deep Forensic)</label>
                      <select value={upMode} onChange={(e) => setUpMode(e.target.value as 'fast' | 'deep')}>
                        <option value="fast">⚡ Fast Mode (~45–60s • Tables + Cross-Check • ઓછો Quota)</option>
                        <option value="deep">🔬 Deep Mode (~90–180s • Calibrated TOC ~6.5–7.5L chars + 2-Step Forensic)</option>
                      </select>
                    </div>
                    <div className="field">
                      <label>Gemini AI મોડેલ</label>
                      <select value={upModel} onChange={(e) => setUpModel(e.target.value)}>
                        {(settings?.available_models || [{ id: 'gemini-3.5-flash-lite', name: 'Gemini 3.5 Flash-Lite (Ultra Fast ⚡)', description: '' }]).map((m) => (
                          <option key={m.id} value={m.id}>{m.name}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div style={{ background: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: 9, padding: 14, marginBottom: 16 }}>
                    <div style={{ fontSize: 11.5, fontWeight: 800, color: '#1e3a8a', marginBottom: 10 }}>
                      વૈકલ્પિક મેન્યુઅલ વિગતો (ખાલી રાખો તો ઓટોમેટિક લાઈવ શોધશે)
                    </div>
                    <div className="form-grid" style={{ marginBottom: 0 }}>
                      <div className="field"><label>Price Band Low (₹)</label><input type="number" min="0.01" step="0.01" placeholder="દા.ત. 100" value={upLow} onChange={(e) => setUpLow(e.target.value)} /></div>
                      <div className="field"><label>Price Band High / Cap (₹)</label><input type="number" min="0.01" step="0.01" placeholder="દા.ત. 106" value={upHigh} onChange={(e) => setUpHigh(e.target.value)} /></div>
                      <div className="field"><label>Lot Size (શેર)</label><input type="number" min="1" step="1" placeholder="દા.ત. 141" value={upLot} onChange={(e) => setUpLot(e.target.value)} /></div>
                      <div className="field"><label>GMP નોંધ (બિનસત્તાવાર)</label><input placeholder="દા.ત. ~₹15 (+12%)" value={upGmp} onChange={(e) => setUpGmp(e.target.value)} /></div>
                      <div className="field"><label>એલોટમેન્ટ તારીખ (30/90d લોક-ઈન માટે)</label><input type="date" value={upAllot} onChange={(e) => setUpAllot(e.target.value)} /></div>
                    </div>
                  </div>

                  <button className="btn btn-primary" style={{ padding: '11px 22px', fontSize: 13 }} type="submit" disabled={submitting}>
                    <Sparkles size={16} /> {submitting ? 'અપલોડ થઈ રહ્યું છે...' : 'ઓટોમેટિક 10-પાનાંનો રિપોર્ટ બનાવો'}
                  </button>
                </form>
              )}

              {/* ==================== COMPARE ==================== */}
              {view === 'compare' && (
                <div className="panel" style={{ maxWidth: '100%' }}>
                  <div className="panel-dark-hdr" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
                    <div>
                      <h2 style={{ fontSize: 16, fontWeight: 800 }}>2 થી 4 IPOs ની Side-by-Side સરખામણી</h2>
                      <p style={{ fontSize: 11.2, color: '#bfdbfe', marginTop: 3 }}>
                        નીચેથી પૂર્ણ થયેલા રિપોર્ટ્સ પસંદ કરો અને એક જ નજરમાં વેલ્યુએશન, કેશ ફ્લો અને સ્કોરકાર્ડ સરખાવો.
                      </p>
                    </div>
                    <button className="btn btn-primary" disabled={compareIds.length < 2 || compareBusy} onClick={() => handleRunCompare()}>
                      <GitCompare size={14} /> {compareBusy ? 'લોડ થાય છે...' : `સરખામણી જુઓ (${compareIds.length})`}
                    </button>
                  </div>

                  <div className="compare-picker">
                    {reports.filter((r) => r.status === 'completed').map((r) => {
                      const active = compareIds.includes(r.id)
                      return (
                        <button
                          key={r.id}
                          type="button"
                          className={`cmp-chip ${active ? 'active' : ''}`}
                          onClick={() => handleToggleCompare(r.id)}
                        >
                          <span>{active ? '✓ ' : '+ '}{r.company_name}</span>
                          <span className="badge b-blue">{r.category}</span>
                        </button>
                      )
                    })}
                    {reports.filter((r) => r.status === 'completed').length < 2 && (
                      <div style={{ fontSize: 12, color: '#475569' }}>સરખામણી માટે ઓછામાં ઓછા 2 પૂર્ણ રિપોર્ટ્સ હોવા જરૂરી છે.</div>
                    )}
                  </div>

                  {compareItems.length >= 2 && (
                    <div className="compare-table-wrap">
                      <table className="compare-table">
                        <thead>
                          <tr>
                            <th>મેટ્રિક</th>
                            {compareItems.map((it) => (
                              <th key={it.id}>
                                <div style={{ fontWeight: 800 }}>{it.company_name}</div>
                                <div style={{ fontSize: 10, color: '#93c5fd' }}>{it.category} • {it.document_type}</div>
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          <tr><td><b>પ્રાઈસ બેન્ડ</b></td>{compareItems.map((it) => <td key={it.id}>{it.price_band_high ? `₹${it.price_band_low ?? ''}–₹${it.price_band_high}` : 'TBD'}</td>)}</tr>
                          <tr><td><b>ઈશ્યૂ સાઈઝ (Fresh / OFS)</b></td>{compareItems.map((it) => <td key={it.id}>{it.issue_size_cr ? `₹${it.issue_size_cr.toFixed(1)} Cr` : 'TBD'}{it.fresh_pct != null ? ` (${it.fresh_pct.toFixed(0)}% / ${(it.ofs_pct ?? 0).toFixed(0)}%)` : ''}</td>)}</tr>
                          <tr><td><b>Post-IPO માર્કેટ કેપ</b></td>{compareItems.map((it) => <td key={it.id}>{it.post_mcap_cr ? `₹${it.post_mcap_cr.toLocaleString('en-IN', { maximumFractionDigits: 0 })} Cr` : 'NA'}</td>)}</tr>
                          <tr><td><b>મિનિમમ રિટેલ રોકાણ</b></td>{compareItems.map((it) => <td key={it.id}>{it.retail_min_amt ? `₹${it.retail_min_amt.toLocaleString('en-IN')}` : 'TBD'}</td>)}</tr>
                          <tr><td><b>GMP &amp; અંદાજિત લિસ્ટિંગ</b></td>{compareItems.map((it) => <td key={it.id}>{it.gmp_text || 'NA'}{it.gmp_premium_pct != null ? ` (${it.gmp_premium_pct >= 0 ? '+' : ''}${it.gmp_premium_pct.toFixed(1)}%)` : ''}</td>)}</tr>
                          <tr><td><b>FY આવક / PAT</b></td>{compareItems.map((it) => <td key={it.id}>{it.fy_rev_cr != null ? `₹${it.fy_rev_cr.toFixed(1)} Cr` : 'NA'} / {it.fy_pat_cr != null ? `₹${it.fy_pat_cr.toFixed(1)} Cr` : 'NA'}</td>)}</tr>
                          <tr><td><b>Rev / PAT CAGR</b></td>{compareItems.map((it) => <td key={it.id}>{it.rev_cagr_pct != null ? `${it.rev_cagr_pct.toFixed(1)}%` : 'NA'} / {it.pat_cagr_pct != null ? `${it.pat_cagr_pct.toFixed(1)}%` : 'NA'}</td>)}</tr>
                          <tr><td><b>EBITDA Margin / ROE / ROCE</b></td>{compareItems.map((it) => <td key={it.id}>{it.ebitda_margin_pct != null ? `${it.ebitda_margin_pct.toFixed(1)}%` : 'NA'} / {it.roe_pct != null ? `${it.roe_pct.toFixed(1)}%` : 'NA'} / {it.roce_pct != null ? `${it.roce_pct.toFixed(1)}%` : 'NA'}</td>)}</tr>
                          <tr><td><b>સંચિત CFO / PAT</b></td>{compareItems.map((it) => <td key={it.id} style={{ color: it.cum_cfo_pat_pct != null && it.cum_cfo_pat_pct < 0 ? '#991b1b' : '#0f172a', fontWeight: 700 }}>{it.cum_cfo_pat_pct != null ? `${it.cum_cfo_pat_pct.toFixed(1)}%` : 'NA'}</td>)}</tr>
                          <tr><td><b>D/E (Pre → Post)</b></td>{compareItems.map((it) => <td key={it.id}>{it.pre_de != null ? `${it.pre_de.toFixed(2)}x` : 'NA'} → {it.post_de != null ? `${it.post_de.toFixed(2)}x` : 'NA'}</td>)}</tr>
                          <tr><td><b>P/E (FY / H1 Ann.)</b></td>{compareItems.map((it) => <td key={it.id}><b>{it.pe_fy_post != null ? `${it.pe_fy_post.toFixed(1)}x` : 'NA'}</b> / {it.pe_stub_post != null ? `${it.pe_stub_post.toFixed(1)}x` : 'NA'}</td>)}</tr>
                          <tr><td><b>EV/EBITDA &amp; P/B (Post)</b></td>{compareItems.map((it) => <td key={it.id}>{it.ev_ebitda_fy != null ? `${it.ev_ebitda_fy.toFixed(1)}x` : 'NA'} | {it.pb_post != null ? `${it.pb_post.toFixed(2)}x` : 'NA'}</td>)}</tr>
                          <tr><td><b>Anchor MF% / સંખ્યા</b></td>{compareItems.map((it) => <td key={it.id}>{it.anchor_mf_pct != null ? `${it.anchor_mf_pct.toFixed(1)}%` : 'NA'} ({it.anchor_count ?? 0})</td>)}</tr>
                          <tr><td><b>BRLM Open +ve</b></td>{compareItems.map((it) => <td key={it.id}>{it.brlm_open_count ? `${it.brlm_open_pos ?? 0}/${it.brlm_open_count}` : 'NA'}</td>)}</tr>
                          <tr><td><b>Accounting / Row-Check</b></td>{compareItems.map((it) => <td key={it.id}>{it.ac_status || 'NA'} {it.prov_total ? `• ${it.prov_verified ?? 0}/${it.prov_total}` : ''}</td>)}</tr>
                          <tr><td><b>ચુકાદો</b></td>{compareItems.map((it) => <td key={it.id}><b>{it.verdict_badge || '—'}</b></td>)}</tr>
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              {/* ==================== SETTINGS ==================== */}
              {view === 'settings' && (
                <form className="panel" onSubmit={handleSaveSettings}>
                  <div className="panel-dark-hdr">
                    <h2 style={{ fontSize: 16, fontWeight: 800 }}>Gemini API Key અને ડિફોલ્ટ મોડેલ</h2>
                    <p style={{ fontSize: 11.2, color: '#bfdbfe', marginTop: 3 }}>
                      તમારી API Key ફક્ત તમારા કોમ્પ્યુટર પર લોકલ SQLite (`backend/data/ipo_terminal.db`) માં સેવ થાય છે.
                    </p>
                  </div>

                  <div className="field" style={{ marginBottom: 16 }}>
                    <label>
                      Google Gemini API Key{' '}
                      {settings?.has_api_key && (
                        <span className="badge b-green" style={{ marginLeft: 6 }}>
                          ✓ હાલની Key: {settings.masked_api_key}
                        </span>
                      )}
                    </label>
                    <input
                      type="password"
                      placeholder={settings?.has_api_key ? 'નવી Key બદલવા અહીં લખો (ખાલી રાખો તો જૂની રહેશે)' : 'AIza... અથવા તમારી Gemini API Key પેસ્ટ કરો'}
                      value={apiKeyInput}
                      onChange={(e) => setApiKeyInput(e.target.value)}
                    />
                    <div style={{ fontSize: 10.6, color: '#475569', marginTop: 5 }}>
                      Key મેળવવા: Google AI Studio (aistudio.google.com) → Get API key
                    </div>
                  </div>

                  <div className="field" style={{ marginBottom: 18 }}>
                    <label>ડિફોલ્ટ Gemini મોડેલ</label>
                    <select value={modelInput} onChange={(e) => setModelInput(e.target.value)}>
                      {(settings?.available_models || []).map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name} — {m.description}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div style={{ background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: 8, padding: 12, marginBottom: 14, fontSize: 11.4 }}>
                    <b>PDF એક્સપોર્ટ એન્જિન (Headless Chrome/Edge):</b>{' '}
                    {settings?.browser_available ? (
                      <span style={{ color: '#065f46', fontWeight: 700 }}>✓ મળ્યું ({settings.browser_path})</span>
                    ) : (
                      <span style={{ color: '#991b1b', fontWeight: 700 }}>✕ મળ્યું નથી — Google Chrome ઇન્સ્ટોલ કરો</span>
                    )}
                  </div>

                  {settings?.sebi_rules && (
                    <div className="sebi-card">
                      <div style={{ display: 'flex', alignItems: 'center', gap: 7, fontWeight: 800, color: '#1e3a8a', marginBottom: 5 }}>
                        <ShieldCheck size={16} /> SEBI નિયમ રૂપરેખા (sebi_rules.yaml v{settings.sebi_rules.version})
                      </div>
                      <div style={{ fontSize: 11.3, color: '#0f172a' }}>
                        હાલનો સક્રિય નિયમ: Mainboard <b>{settings.sebi_rules.mainboard_min_lots} lot</b> | SME <b>{settings.sebi_rules.sme_min_lots} lots (₹{settings.sebi_rules.sme_min_amount_rs.toLocaleString('en-IN')}+)</b>
                      </div>
                      {(settings.sebi_rules.upcoming_revisions || []).map((rev, i) => (
                        <div key={i} style={{ fontSize: 10.8, color: '#92400e', marginTop: 4, fontWeight: 600 }}>
                          🔔 આગામી ફેરફાર ({rev.approved_date}): {rev.rule} → ₹{rev.new_min_amount_rs.toLocaleString('en-IN')} ({rev.new_structure}) — અમલ: {rev.effective_from}
                        </div>
                      ))}
                    </div>
                  )}

                  <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
                    <button className="btn btn-primary" type="submit" disabled={savingSettings}>
                      <CheckCircle2 size={15} /> {savingSettings ? 'સેવ થઈ રહ્યું છે...' : 'સેટિંગ્સ સેવ કરો'}
                    </button>
                    <a className="btn btn-outline" href={SAFE_BACKUP_URL} download>
                      <Archive size={15} /> સુરક્ષિત Backup ZIP (API Key વગર)
                    </a>
                  </div>
                </form>
              )}
            </div>
          </>
        )}

        {/* MOBILE BOTTOM NAVIGATION BAR (<= 980px) */}
        <nav className="mobile-bottom-nav" aria-label="મોબાઈલ નેવિગેશન">
          <button
            type="button"
            className={`mbn-btn ${view === 'dashboard' || view === 'viewer' ? 'active' : ''}`}
            onClick={() => navigate('dashboard')}
          >
            <LayoutDashboard size={17} />
            <span>ડેશબોર્ડ</span>
          </button>
          <button
            type="button"
            className={`mbn-btn ${view === 'upload' ? 'active' : ''}`}
            onClick={() => navigate('upload')}
          >
            <FileUp size={17} />
            <span>અપલોડ</span>
          </button>
          <button
            type="button"
            className={`mbn-btn ${view === 'compare' ? 'active' : ''}`}
            onClick={() => navigate('compare')}
          >
            <GitCompare size={17} />
            <span>સરખામણી</span>
          </button>
          <button
            type="button"
            className={`mbn-btn ${view === 'settings' ? 'active' : ''}`}
            onClick={() => navigate('settings')}
          >
            <Settings size={17} />
            <span>સેટિંગ્સ</span>
          </button>
        </nav>
      </main>
    </div>
  )
}
