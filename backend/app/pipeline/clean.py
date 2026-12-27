"""Stage 2 (clean): JSON extraction & accounting/Indian number parsing helpers."""
from __future__ import annotations

import json
import re
from typing import Any


def extract_json(raw: str) -> dict[str, Any]:
    raw = (raw or "").strip()
    if not raw:
        raise ValueError("Empty JSON response from Gemini")
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, flags=re.S)
    if fenced:
        raw = fenced.group(1)
    else:
        s, e = raw.find("{"), raw.rfind("}")
        if s != -1 and e != -1 and e > s:
            raw = raw[s : e + 1]
    return json.loads(raw)


def to_float(v: Any, default: float | None = 0.0) -> float | None:
    """Safely parses Indian/accounting numbers: '(12.3)' -> -12.3, '(28.90)%' -> -28.9,
    '(₹12.3) Cr' -> -12.3, '-₹12.5' -> -12.5, '(Rs. 120.5)' -> -120.5, 'Rs. 120' -> 120.0,
    '−5.4' -> -5.4, 'NA' -> default.
    """
    if v is None or v == "":
        return default
    if isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s or s.upper() in ("NA", "N/A", "TBD", "NIL", "NULL", "-", "—", "–"):
        return default
    s = s.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    s = re.sub(r"(?i)(?<![a-z])(?:rs\.?|inr|usd|cr\.?|crores?|lakhs?|lacs?|mn|millions?|bn|billions?)(?![a-z])", " ", s)
    s = s.replace("₹", " ").replace("$", " ").replace("%", " ").replace(",", "")
    s = re.sub(r"\s+", " ", s).strip()
    is_neg = bool(re.match(r"^\(\s*\d", s) and ")" in s) or bool(re.match(r"^\(\s*\.\d", s) and ")" in s)
    s = re.sub(r"([+-])\s+(?=[\d.])", r"\1", s)
    m = re.search(r"[-+]?\d+(?:\.\d+)?|[-+]?\.\d+", s)
    if not m:
        return default
    try:
        val = float(m.group(0))
        if is_neg and val > 0:
            val = -val
        return val
    except ValueError:
        return default
