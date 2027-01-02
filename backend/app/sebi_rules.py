"""Loader for dated SEBI IPO rules from backend/config/sebi_rules.yaml."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

RULES_PATH = Path(__file__).resolve().parent.parent / "config" / "sebi_rules.yaml"

_FALLBACK_RULES: dict[str, Any] = {
    "version": "fallback",
    "application": {"mainboard_min_lots": 1, "sme_min_lots": 2, "sme_min_amount_rs": 200000},
    "quotas": {"reg_6_2": {"qib_pct": 75.0, "nib_pct": 15.0, "retail_pct": 10.0}},
    "anchor": {"min_qib_pct_for_anchor": 5.0, "max_anchor_of_qib_pct": 60.0, "lockin_days": [30, 90]},
    "tax": {"corporate_tax_rate_pct": 25.168},
    "scorecard": {
        "business_growth": {"rev_cagr_high": 25.0, "rev_cagr_mid": 12.0, "ebitda_margin_high": 18.0, "ebitda_margin_mid": 10.0, "pat_cagr_high": 25.0, "pat_cagr_mid": 12.0},
        "cash_forensic": {"cfo_pat_good": 70.0, "cfo_pat_ok": 40.0, "de_low": 0.5, "de_high": 1.5},
        "valuation": {"discount_pct_cheap": -15.0, "premium_pct_rich": 20.0, "premium_pct_expensive": 45.0, "fresh_pct_good": 60.0, "ofs_pct_heavy": 60.0},
        "anchor": {"mf_pct_strong": 40.0, "mf_pct_moderate": 20.0, "broad_investors_min": 10},
        "brlm": {"open_pos_rate_good": 0.70, "open_pos_rate_ok": 0.50, "d30_avg_good": 10.0, "d30_avg_bad": -5.0},
    },
}


@lru_cache(maxsize=1)
def load_sebi_rules() -> dict[str, Any]:
    if not RULES_PATH.exists():
        return _FALLBACK_RULES
    try:
        import yaml
        data = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return _FALLBACK_RULES


def get_min_lots(category: str | None) -> int:
    rules = load_sebi_rules()
    app_cfg = rules.get("application") or {}
    if (category or "").strip().lower() == "sme":
        return int(app_cfg.get("sme_min_lots", 2))
    return int(app_cfg.get("mainboard_min_lots", 1))


def get_anchor_min_qib_pct() -> float:
    return float((load_sebi_rules().get("anchor") or {}).get("min_qib_pct_for_anchor", 5.0))


def get_corporate_tax_rate_pct() -> float:
    return float((load_sebi_rules().get("tax") or {}).get("corporate_tax_rate_pct", 25.168))


def get_anchor_lockin_days() -> tuple[int, int]:
    days = (load_sebi_rules().get("anchor") or {}).get("lockin_days") or [30, 90]
    if isinstance(days, list) and len(days) >= 2:
        return int(days[0]), int(days[1])
    return 30, 90


def get_sebi_rules_summary() -> dict[str, Any]:
    rules = load_sebi_rules()
    app_cfg = rules.get("application") or {}
    return {
        "version": rules.get("version", "unknown"),
        "effective_from": rules.get("effective_from", ""),
        "mainboard_min_lots": int(app_cfg.get("mainboard_min_lots", 1)),
        "sme_min_lots": int(app_cfg.get("sme_min_lots", 2)),
        "sme_min_amount_rs": int(app_cfg.get("sme_min_amount_rs", 200000)),
        "upcoming_revisions": list(app_cfg.get("upcoming_revisions") or []),
    }
