"""FastAPI Server for Automatic IPO Research Terminal."""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import Optional

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .calculations import compute_all_metrics
from .config import (
    AVAILABLE_MODELS,
    DEFAULT_MODEL,
    FRONTEND_DIST,
    REPORTS_DIR,
    UPLOADS_DIR,
    find_browser_executable,
)
from .database import (
    create_report_job,
    delete_report,
    get_report,
    get_report_stats,
    get_setting,
    init_db,
    list_reports,
    recover_stuck_jobs,
    set_setting,
    update_report,
)
from .gemini_pipeline import run_analysis_job
from .pdf_exporter import render_html_to_pdf
from .report_renderer import render_report_html
from .schema import IPOReportData
from .seed_oswal import DEMO_ID, ensure_demo_seeded, get_seed_report_ids, mark_seed_deleted

MAX_UPLOAD_MB = 120

app = FastAPI(title="IPO Research Terminal API", version="1.0.0")


@app.on_event("startup")
def _startup() -> None:
    init_db()
    recover_stuck_jobs()
    ensure_demo_seeded()


class SettingsPayload(BaseModel):
    gemini_api_key: Optional[str] = None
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
    }


@app.post("/api/settings")
def update_settings(payload: SettingsPayload) -> dict:
    if payload.gemini_api_key is not None:
        cleaned = payload.gemini_api_key.strip()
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


@app.get("/api/reports/{report_id}")
def api_get_report(report_id: str) -> dict:
    r = get_report(report_id)
    if not r:
        raise HTTPException(status_code=404, detail="રિપોર્ટ મળ્યો નથી")
    return r


@app.post("/api/reports/analyze")
async def api_analyze_drhp(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    category: str = Form("Mainboard"),
    document_type: str = Form("DRHP"),
    analysis_mode: str = Form("fast"),
    company_name: str = Form(""),
    model: str = Form(""),
    price_band_low: Optional[str] = Form(None),
    price_band_high: Optional[str] = Form(None),
    lot_size: Optional[str] = Form(None),
    gmp_text: Optional[str] = Form(None),
    allotment_date_iso: Optional[str] = Form(None),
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
        except ValueError:
            raise HTTPException(status_code=400, detail=f"{label} માન્ય સંખ્યા હોવી જોઈએ.")
        if num <= 0:
            raise HTTPException(status_code=400, detail=f"{label} શૂન્યથી મોટી હોવી જોઈએ.")
        return num

    def _parse_pos_int(v: Optional[str], label: str) -> Optional[int]:
        if v is None or v.strip() == "":
            return None
        raw = v.strip()
        try:
            num = float(raw)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"{label} પૂર્ણાંક સંખ્યા હોવી જોઈએ.")
        if num <= 0 or not num.is_integer():
            raise HTTPException(status_code=400, detail=f"{label} શૂન્યથી મોટો પૂર્ણાંક (whole number) હોવો જોઈએ.")
        return int(num)

    # Validate model ID & manual price/lot inputs BEFORE saving PDF to disk!
    chosen_model = model.strip() or get_setting("default_model") or DEFAULT_MODEL
    valid_model_ids = {m["id"] for m in AVAILABLE_MODELS}
    if chosen_model not in valid_model_ids:
        raise HTTPException(status_code=400, detail="અમાન્ય Gemini મોડેલ ID")

    pb_low_val = _parse_pos_float(price_band_low, "Price Band Low")
    pb_high_val = _parse_pos_float(price_band_high, "Price Band High")
    if pb_low_val is not None and pb_high_val is not None and pb_low_val > pb_high_val:
        raise HTTPException(status_code=400, detail="Price Band Low એ Price Band High કરતાં ઓછો અથવા બરાબર હોવો જોઈએ.")
    lot_val = _parse_pos_int(lot_size, "Lot Size")

    rid = str(uuid.uuid4())
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", file.filename)
    saved_path = UPLOADS_DIR / f"{rid}_{safe_name}"

    max_bytes = MAX_UPLOAD_MB * 1024 * 1024
    written = 0
    with open(saved_path, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            written += len(chunk)
            if written > max_bytes:
                out.close()
                saved_path.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail=f"PDF ફાઈલ સાઈઝ {MAX_UPLOAD_MB} MB થી વધુ ન હોઈ શકે.")
            out.write(chunk)

    overrides = {
        "category": category if category in ("Mainboard", "SME") else "Mainboard",
        "document_type": document_type if document_type in ("DRHP", "RHP") else "DRHP",
        "analysis_mode": analysis_mode if analysis_mode in ("fast", "deep") else "fast",
        "company_name": company_name.strip(),
        "price_band_low": pb_low_val,
        "price_band_high": pb_high_val,
        "lot_size": lot_val,
        "gmp_text": (gmp_text or "").strip(),
        "allotment_date_iso": (allotment_date_iso or "").strip() or None,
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
            render_html_to_pdf(Path(r["html_path"]), out)
            update_report(report_id, pdf_path=str(out))
            pdf_path = str(out)
        else:
            raise HTTPException(status_code=404, detail="PDF ઉપલબ્ધ નથી")
    dl_name = f"{r['slug']}_ipo_report.pdf"
    return FileResponse(path=pdf_path, media_type="application/pdf", filename=dl_name)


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
    html_path = REPORTS_DIR / f"{report_id}_{r['slug']}.html"
    pdf_out = REPORTS_DIR / f"{report_id}_{r['slug']}.pdf"
    html_path.write_text(render_report_html(obj), encoding="utf-8")
    render_html_to_pdf(html_path, pdf_out)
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
        pdf_path=str(pdf_out),
        report_json=obj.model_dump_json(),
        stage_message="⚡ ઇન્ટરનેટ પરથી ખૂટતો બધો લાઈવ ડેટા & ચુકાદો અપડેટ થઈ ગયો!",
    )
    return {"ok": True, "gmp": obj.snapshot.gmp_text, "anchor_count": obj.anchor.investor_count or 0, "missing_peers": len(obj.peers.missing_peers)}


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
        raise HTTPException(status_code=404, detail=f"Stage calculate.json મળ્યું નથી: {exc}")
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
    render_html_to_pdf(html_path, pdf_out)
    update_report(report_id, pdf_path=str(pdf_out))
    return {"ok": True, "pdf_path": str(pdf_out)}


@app.delete("/api/reports/{report_id}")
def api_delete_report(report_id: str) -> dict:
    seed_ids = get_seed_report_ids()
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
