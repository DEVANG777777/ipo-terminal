"""FastAPI Server for Automatic IPO Research Terminal."""
from __future__ import annotations

import io
import json
import math
import os
import re
import shutil
import threading
import uuid
import zipfile
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Annotated, Optional

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .calculations import compute_all_metrics
from .config import (
    AVAILABLE_MODELS,
    DATA_DIR,
    DEFAULT_MODEL,
    FRONTEND_DIST,
    REPORTS_DIR,
    UPLOADS_DIR,
    find_browser_executable,
)
from .database import (
    create_report_job,
    delete_report,
    find_active_by_filename,
    get_report,
    get_report_stats,
    get_setting,
    init_db,
    list_reports,
    recover_stuck_jobs,
    set_setting,
    update_report,
)
from .gemini_pipeline import request_cancel, run_analysis_job
from .pdf_exporter import render_html_to_pdf
from .provenance import verify_report_evidence
from .report_renderer import render_report_html
from .schema import FieldEvidence, IPOReportData, ScoreItem
from .sebi_rules import get_sebi_rules_summary
from .seed_oswal import DEMO_ID, ensure_demo_seeded, get_seed_report_ids, mark_seed_deleted

MAX_UPLOAD_MB = 120
_ENRICH_LOCKS_GUARD = threading.Lock()
_ENRICH_LOCKS: dict[str, threading.Lock] = {}


def _get_enrich_lock(report_id: str) -> threading.Lock:
    with _ENRICH_LOCKS_GUARD:
        lock = _ENRICH_LOCKS.get(report_id)
        if lock is None:
            lock = threading.Lock()
            _ENRICH_LOCKS[report_id] = lock
        return lock


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    init_db()
    recover_stuck_jobs()
    ensure_demo_seeded()
    yield


app = FastAPI(title="IPO Research Terminal API", version="2.0.0", lifespan=_lifespan)


class SettingsPayload(BaseModel):
    gemini_api_key: Optional[str] = None
    clear_api_key: bool = False
    default_model: Optional[str] = None


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}••••••{key[-4:]}"


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "browser_available": bool(find_browser_executable()),
        "has_api_key": bool(get_setting("gemini_api_key") or os.getenv("GEMINI_API_KEY", "")),
    }


@app.get("/api/settings")
def get_settings() -> dict:
    key = get_setting("gemini_api_key") or os.getenv("GEMINI_API_KEY", "")
    model = get_setting("default_model") or DEFAULT_MODEL
    browser = find_browser_executable()
    return {
        "has_api_key": bool(key),
        "masked_api_key": _mask_key(key),
        "default_model": model,
        "available_models": AVAILABLE_MODELS,
        "browser_available": bool(browser),
        "browser_path": browser,
        "sebi_rules": get_sebi_rules_summary(),
    }


@app.post("/api/settings")
def update_settings(payload: SettingsPayload) -> dict:
    if payload.clear_api_key:
        set_setting("gemini_api_key", "")
    elif payload.gemini_api_key is not None:
        cleaned = payload.gemini_api_key.strip()
        # Protect against accidental empty-string overwrite wiping saved API key!
        if cleaned:
            set_setting("gemini_api_key", cleaned)
    if payload.default_model is not None:
        valid_ids = {m["id"] for m in AVAILABLE_MODELS}
        if payload.default_model not in valid_ids:
            raise HTTPException(status_code=400, detail="અમાન્ય Gemini મોડેલ ID")
        set_setting("default_model", payload.default_model)
    return get_settings()


@app.get("/api/reports")
def api_list_reports(category: Optional[str] = None, search: Optional[str] = None) -> dict:
    return {"reports": list_reports(category=category, search=search), "summary": get_report_stats()}


@app.get("/api/reports/compare")
def api_compare_reports(ids: str = Query(..., description="Comma-separated report IDs (2 to 4)")) -> dict:
    req_ids = [x.strip() for x in ids.split(",") if x.strip()]
    uniq_ids: list[str] = []
    for rid in req_ids:
        if rid not in uniq_ids:
            uniq_ids.append(rid)
    if len(uniq_ids) < 2 or len(uniq_ids) > 4:
        raise HTTPException(status_code=400, detail="સરખામણી માટે 2 થી 4 રિપોર્ટ પસંદ કરો.")

    items: list[dict] = []
    for rid in uniq_ids:
        r = get_report(rid)
        if not r or not r.get("report_data"):
            continue
        rd = r["report_data"]
        snap = rd.get("snapshot") or {}
        comp = rd.get("computed") or {}
        ipo = comp.get("ipo") or {}
        val = comp.get("valuation") or {}
        cagr = comp.get("cagr") or {}
        pms = comp.get("period_metrics") or []
        periods = (rd.get("financials") or {}).get("periods") or []
        fy_idx = next((i for i, p in enumerate(periods) if not p.get("is_stub")), 0)
        fy_p = periods[fy_idx] if periods else {}
        fy_pm = pms[fy_idx] if fy_idx < len(pms) else {}
        anch = rd.get("anchor") or {}
        brlm = comp.get("brlm") or {}
        ac = rd.get("accounting_checks") or {}
        ps = rd.get("provenance_summary") or {}
        sc = (comp.get("scorecard") or {}).get("items") or (rd.get("verdict") or {}).get("scoreboard") or []
        items.append({
            "id": r["id"],
            "company_name": r["company_name"],
            "category": r["category"],
            "document_type": r["document_type"],
            "is_demo": r["is_demo"],
            "price_band_low": snap.get("price_band_low"),
            "price_band_high": snap.get("price_band_high"),
            "issue_size_cr": snap.get("total_issue_cr"),
            "fresh_pct": ipo.get("fresh_pct"),
            "ofs_pct": ipo.get("ofs_pct"),
            "post_mcap_cr": ipo.get("post_mcap_cr"),
            "retail_min_amt": ipo.get("retail_min_amt"),
            "gmp_text": snap.get("gmp_text"),
            "gmp_premium_pct": ipo.get("gmp_premium_pct"),
            "est_listing_price": ipo.get("est_listing_price"),
            "fy_label": val.get("latest_fy_label") or fy_p.get("label") or "FY",
            "fy_rev_cr": fy_p.get("revenue_cr"),
            "fy_pat_cr": fy_p.get("pat_cr"),
            "ebitda_margin_pct": fy_pm.get("ebitda_margin"),
            "roe_pct": fy_pm.get("roe_pct"),
            "roce_pct": fy_pm.get("roce_pct"),
            "rev_cagr_pct": cagr.get("rev_pct"),
            "pat_cagr_pct": cagr.get("pat_pct"),
            "cum_cfo_pat_pct": cagr.get("cum_cfo_pat_pct"),
            "pre_de": fy_pm.get("de_ratio"),
            "post_de": val.get("post_de"),
            "pe_fy_post": val.get("pe_fy_post"),
            "pe_stub_post": val.get("pe_stub_post"),
            "ev_ebitda_fy": val.get("ev_ebitda_fy"),
            "pb_post": val.get("pb_post"),
            "anchor_mf_pct": anch.get("domestic_mf_pct"),
            "anchor_count": anch.get("investor_count"),
            "brlm_open_pos": brlm.get("open_pos"),
            "brlm_open_count": brlm.get("open_count"),
            "ac_status": ac.get("status"),
            "prov_verified": ps.get("verified"),
            "prov_total": ps.get("total"),
            "verdict_badge": r.get("verdict_badge"),
            "verdict_label": r.get("verdict_label"),
            "scoreboard": sc,
        })
    if len(items) < 2:
        raise HTTPException(status_code=404, detail="ઓછામાં ઓછા 2 પૂર્ણ રિપોર્ટ્સ સરખામણી માટે જરૂરી છે.")
    return {"items": items}


@app.get("/api/backup/export")
def api_export_safe_backup():
    """Exports a safe ZIP containing report metadata & generated HTML/PDF files.
    NEVER includes GEMINI_API_KEY, .env, SQLite DB, or raw uploaded copyrighted PDFs!
    """
    reports = list_reports()
    manifest_rows: list[dict] = []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for r in reports:
            full = get_report(r["id"])
            if not full:
                continue
            safe_row = {
                k: full.get(k)
                for k in (
                    "id", "company_name", "slug", "category", "document_type",
                    "status", "verdict_label", "verdict_badge", "price_band_low",
                    "price_band_high", "issue_size_cr", "gmp_text", "model_used",
                    "is_demo", "created_at", "updated_at", "report_data",
                )
            }
            manifest_rows.append(safe_row)
            for ext_key, sub in (("html_path", "html"), ("pdf_path", "pdf")):
                p_str = full.get(ext_key)
                if p_str and Path(p_str).exists():
                    p = Path(p_str)
                    zf.write(str(p), arcname=f"{sub}/{p.name}")
        zf.writestr(
            "reports_backup.json",
            json.dumps(
                {
                    "exported_at": datetime.now(timezone.utc).isoformat(),
                    "note": "Safe backup — excludes GEMINI_API_KEY, .env, SQLite DB, and raw uploaded DRHP/RHP PDFs.",
                    "reports_count": len(manifest_rows),
                    "reports": manifest_rows,
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
    buf.seek(0)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="ipo_terminal_safe_backup_{stamp}.zip"'},
    )


@app.get("/api/reports/{report_id}")
def api_get_report(report_id: str) -> dict:
    r = get_report(report_id)
    if not r:
        raise HTTPException(status_code=404, detail="રિપોર્ટ મળ્યો નથી")
    return r


@app.post("/api/reports/analyze")
async def api_analyze_drhp(
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File()],
    category: Annotated[str, Form()] = "Mainboard",
    document_type: Annotated[str, Form()] = "DRHP",
    analysis_mode: Annotated[str, Form()] = "fast",
    company_name: Annotated[str, Form()] = "",
    model: Annotated[str, Form()] = "",
    price_band_low: Annotated[Optional[str], Form()] = None,
    price_band_high: Annotated[Optional[str], Form()] = None,
    lot_size: Annotated[Optional[str], Form()] = None,
    gmp_text: Annotated[Optional[str], Form()] = None,
    allotment_date_iso: Annotated[Optional[str], Form()] = None,
    allow_duplicate: Annotated[bool, Form()] = False,
) -> dict:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="મહેરબાની કરીને માત્ર .PDF DRHP/RHP ફાઈલ અપલોડ કરો.")

    api_key = get_setting("gemini_api_key") or os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="પહેલાં 'સેટિંગ્સ' માં તમારી GEMINI_API_KEY દાખલ કરીને સેવ કરો.",
        )

    def _parse_pos_float(v: Optional[str], label: str) -> Optional[float]:
        if v is None or v.strip() == "":
            return None
        try:
            num = float(v.strip())
        except ValueError as err:
            raise HTTPException(status_code=400, detail=f"{label} માન્ય સંખ્યા હોવી જોઈએ.") from err
        if not math.isfinite(num) or num <= 0:
            raise HTTPException(status_code=400, detail=f"{label} શૂન્યથી મોટી માન્ય સંખ્યા હોવી જોઈએ.")
        return num

    def _parse_pos_int(v: Optional[str], label: str) -> Optional[int]:
        if v is None or v.strip() == "":
            return None
        raw = v.strip()
        try:
            num = float(raw)
        except ValueError as err:
            raise HTTPException(status_code=400, detail=f"{label} પૂર્ણાંક સંખ્યા હોવી જોઈએ.") from err
        if not math.isfinite(num) or num <= 0 or not num.is_integer():
            raise HTTPException(status_code=400, detail=f"{label} શૂન્યથી મોટો પૂર્ણાંક (whole number) હોવો જોઈએ.")
        return int(num)

    # Validate model ID, manual inputs, allotment date & duplicate active upload BEFORE writing to disk!
    chosen_model = model.strip() or get_setting("default_model") or DEFAULT_MODEL
    valid_model_ids = {m["id"] for m in AVAILABLE_MODELS}
    if chosen_model not in valid_model_ids:
        raise HTTPException(status_code=400, detail="અમાન્ય Gemini મોડેલ ID")

    pb_low_val = _parse_pos_float(price_band_low, "Price Band Low")
    pb_high_val = _parse_pos_float(price_band_high, "Price Band High")
    if pb_low_val is not None and pb_high_val is not None and pb_low_val > pb_high_val:
        raise HTTPException(status_code=400, detail="Price Band Low એ Price Band High કરતાં ઓછો અથવા બરાબર હોવો જોઈએ.")
    lot_val = _parse_pos_int(lot_size, "Lot Size")

    clean_allot: Optional[str] = None
    if allotment_date_iso and allotment_date_iso.strip():
        try:
            clean_allot = date.fromisoformat(allotment_date_iso.strip()).isoformat()
        except ValueError as err:
            raise HTTPException(status_code=400, detail="એલોટમેન્ટ તારીખ YYYY-MM-DD ફોર્મેટમાં હોવી જોઈએ.") from err

    if not allow_duplicate:
        dup = find_active_by_filename(file.filename)
        if dup:
            raise HTTPException(
                status_code=409,
                detail=f'"{file.filename}" પહેલેથી પ્રોસેસિંગમાં છે ({dup["progress"]}%). પૂર્ણ થાય તેની રાહ જુઓ અથવા રદ કરો.',
            )

    # Verify genuine PDF magic header bytes (%PDF-)
    first_chunk = await file.read(1024 * 1024)
    if not first_chunk or not first_chunk.lstrip().startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="આ માન્ય PDF ફાઈલ નથી (%PDF- હેડર મળ્યું નથી).")

    rid = str(uuid.uuid4())
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", file.filename)
    saved_path = UPLOADS_DIR / f"{rid}_{safe_name}"

    max_bytes = MAX_UPLOAD_MB * 1024 * 1024
    written = 0
    with open(saved_path, "wb") as out:
        chunk = first_chunk
        while chunk:
            written += len(chunk)
            if written > max_bytes:
                out.close()
                saved_path.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail=f"PDF ફાઈલ સાઈઝ {MAX_UPLOAD_MB} MB થી વધુ ન હોઈ શકે.")
            out.write(chunk)
            chunk = await file.read(1024 * 1024)

    overrides = {
        "category": category if category in ("Mainboard", "SME") else "Mainboard",
        "document_type": document_type if document_type in ("DRHP", "RHP") else "DRHP",
        "analysis_mode": analysis_mode if analysis_mode in ("fast", "deep") else "fast",
        "company_name": company_name.strip(),
        "price_band_low": pb_low_val,
        "price_band_high": pb_high_val,
        "lot_size": lot_val,
        "gmp_text": (gmp_text or "").strip(),
        "allotment_date_iso": clean_allot,
    }

    display_name = company_name.strip() or Path(file.filename).stem.replace("_", " ").title()

    create_report_job(
        company_name=display_name,
        slug=re.sub(r"[^a-zA-Z0-9]+", "_", display_name.lower()).strip("_")[:50] or "ipo",
        category=overrides["category"],
        document_type=overrides["document_type"],
        source_filename=file.filename,
        source_pdf_path=str(saved_path),
        model_used=chosen_model,
        overrides=overrides,
        report_id=rid,
    )

    background_tasks.add_task(
        run_analysis_job,
        rid,
        str(saved_path),
        overrides["category"],
        overrides["document_type"],
        display_name,
        chosen_model,
        overrides,
    )
    return {"id": rid, "status": "queued"}


@app.get("/api/reports/{report_id}/html")
def api_get_html(report_id: str) -> HTMLResponse:
    r = get_report(report_id)
    if not r or not r.get("html_path") or not Path(r["html_path"]).exists():
        raise HTTPException(status_code=404, detail="HTML રિપોર્ટ ઉપલબ્ધ નથી")
    return HTMLResponse(content=Path(r["html_path"]).read_text(encoding="utf-8"))


@app.get("/api/reports/{report_id}/pdf")
def api_get_pdf(report_id: str) -> FileResponse:
    r = get_report(report_id)
    if not r:
        raise HTTPException(status_code=404, detail="રિપોર્ટ મળ્યો નથી")
    pdf_path = r.get("pdf_path")
    if not pdf_path or not Path(pdf_path).exists():
        # Auto-try regenerating from HTML if HTML exists
        if r.get("html_path") and Path(r["html_path"]).exists():
            out = REPORTS_DIR / f"{report_id}_{r['slug']}.pdf"
            try:
                render_html_to_pdf(Path(r["html_path"]), out)
            except Exception as exc:
                raise HTTPException(status_code=503, detail=f"PDF બનાવવામાં ભૂલ (Chrome/Edge તપાસો): {exc}") from exc
            update_report(report_id, pdf_path=str(out))
            pdf_path = str(out)
        else:
            raise HTTPException(status_code=404, detail="PDF ઉપલબ્ધ નથી")
    dl_name = f"{r['slug']}_ipo_report.pdf"
    return FileResponse(path=pdf_path, media_type="application/pdf", filename=dl_name)


@app.post("/api/reports/{report_id}/cancel")
def api_cancel_report(report_id: str) -> dict:
    r = get_report(report_id)
    if not r:
        raise HTTPException(status_code=404, detail="રિપોર્ટ મળ્યો નથી")
    if r.get("status") not in ("queued", "processing"):
        return {"ok": True, "status": r.get("status"), "note": "not_running"}
    request_cancel(report_id)
    update_report(
        report_id,
        status="failed",
        progress=100,
        stage_message="યુઝર દ્વારા વિશ્લેષણ રદ કરવામાં આવ્યું.",
        error_message="વિશ્લેષણ રદ થયું — ફરી શરૂ કરવા Retry દબાવો.",
    )
    return {"ok": True, "status": "failed"}


@app.post("/api/reports/{report_id}/retry")
def api_retry_report(report_id: str, background_tasks: BackgroundTasks) -> dict:
    r = get_report(report_id)
    if not r:
        raise HTTPException(status_code=404, detail="રિપોર્ટ મળ્યો નથી")
    if r.get("status") in ("processing", "queued"):
        return {"id": report_id, "status": r["status"], "note": "already_running"}
    if not r.get("source_pdf_path") or not Path(r["source_pdf_path"]).exists():
        raise HTTPException(status_code=400, detail="મૂળ PDF ફાઈલ ઉપલબ્ધ નથી")
    update_report(report_id, status="queued", progress=5, error_message=None, stage_message="⚡ ફાસ્ટ મોડમાં ફરીથી વિશ્લેષણ શરૂ...")
    background_tasks.add_task(
        run_analysis_job,
        report_id,
        r["source_pdf_path"],
        r["category"],
        r["document_type"],
        r["company_name"],
        r.get("model_used") or get_setting("default_model") or DEFAULT_MODEL,
        r.get("overrides") or {},
    )
    return {"id": report_id, "status": "queued"}


@app.post("/api/reports/{report_id}/enrich-web")
def api_enrich_report_web(report_id: str) -> dict:
    """Fills ANY missing fields from free live internet sources without re-reading the PDF."""
    r = get_report(report_id)
    if not r or not r.get("report_data"):
        raise HTTPException(status_code=404, detail="રિપોર્ટ ડેટા ઉપલબ્ધ નથી")
    if r.get("is_demo") or report_id == DEMO_ID:
        raise HTTPException(
            status_code=400,
            detail="આ વેરિફાઈડ ડેમો રિપોર્ટ (Oswal Cables) છે — તેનો હાથથી બનાવેલો HTML ઓવરરાઈટ કરી શકાતો નથી.",
        )
    lock = _get_enrich_lock(report_id)
    if not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="આ રિપોર્ટ પર પહેલેથી લાઈવ અપડેટ ચાલી રહ્યું છે — થોડી રાહ જુઓ.")
    try:
        api_key = get_setting("gemini_api_key") or os.getenv("GEMINI_API_KEY", "")
        model = r.get("model_used") or get_setting("default_model") or DEFAULT_MODEL
        from .gemini_pipeline import _apply_overrides, _sanitize_for_pydantic, enrich_missing_from_internet, synthesize_verdict
        data = enrich_missing_from_internet(r["report_data"], api_key, model, r.get("source_pdf_path"))
        # Re-apply ONLY user's manual numeric/date overrides — NEVER let upload dropdown defaults
        # ("Mainboard" / "DRHP") overwrite an already-detected "SME" or "RHP" on enrich!
        manual_overrides = {
            k: v for k, v in (r.get("overrides") or {}).items()
            if k not in ("category", "document_type")
        }
        _apply_overrides(data, manual_overrides)
        data = _sanitize_for_pydantic(data)
        obj = compute_all_metrics(IPOReportData.model_validate(data))
        if api_key:
            try:
                verdict_json = synthesize_verdict(obj, api_key, model)
                data.setdefault("verdict", {}).update(verdict_json)
                data = _sanitize_for_pydantic(data)
                obj = compute_all_metrics(IPOReportData.model_validate(data))
            except Exception:
                pass
        # Keep deterministic scoreboard & re-verify PDF provenance after live enrichment!
        det_sc = (obj.computed.get("scorecard") or {}).get("items") or []
        if det_sc:
            obj.verdict.scoreboard = [ScoreItem(**it) for it in det_sc]
        if r.get("source_pdf_path") and Path(r["source_pdf_path"]).exists():
            try:
                ev_items, ev_summary = verify_report_evidence(obj.model_dump(), r["source_pdf_path"])
                obj.evidence = [FieldEvidence(**x) for x in ev_items]
                obj.provenance_summary = ev_summary
            except Exception:
                pass
        html_path = REPORTS_DIR / f"{report_id}_{r['slug']}.html"
        pdf_out = REPORTS_DIR / f"{report_id}_{r['slug']}.pdf"
        html_path.write_text(render_report_html(obj), encoding="utf-8")
        pdf_saved = r.get("pdf_path")
        pdf_warning = None
        try:
            render_html_to_pdf(html_path, pdf_out)
            pdf_saved = str(pdf_out)
        except Exception as pdf_err:
            pdf_warning = f"HTML અપડેટ થયો, પણ PDF export નિષ્ફળ: {pdf_err}"
        update_report(
            report_id,
            company_name=obj.snapshot.company_name_en,
            price_band_low=obj.snapshot.price_band_low,
            price_band_high=obj.snapshot.price_band_high,
            issue_size_cr=obj.snapshot.total_issue_cr,
            gmp_text=obj.snapshot.gmp_text,
            verdict_label=obj.verdict.verdict_headline,
            verdict_badge=obj.verdict.verdict_pill,
            html_path=str(html_path),
            pdf_path=pdf_saved,
            report_json=obj.model_dump_json(),
            stage_message=pdf_warning or "⚡ ઇન્ટરનેટ પરથી ખૂટતો બધો લાઈવ ડેટા & ચુકાદો અપડેટ થઈ ગયો!",
        )
        return {
            "ok": True,
            "gmp": obj.snapshot.gmp_text,
            "anchor_count": obj.anchor.investor_count or 0,
            "missing_peers": len(obj.peers.missing_peers),
            "pdf_warning": pdf_warning,
        }
    finally:
        lock.release()


@app.post("/api/reports/{report_id}/rerender")
def api_rerender_from_stage(report_id: str) -> dict:
    """Re-renders HTML & PDF directly from saved calculate.json WITHOUT calling Gemini again!"""
    r = get_report(report_id)
    if not r:
        raise HTTPException(status_code=404, detail="રિપોર્ટ મળ્યો નથી")
    if r.get("is_demo") or report_id == DEMO_ID:
        raise HTTPException(status_code=400, detail="વેરિફાઈડ ડેમો રિપોર્ટ ઓવરરાઈટ કરી શકાતો નથી.")
    from .pipeline.render_stage import rerender_from_saved_stage
    try:
        meta = rerender_from_saved_stage(report_id, r["slug"], render_pdf=True)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Stage calculate.json મળ્યું નથી: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Re-render / PDF export નિષ્ફળ: {exc}") from exc
    update_report(report_id, html_path=meta["html_path"], pdf_path=meta["pdf_path"])
    return {"ok": True, **meta}


@app.post("/api/reports/{report_id}/regenerate-pdf")
def api_regen_pdf(report_id: str) -> dict:
    r = get_report(report_id)
    if not r:
        raise HTTPException(status_code=404, detail="રિપોર્ટ મળ્યો નથી")
    html_path = REPORTS_DIR / f"{report_id}_{r['slug']}.html"
    if r.get("report_data") and not r.get("is_demo") and report_id != DEMO_ID:
        obj = compute_all_metrics(IPOReportData.model_validate(r["report_data"]))
        html_path.write_text(render_report_html(obj), encoding="utf-8")
        update_report(report_id, html_path=str(html_path), report_json=obj.model_dump_json())
    elif r.get("html_path") and Path(r["html_path"]).exists():
        html_path = Path(r["html_path"])
    else:
        raise HTTPException(status_code=400, detail="HTML રિપોર્ટ ઉપલબ્ધ નથી")

    pdf_out = REPORTS_DIR / f"{report_id}_{r['slug']}.pdf"
    try:
        render_html_to_pdf(html_path, pdf_out)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"PDF જનરેટ થઈ શકી નથી (Chrome/Edge તપાસો): {exc}") from exc
    update_report(report_id, pdf_path=str(pdf_out))
    return {"ok": True, "pdf_path": str(pdf_out)}


@app.delete("/api/reports/{report_id}")
def api_delete_report(report_id: str) -> dict:
    seed_ids = get_seed_report_ids()
    existing = get_report(report_id)
    if not existing:
        raise HTTPException(status_code=404, detail="રિપોર્ટ મળ્યો નથી")
    if existing.get("status") in ("queued", "processing"):
        request_cancel(report_id)
    deleted = delete_report(report_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="રિપોર્ટ મળ્યો નથી")
    is_protected = bool(deleted.get("is_demo")) or (report_id in seed_ids)
    if is_protected:
        # Never unlink repo-tracked seed/demo files; remember deletion so restart won't resurrect a ghost row!
        mark_seed_deleted(report_id)
    else:
        for pkey in ("source_pdf_path", "html_path", "pdf_path"):
            p = deleted.get(pkey)
            if p and Path(p).exists():
                try:
                    Path(p).unlink()
                except OSError:
                    pass
        # Clean up saved pipeline stage directory so disk never leaks orphaned JSON artifacts!
        st_dir = DATA_DIR / "stages" / str(report_id)
        if st_dir.exists():
            shutil.rmtree(st_dir, ignore_errors=True)
    return {"ok": True}


# Serve compiled React frontend (single-server simplicity!)
if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")
    # Strict path-traversal protection: block ..%2F, absolute paths, drive letters, etc.!
    root = FRONTEND_DIST.resolve()
    candidate = (root / full_path).resolve()
    if full_path and candidate.is_relative_to(root) and candidate.is_file():
        return FileResponse(str(candidate))
    index = root / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return HTMLResponse(
        content="<h2 style='font-family:sans-serif;padding:2rem;'>Frontend build મળ્યું નથી. frontend ફોલ્ડરમાં <code>npm run build</code> ચલાવો.</h2>"
    )
