"""Headless Chrome/Edge PDF exporter for crisp A4 Gujarati reports.
Strips external Google Font CDN links from a temp print copy so headless Chrome
renders instantaneously (~2–4s) using installed Nirmala UI / Segoe UI with zero network hangs!
"""
from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

from .config import find_browser_executable


def _make_offline_print_html(html_text: str) -> str:
    # Remove external Google Fonts preconnect/stylesheet links that can stall headless Chrome on IPv6/slow DNS
    cleaned = re.sub(
        r'<link[^>]+href=["\']https://fonts\.(?:googleapis|gstatic)\.com[^"\']*["\'][^>]*>',
        "",
        html_text,
        flags=re.I,
    )
    # Remove interactive toolbar completely (including inner nested <div> and <button>!)
    cleaned = re.sub(
        r'<div class="toolbar no-print">.*?</button>\s*</div>',
        "",
        cleaned,
        flags=re.S | re.I,
    )
    # Compact print padding so Page 1 NEVER pushes its footer to a blank page 2!
    cleaned = cleaned.replace(
        "</style>",
        "@media print { .hero { padding:14px 18px !important; } .page-body { gap:8.5px !important; } .card { padding:7.5px 10px !important; } }\n</style>",
        1,
    )
    return cleaned


def render_html_to_pdf(html_path: Path, pdf_path: Path, timeout_sec: int = 60) -> Path:
    browser = find_browser_executable()
    if not browser:
        raise RuntimeError(
            "Google Chrome અથવા Microsoft Edge મળ્યું નથી. PDF Export માટે Chrome ઇન્સ્ટોલ કરો અથવા CHROME_PATH સેટ કરો."
        )

    html_path = html_path.resolve()
    pdf_path = pdf_path.resolve()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    if pdf_path.exists():
        pdf_path.unlink(missing_ok=True)

    raw_html = html_path.read_text(encoding="utf-8")
    offline_html = _make_offline_print_html(raw_html)

    with tempfile.TemporaryDirectory(prefix="ipo_chrome_pdf_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        print_html_path = tmp_path / "report_print.html"
        print_html_path.write_text(offline_html, encoding="utf-8")
        profile_dir = tmp_path / "profile"
        profile_dir.mkdir(exist_ok=True)

        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-extensions",
            "--disable-sync",
            "--no-first-run",
            "--no-pdf-header-footer",
            f"--user-data-dir={profile_dir}",
            f"--print-to-pdf={pdf_path}",
            print_html_path.as_uri(),
        ]
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_sec,
            check=False,
        )
        if not pdf_path.exists() or pdf_path.stat().st_size == 0:
            err = result.stderr.decode("utf-8", errors="ignore")[:500]
            raise RuntimeError(f"PDF જનરેટ થઈ શકી નથી (exit {result.returncode}): {err}")

    return pdf_path
