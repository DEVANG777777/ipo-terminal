"""Stage artifact persistence helpers (extract / clean / validate / calculate / render)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import DATA_DIR

STAGES_ROOT = DATA_DIR / "stages"
STAGE_ORDER = ("extract", "clean", "validate", "calculate", "render")


def stage_dir(report_id: str) -> Path:
    d = STAGES_ROOT / str(report_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_stage(report_id: str, stage: str, payload: Any) -> Path:
    p = stage_dir(report_id) / f"{stage}.json"
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def load_stage(report_id: str, stage: str) -> Any | None:
    p = STAGES_ROOT / str(report_id) / f"{stage}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))
