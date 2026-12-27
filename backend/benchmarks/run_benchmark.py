"""IPO Terminal Benchmark Scorer.
Evaluates verified Mainboard & SME benchmark cases under backend/benchmarks/cases/
and reports exact field accuracy % per case & overall. Saves history to backend/data/benchmarks/last_run.json!

Run:
    cd backend
    python benchmarks/run_benchmark.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import app.config  # noqa: F401
import pymupdf
from app.calculations import compute_all_metrics
from app.config import DATA_DIR
from app.database import get_report, init_db
from app.drhp_regex_facts import extract_deterministic_facts
from app.schema import IPOReportData
from app.seed_oswal import ensure_all_seed_reports

CASES_DIR = Path(__file__).resolve().parent / "cases"
OUT_FILE = DATA_DIR / "benchmarks" / "last_run.json"


def _get_dot(data: dict[str, Any], path: str) -> Any:
    cur: Any = data
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _matches(got: Any, exp: Any, tol: float) -> bool:
    if isinstance(exp, (int, float)) and not isinstance(exp, bool):
        try:
            return got is not None and abs(float(got) - float(exp)) <= tol
        except (TypeError, ValueError):
            return False
    return got == exp


def _build_synthetic_pdf(lines: list[str], out_path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    y = 55
    for ln in lines:
        page.insert_text((45, y), ln, fontsize=10)
        y += 22
    doc.save(str(out_path))
    doc.close()


def run_all_benchmarks() -> dict[str, Any]:
    init_db()
    ensure_all_seed_reports()
    case_files = sorted(CASES_DIR.glob("*.json"))
    results: list[dict[str, Any]] = []
    total_fields = total_passed = 0

    for cf in case_files:
        case = json.loads(cf.read_text(encoding="utf-8"))
        mode = case.get("mode")
        expected: dict[str, Any] = case.get("expected") or {}
        tol = float(case.get("tolerance", 0.5))
        actual_dict: dict[str, Any] | None = None

        if mode == "db_report":
            rep = get_report(case["report_id"])
            if rep and rep.get("report_data"):
                obj = compute_all_metrics(IPOReportData.model_validate(rep["report_data"]))
                actual_dict = obj.model_dump()
        elif mode == "synthetic_pdf":
            with tempfile.TemporaryDirectory(prefix="ipo_bench_") as tmp:
                pdf_p = Path(tmp) / f"{case['id']}.pdf"
                _build_synthetic_pdf(case.get("pdf_lines") or [], pdf_p)
                actual_dict = extract_deterministic_facts(str(pdf_p))
        elif mode == "local_pdf":
            pdf_p = Path(case.get("pdf_path") or "")
            if pdf_p.exists():
                actual_dict = extract_deterministic_facts(str(pdf_p))

        if actual_dict is None:
            results.append({"id": case["id"], "name": case["name"], "category": case["category"], "status": "skipped", "passed": 0, "total": len(expected), "accuracy_pct": None, "mismatches": []})
            continue

        passed = 0
        mismatches: list[dict[str, Any]] = []
        for field_key, exp_val in expected.items():
            got_val = _get_dot(actual_dict, field_key)
            if _matches(got_val, exp_val, tol):
                passed += 1
            else:
                mismatches.append({"field": field_key, "expected": exp_val, "got": got_val})

        total_fields += len(expected)
        total_passed += passed
        acc = round(passed / len(expected) * 100.0, 1) if expected else 100.0
        results.append({
            "id": case["id"],
            "name": case["name"],
            "category": case["category"],
            "status": "pass" if not mismatches else "fail",
            "passed": passed,
            "total": len(expected),
            "accuracy_pct": acc,
            "mismatches": mismatches,
        })

    overall_pct = round(total_passed / total_fields * 100.0, 1) if total_fields else 0.0
    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "cases_total": len(results),
        "cases_evaluated": sum(1 for r in results if r["status"] != "skipped"),
        "fields_passed": total_passed,
        "fields_total": total_fields,
        "overall_accuracy_pct": overall_pct,
        "results": results,
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    summary = run_all_benchmarks()
    print("=== IPO TERMINAL BENCHMARK SCORE ===")
    for r in summary["results"]:
        if r["status"] == "skipped":
            print(f"  [SKIP] {r['name']} ({r['category']})")
        else:
            print(f"  [{r['status'].upper()}] {r['name']} ({r['category']}): {r['passed']}/{r['total']} ({r['accuracy_pct']}%)")
            for mm in r["mismatches"]:
                print(f"         DIFF {mm['field']}: expected={mm['expected']!r} got={mm['got']!r}")
    print(f"\nOverall Accuracy: {summary['fields_passed']}/{summary['fields_total']} ({summary['overall_accuracy_pct']}%) | saved -> {OUT_FILE}")
    if any(r["status"] == "fail" for r in summary["results"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
