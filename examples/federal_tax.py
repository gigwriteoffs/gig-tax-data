#!/usr/bin/env python3
"""Federal tax on a gig driver's year, from data/federal-tax-2026.json.

    python examples/federal_tax.py 45000 24000
    python examples/federal_tax.py 45000 24000 --other 1500 --filing joint
    python examples/federal_tax.py 60000 30000 --split 0.4

Why this script exists: the usual shortcut ("multiply miles by the rate, take 30%
of the rest") breaks in 2026 for two reasons. First, 2026 has two business mileage
rates, so a year has to be split before it is multiplied. Second, section 199A now
has a floor and an eligibility threshold: no deduction at all below $1,000 of
qualified business income, and at least $400 above it. Low-profit drivers are the
ones who feel both.

The output is the same arithmetic that produced data/benchmarks-2026.csv, so you can
check any row of that file with this script.

General information, not tax advice. No third-party dependencies.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
FILINGS = {"single": "single", "joint": "married_filing_jointly", "hoh": "head_of_household"}


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def mileage_deduction(miles: float, split: float, rates: dict) -> tuple[float, list[str]]:
    """Split the year across every 2026 business rate period, newest file order aside."""
    periods = [r for r in rates["rates"] if r["year"] == 2026]
    periods.sort(key=lambda r: r["period"])
    if len(periods) == 1:
        share = [1.0]
    elif len(periods) == 2:
        share = [split, 1 - split]
    else:  # pragma: no cover - 2026 has exactly two
        share = [1 / len(periods)] * len(periods)
    total, lines = 0.0, []
    for part, r in zip(share, periods):
        amount = miles * part * r["business"] / 100
        total += amount
        lines.append(f"  {r['period']}  {miles * part:>10,.0f} mi x {r['business']}c = ${amount:,.2f}")
    return total, lines


def income_tax(taxable: float, brackets: list[dict]) -> float:
    tax = 0.0
    for i, b in enumerate(brackets):
        low = b["over_usd"]
        high = brackets[i + 1]["over_usd"] if i + 1 < len(brackets) else float("inf")
        if taxable > low:
            tax += (min(taxable, high) - low) * b["rate_pct"] / 100
    return tax


def compute(gross: float, miles: float, filing: str, other: float, split: float) -> dict:
    fed, rates = load("federal-tax-2026.json"), load("mileage-rates.json")
    se_cfg, qbi_cfg = fed["self_employment_tax"], fed["qbi_section_199a"]

    deduction, lines = mileage_deduction(miles, split, rates)
    net = gross - deduction - other

    if net <= 0:
        return {"deduction": deduction, "lines": lines, "net": net, "se": 0.0, "qbi": 0.0,
                "taxable": 0.0, "income_tax": 0.0, "total": 0.0}

    se_base = net * se_cfg["net_earnings_factor"]
    if se_base < se_cfg["filing_floor_net_earnings_usd"]:
        se = 0.0
    else:
        se = (min(se_base, se_cfg["social_security_wage_base_usd"]) * se_cfg["social_security_pct"] / 100
              + se_base * se_cfg["medicare_pct"] / 100)

    agi = net - se * se_cfg["deductible_share_of_se_tax"]
    before = max(0.0, agi - fed["standard_deduction_usd"][filing])

    # Section 199A as amended for tax years beginning after 2025.
    if agi < qbi_cfg["minimum_qbi_to_qualify_usd"]:
        qbi = 0.0
    else:
        qbi = max(float(qbi_cfg["minimum_deduction_usd"]),
                  qbi_cfg["rate_pct"] / 100 * min(agi, before))

    taxable = max(0.0, before - qbi)
    tax = income_tax(taxable, fed["brackets"][filing])
    return {"deduction": deduction, "lines": lines, "net": net, "se": se, "agi": agi,
            "qbi": qbi, "taxable": taxable, "income_tax": tax, "total": se + tax}


def main() -> int:
    p = argparse.ArgumentParser(description="2026 federal tax for a gig driver using standard mileage.")
    p.add_argument("gross", type=float, help="gross platform earnings for the year")
    p.add_argument("miles", type=float, help="business miles for the year")
    p.add_argument("--filing", choices=sorted(FILINGS), default="single")
    p.add_argument("--other", type=float, default=0.0, help="other business expenses (phone, tolls, fees)")
    p.add_argument("--split", type=float, default=0.5,
                   help="share of the miles driven in the first rate period (default 0.5)")
    a = p.parse_args()

    r = compute(a.gross, a.miles, FILINGS[a.filing], a.other, a.split)
    print(f"Gross platform earnings        ${a.gross:>12,.2f}")
    print("Mileage deduction")
    for line in r["lines"]:
        print(line)
    print(f"  total                        ${r['deduction']:>12,.2f}")
    if a.other:
        print(f"Other business expenses       -${a.other:>12,.2f}")
    print(f"Net profit (Schedule C)        ${r['net']:>12,.2f}")
    if r["net"] <= 0:
        print("\nNo profit, so no self-employment tax and no income tax. Schedule C is still filed.")
        return 0
    print(f"Self-employment tax            ${r['se']:>12,.2f}")
    print(f"Section 199A deduction         ${r['qbi']:>12,.2f}")
    print(f"Taxable income                 ${r['taxable']:>12,.2f}")
    print(f"Federal income tax             ${r['income_tax']:>12,.2f}")
    print(f"TOTAL federal tax              ${r['total']:>12,.2f}")
    print(f"  = {r['total'] / a.gross * 100:.1f}% of gross, {r['total'] / r['net'] * 100:.1f}% of profit, "
          f"${r['total'] / 4:,.2f} per quarter")
    print("\nState tax is separate: python examples/state_tax.py CA %.0f" % r["net"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
