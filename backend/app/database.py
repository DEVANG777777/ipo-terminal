import contextlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import DATA_DIR, DB_PATH

ALLOWED_UPDATE_COLUMNS: dict[str, str] = {
    "company_name": "company_name = ?",
    "slug": "slug = ?",
    "category": "category = ?",
    "document_type": "document_type = ?",
    "status": "status = ?",
    "progress": "progress = ?",
    "stage_message": "stage_message = ?",
    "error_message": "error_message = ?",
    "verdict_label": "verdict_label = ?",
    "verdict_badge": "verdict_badge = ?",
    "price_band_low": "price_band_low = ?",
    "price_band_high": "price_band_high = ?",
    "issue_size_cr": "issue_size_cr = ?",
    "gmp_text": "gmp_text = ?",
    "source_filename": "source_filename = ?",
    "source_pdf_path": "source_pdf_path = ?",
    "html_path": "html_path = ?",
    "pdf_path": "pdf_path = ?",
    "report_json": "report_json = ?",
    "overrides_json": "overrides_json = ?",
    "model_used": "model_used = ?",
    "is_demo": "is_demo = ?",
    "updated_at": "updated_at = ?",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextlib.contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                company_name TEXT NOT NULL,
                slug TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Mainboard',
                document_type TEXT NOT NULL DEFAULT 'DRHP',
                status TEXT NOT NULL DEFAULT 'queued',
                progress INTEGER NOT NULL DEFAULT 0,
                stage_message TEXT NOT NULL DEFAULT '',
                error_message TEXT,
                verdict_label TEXT,
                verdict_badge TEXT,
                price_band_low REAL,
                price_band_high REAL,
                issue_size_cr REAL,
                gmp_text TEXT,
                source_filename TEXT,
                source_pdf_path TEXT,
                html_path TEXT,
                pdf_path TEXT,
                report_json TEXT,
                overrides_json TEXT,
                model_used TEXT,
                is_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def recover_stuck_jobs() -> int:
    """Marks any jobs left in 'queued'/'processing' after a server crash/restart as 'failed' so Retry works."""
    with get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE reports
            SET status = 'failed',
                stage_message = 'સર્વર રિસ્ટાર્ટ થવાથી અધૂરું રહ્યું — Retry દબાવી ફરી શરૂ કરો.',
                error_message = COALESCE(error_message, 'Server restarted while job was running'),
                updated_at = ?
            WHERE status IN ('queued', 'processing')
            """,
            (_now_iso(),),
        )
        conn.commit()
        return cur.rowcount


def get_setting(key: str, default: str = "") -> str:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (key, value, _now_iso()),
        )
        conn.commit()


def create_report_job(
    company_name: str,
    slug: str,
    category: str,
    document_type: str,
    source_filename: str,
    source_pdf_path: str,
    model_used: str,
    overrides: dict[str, Any] | None = None,
    report_id: str | None = None,
    is_demo: bool = False,
) -> str:
    rid = report_id or str(uuid.uuid4())
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO reports (
                id, company_name, slug, category, document_type, status, progress,
                stage_message, source_filename, source_pdf_path, overrides_json,
                model_used, is_demo, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid,
                company_name,
                slug,
                category,
                document_type,
                "queued",
                5,
                "ફાઈલ અપલોડ થઈ ગઈ છે — વિશ્લેષણ શરૂ થઈ રહ્યું છે...",
                source_filename,
                source_pdf_path,
                json.dumps(overrides or {}, ensure_ascii=False),
                model_used,
                1 if is_demo else 0,
                now,
                now,
            ),
        )
        conn.commit()
    return rid


def update_report(report_id: str, **fields: Any) -> None:
    if not fields:
        return
    assignments: list[str] = []
    vals: list[Any] = []
    for k, v in fields.items():
        sql_part = ALLOWED_UPDATE_COLUMNS.get(k)
        if not sql_part:
            raise ValueError(f"Disallowed column update on reports: {k}")
        assignments.append(sql_part)
        vals.append(v)
    assignments.append(ALLOWED_UPDATE_COLUMNS["updated_at"])
    vals.append(_now_iso())
    vals.append(report_id)
    stmt = "UPDATE reports SET " + ", ".join(assignments) + " WHERE id = ?"  # nosec B608 - strictly allowlisted
    with get_conn() as conn:
        conn.execute(stmt, vals)
        conn.commit()


def find_active_by_filename(filename: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM reports WHERE LOWER(source_filename) = LOWER(?) AND status IN ('queued', 'processing') LIMIT 1",
            (filename,),
        ).fetchone()
        return _row_to_dict(row, include_json=False) if row else None


def get_report(report_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        if not row:
            return None
        return _row_to_dict(row)


def list_reports(category: str | None = None, search: str | None = None) -> list[dict[str, Any]]:
    query = "SELECT * FROM reports WHERE 1=1"
    params: list[Any] = []
    if category and category.lower() not in ("all", ""):
        query += " AND LOWER(category) = LOWER(?)"
        params.append(category)
    if search and search.strip():
        query += " AND (LOWER(company_name) LIKE LOWER(?) OR LOWER(verdict_label) LIKE LOWER(?))"
        s = f"%{search.strip()}%"
        params.extend([s, s])
    query += " ORDER BY created_at DESC"
    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
        return [_row_to_dict(r, include_json=False) for r in rows]


def get_report_stats() -> dict[str, int]:
    """Returns unfiltered dashboard totals so category filters / search never skew KPI cards."""
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN LOWER(category) = 'mainboard' THEN 1 ELSE 0 END) AS mainboard,
                SUM(CASE WHEN LOWER(category) = 'sme' THEN 1 ELSE 0 END) AS sme,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed
            FROM reports
            """
        ).fetchone()
        return {
            "total": int(row["total"] or 0),
            "mainboard": int(row["mainboard"] or 0),
            "sme": int(row["sme"] or 0),
            "completed": int(row["completed"] or 0),
        }


def delete_report(report_id: str) -> dict[str, Any] | None:
    existing = get_report(report_id)
    if not existing:
        return None
    with get_conn() as conn:
        conn.execute("DELETE FROM reports WHERE id = ?", (report_id,))
        conn.commit()
    return existing


def _row_to_dict(row: sqlite3.Row, include_json: bool = True) -> dict[str, Any]:
    d = dict(row)
    d["is_demo"] = bool(d.get("is_demo"))
    d["has_html"] = bool(d.get("html_path") and Path(d["html_path"]).exists())
    d["has_pdf"] = bool(d.get("pdf_path") and Path(d["pdf_path"]).exists())
    d["has_stages"] = bool((DATA_DIR / "stages" / str(d.get("id") or "") / "calculate.json").exists())
    if include_json:
        d["report_data"] = json.loads(d["report_json"]) if d.get("report_json") else None
        d["overrides"] = json.loads(d["overrides_json"]) if d.get("overrides_json") else {}
    else:
        d.pop("report_json", None)
        d.pop("overrides_json", None)
    return d
