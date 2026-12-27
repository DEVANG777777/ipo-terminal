"""Stage 5 (render): Re-render HTML & PDF from saved calculate.json WITHOUT calling Gemini again!"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..calculations import compute_all_metrics
from ..config import REPORTS_DIR
from ..pdf_exporter import render_html_to_pdf
from ..report_renderer import render_report_html
from ..schema import IPOReportData
from .stages import load_stage, save_stage


def rerender_from_saved_stage(report_id: str, slug: str, render_pdf: bool = True) -> dict[str, Any]:
    calc_data = load_stage(report_id, "calculate")
    if not calc_data:
        raise FileNotFoundError(f"Saved calculate.json not found for report {report_id}")
    obj = compute_all_metrics(IPOReportData.model_validate(calc_data))
    html_path = REPORTS_DIR / f"{report_id}_{slug}.html"
    pdf_path = REPORTS_DIR / f"{report_id}_{slug}.pdf"
    html_path.write_text(render_report_html(obj), encoding="utf-8")
    pdf_saved = None
    if render_pdf:
        render_html_to_pdf(html_path, pdf_path)
        pdf_saved = str(pdf_path)
    meta = {"html_path": str(html_path), "pdf_path": pdf_saved, "source_stage": "calculate.json"}
    save_stage(report_id, "render", meta)
    return meta
