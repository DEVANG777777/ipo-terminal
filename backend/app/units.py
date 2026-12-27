"""Single authoritative Indian financial unit conversion module.
Converts between Lakhs / Millions / Thousands / Crores in ONE place (no scattered magic /10 or /100!).
"""
from __future__ import annotations

import re

UNIT_DIVISORS: dict[str, float] = {
    "crores": 1.0,
    "millions": 10.0,
    "lakhs": 100.0,
    "thousands": 10000.0,
}


def normalize_unit(unit: str | None) -> str:
    u = (unit or "").strip().lower()
    if u in ("million", "millions", "mn"):
        return "millions"
    if u in ("lakh", "lakhs", "lac", "lacs"):
        return "lakhs"
    if u in ("crore", "crores", "cr"):
        return "crores"
    if u in ("thousand", "thousands"):
        return "thousands"
    return "unknown"


def get_divisor(unit: str | None) -> float:
    return UNIT_DIVISORS.get(normalize_unit(unit), 1.0)


def to_crores(value: float | None, unit: str | None) -> float | None:
    if value is None:
        return None
    div = get_divisor(unit)
    return round(float(value) / div, 2)


def from_crores(value_cr: float | None, unit: str | None) -> float | None:
    if value_cr is None:
        return None
    div = get_divisor(unit)
    return round(float(value_cr) * div, 2)


def detect_unit_from_text(text: str) -> tuple[str, float]:
    """Counts unit declarations in Restated Financial headers across an entire DRHP/RHP."""
    counts = {
        "millions": len(re.findall(r"(?:₹|rs\.?|inr|amount|rupees|in)\s*(?:in\s+)?millions?\b|\(\s*in\s+millions?\s*\)|\(₹\s*in\s*mn\)|\bin\s*mn\b", text, flags=re.I)),
        "lakhs": len(re.findall(r"(?:₹|rs\.?|inr|amount|rupees|in)\s*(?:in\s+)?(?:lakhs?|lacs?)\b|\(\s*in\s+lakhs?\s*\)|\(₹\s*in\s*lacs?\)", text, flags=re.I)),
        "crores": len(re.findall(r"(?:₹|rs\.?|inr|amount|rupees|in)\s*(?:in\s+)?crores?\b|\(\s*in\s+crores?\s*\)|\(₹\s*in\s*cr\)", text, flags=re.I)),
        "thousands": len(re.findall(r"(?:₹|rs\.?|inr|amount|rupees|in)\s*(?:in\s+)?thousands?\b", text, flags=re.I)),
    }
    best = max(counts, key=lambda k: counts[k])
    if counts[best] == 0:
        return ("unknown", 1.0)
    return (best, UNIT_DIVISORS[best])
