"""Deterministic Accounting Cross-Check Engine.
Verifies extracted Restated Financial Statements mathematically:
  1. PBT − Tax + Share of Associates ≈ PAT (tolerance: max(₹0.75 Cr, 4% of |PBT|))
  2. Revenue − Excise Duty − COGS − Employee − Other Exp ≈ EBITDA (tolerance: max(₹1.0 Cr, 4.5% of Revenue))
  3. EBITDA − D&A − Finance Cost + Other Income ≈ PBT (excl. Associates/JV) (tolerance: max(₹1.0 Cr, 4.5% of Revenue))
  4. Balance Sheet: Total Assets ≈ Net Worth + Total Liabilities (when reported)
     OR sanity check that Total Assets >= Net Worth + Debt − Cash when liabilities not separated.
  5. Unit/Scale Guard: flags absurd EBITDA margin (>85%) or absurdly low P/E (<4.5x on large growth IPO).
  6. Missing-data honesty report (counts None fields without fabricating 0).
"""
from __future__ import annotations

from typing import Any


def _num(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def run_accounting_checks(data: dict[str, Any]) -> dict[str, Any]:
    fin = data.get("financials") or {}
    periods = fin.get("periods") or []
    snap = data.get("snapshot") or {}
    comp = data.get("computed") or {}

    passed: list[str] = []
    warnings: list[str] = []
    errors: list[str] = []
    badges: list[dict[str, str]] = []

    pbt_ok = pbt_checked = 0
    ebitda_ok = ebitda_checked = 0
    bridge_ok = bridge_checked = 0
    bs_ok = bs_checked = bs_partial = 0
    missing_count = 0

    for p in periods:
        lbl = str(p.get("label") or "Period")
        rev = _num(p.get("revenue_cr"))
        oi = _num(p.get("other_income_cr"))
        cogs = _num(p.get("cogs_cr"))
        emp = _num(p.get("employee_cr"))
        oth = _num(p.get("other_exp_cr"))
        ebitda = _num(p.get("ebitda_cr"))
        da = _num(p.get("da_cr"))
        fc = _num(p.get("finance_cost_cr"))
        excise = _num(p.get("excise_duty_cr")) or 0.0
        assoc = _num(p.get("share_of_associates_cr")) or 0.0
        pbt = _num(p.get("pbt_cr"))
        tax = _num(p.get("tax_cr"))
        pat = _num(p.get("pat_cr"))
        nw = _num(p.get("net_worth_cr"))
        debt = _num(p.get("total_debt_cr"))
        tot_liab = _num(p.get("total_liabilities_cr"))
        assets = _num(p.get("total_assets_cr"))
        cfo = _num(p.get("cfo_cr"))

        for fld in (rev, ebitda, pat, nw, debt, assets, cfo):
            if fld is None:
                missing_count += 1

        # Check 1: PBT - Tax + Share of Associates ≈ PAT
        if pbt is not None and tax is not None and pat is not None:
            pbt_checked += 1
            expected_pat = pbt - tax + assoc
            diff = abs(expected_pat - pat)
            tol = max(0.75, abs(pbt) * 0.04)
            if diff <= tol:
                pbt_ok += 1
            else:
                assoc_s = f" + Assoc({assoc:.2f})" if assoc else ""
                errors.append(f"{lbl}: PBT({pbt:.2f}) − Tax({tax:.2f}){assoc_s} = {expected_pat:.2f} ≠ PAT({pat:.2f}) [તફાવત ₹{diff:.2f} Cr]")

        # Check 2: Revenue - Excise Duty - COGS - Employee - Other Exp ≈ EBITDA (excl. OI)
        if None not in (rev, cogs, emp, oth, ebitda) and rev > 0:
            ebitda_checked += 1
            exp_eb = rev - excise - cogs - emp - oth
            diff = abs(exp_eb - ebitda)
            tol = max(1.0, rev * 0.045)
            if diff <= tol:
                ebitda_ok += 1
            else:
                exc_s = f" − Excise({excise:.2f})" if excise else ""
                warnings.append(f"{lbl}: Rev{exc_s}−OpEx = {exp_eb:.2f} vs EBITDA {ebitda:.2f} [તફાવત ₹{diff:.2f} Cr]")

        # Check 3: EBITDA - D&A - Finance Cost + OI ≈ PBT (pre-associate/exceptional)
        if None not in (ebitda, da, fc, pbt) and (rev or 0) > 0:
            bridge_checked += 1
            exp_pbt = ebitda - da - fc + (oi or 0.0)
            diff = abs(exp_pbt - pbt)
            # Allow associate profit in PBT when company reports equity-method profit before PBT (e.g. Carlsberg)
            diff_with_assoc = abs(exp_pbt + assoc - pbt)
            tol = max(1.0, (rev or 0) * 0.045)
            if min(diff, diff_with_assoc) <= tol:
                bridge_ok += 1
            else:
                warnings.append(f"{lbl}: EBITDA−D&A−Int+OI = {exp_pbt:.2f} vs PBT {pbt:.2f} [તફાવત ₹{diff:.2f} Cr]")

        # Check 4: Balance Sheet Assets ≈ Equity + Total Liabilities (strictly requires total_liabilities_cr!)
        if assets is not None and nw is not None:
            if tot_liab is not None and tot_liab >= 0:
                bs_checked += 1
                rhs = nw + tot_liab
                diff = abs(assets - rhs)
                tol = max(1.0, assets * 0.02)
                if diff <= tol:
                    bs_ok += 1
                else:
                    errors.append(f"{lbl}: Assets({assets:.2f}) ≠ Equity({nw:.2f}) + Liabilities({tot_liab:.2f}) = {rhs:.2f}")
            else:
                # Without total_liabilities_cr, the BS equation CANNOT be verified — never mark it ✓ ok!
                bs_partial += 1
                min_bound = (nw if nw > 0 else 0.0) + ((debt or 0.0) * 0.85)
                if assets + 1.0 < min_bound * 0.90:
                    errors.append(f"{lbl}: Total Assets({assets:.2f}) < NW({nw:.2f}) + Debt({debt or 0:.2f}) — યુનિટ/લાઈન ભૂલ શક્ય!")
                else:
                    warnings.append(f"{lbl}: Total Liabilities ઉપલબ્ધ નથી — Assets=Equity+Liabilities ચકાસી શકાયું નથી")

        # Check 5: Absurd margin sanity check (10x / mixed unit detector)
        if rev is not None and rev > 0 and ebitda is not None:
            em = ebitda / rev * 100.0
            if em > 90.0 or em < -200.0:
                errors.append(f"{lbl}: અસ્વાભાવિક EBITDA Margin {em:.1f}% — યુનિટ ચેક કરો!")

    # Summary badges for compact display on Page 3
    if pbt_checked:
        ok = pbt_ok == pbt_checked
        msg = f"PBT−Tax=PAT ({pbt_ok}/{pbt_checked})"
        (passed if ok else warnings).append(msg)
        badges.append({"label": f"{'✓' if ok else '⚠'} {msg}", "tone": "green" if ok else "amber"})

    if ebitda_checked:
        ok = ebitda_ok == ebitda_checked
        msg = f"EBITDA Tie-Out ({ebitda_ok}/{ebitda_checked})"
        (passed if ok else warnings).append(msg)
        badges.append({"label": f"{'✓' if ok else '⚠'} {msg}", "tone": "green" if ok else "amber"})

    if bridge_checked:
        ok = bridge_ok == bridge_checked
        msg = f"EBITDA→PBT ({bridge_ok}/{bridge_checked})"
        (passed if ok else warnings).append(msg)
        badges.append({"label": f"{'✓' if ok else '⚠'} {msg}", "tone": "green" if ok else "amber"})

    if bs_checked:
        ok = bs_ok == bs_checked
        msg = f"Balance Sheet ({bs_ok}/{bs_checked})"
        (passed if ok else warnings).append(msg)
        badges.append({"label": f"{'✓' if ok else '⚠'} {msg}", "tone": "green" if ok else "red"})

    if bs_partial:
        badges.append({"label": f"⚠ BS અપૂર્ણ (Liab NA: {bs_partial})", "tone": "amber"})

    if missing_count > 0:
        badges.append({"label": f"ℹ {missing_count} અપ્રાપ્ય સેલ્સ (NA)", "tone": "blue"})

    # Check 6: Valuation sanity guard (10x unit mismatch catch!)
    pe_fy = (comp.get("valuation") or {}).get("pe_fy_post")
    tot_iss = _num(snap.get("total_issue_cr"))
    if pe_fy is not None and tot_iss is not None and tot_iss >= 250 and pe_fy < 5.0:
        errors.append(f"અસ્વાભાવિક નીચો P/E ({pe_fy:.2f}x) — ₹ Millions vs ₹ Cr યુનિટ તપાસો!")
        badges.append({"label": f"⚠ P/E {pe_fy:.1f}x યુનિટ ચેક", "tone": "red"})

    # Check 7: Shareholding pre-IPO sum check
    sh = (data.get("business") or {}).get("shareholding") or {}
    sh_sum = sum(_num(sh.get(k)) or 0.0 for k in ("promoter_pre_pct", "pg_pre_pct", "public_pre_pct"))
    if sh_sum > 103.0 or (0 < sh_sum < 95.0):
        warnings.append(f"Pre-IPO શેરહોલ્ડિંગ સરવાળો {sh_sum:.1f}% (≈100% હોવો જોઈએ)")

    total_checked = pbt_checked + ebitda_checked + bridge_checked + bs_checked
    if total_checked == 0:
        warnings.append("કોઈ નાણાકીય આંકડા ચકાસાયા નથી (NA — missing financials)")
        badges.insert(0, {"label": "⚠ ચકાસણી: NA (આંકડા ઉપલબ્ધ નથી)", "tone": "amber"})
        status = "unchecked"
    elif errors:
        status = "error"
    elif warnings:
        status = "warning"
    else:
        status = "ok"

    return {
        "ok": total_checked > 0 and len(errors) == 0,
        "status": status,
        "checked_count": total_checked,
        "passed": passed,
        "warnings": warnings,
        "errors": errors,
        "missing_fields": missing_count,
        "badges": badges,
    }
