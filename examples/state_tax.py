#!/usr/bin/env python3
"""State income tax on a gig worker's profit, from data/state-estimated-tax.json.

    python examples/state_tax.py NJ 25680
    python examples/state_tax.py CA 25680 --filing joint
    python examples/state_tax.py --list

The point of this script is the base, not the arithmetic. A state that starts from
federal adjusted gross income taxes a smaller number than a state that starts from
Schedule C net profit, because federal AGI already subtracts half of the
self-employment tax. Pass --agi when you want the federal-AGI states to use your real
AGI instead of the profit figure.

General information, not tax advice. No third-party dependencies.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "state-estimated-tax.json"


def load_states() -> tuple[dict, dict]:
    doc = json.loads(DATA.read_text(encoding="utf-8"))
    return doc, {s["code"]: s for s in doc["states"]}


def tax_from_brackets(taxable: float, brackets: list[dict]) -> float:
    total = 0.0
    for i, b in enumerate(brackets):
        low = b["over_usd"]
        high = brackets[i + 1]["over_usd"] if i + 1 < len(brackets) else float("inf")
        if taxable > low:
            total += (min(taxable, high) - low) * b["rate_pct"] / 100
    return total


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("state", nargs="?", help="two-letter state code, e.g. NJ")
    p.add_argument("profit", nargs="?", type=float, help="Schedule C net profit in dollars")
    p.add_argument("--filing", choices=["single", "joint"], default="single")
    p.add_argument("--agi", type=float, default=None,
                   help="federal AGI, used instead of profit by states that start from federal AGI")
    p.add_argument("--list", action="store_true", help="list the states in the dataset and exit")
    a = p.parse_args(argv)

    doc, states = load_states()

    if a.list:
        print(f"tax year {doc['tax_year']}, verified {doc['last_verified']}\n")
        for s in doc["states"]:
            if s["income_tax"] == "none":
                print(f"  {s['code']}  no state income tax")
            else:
                print(f"  {s['code']}  {s['rate_min_pct']}%-{s['rate_max_pct']}%"
                      f"  base: {s['starts_from']}  form: {s['estimated_tax_form']}")
        return 0

    if not a.state or a.profit is None:
        p.error("give a state code and a profit, or use --list")

    code = a.state.upper()
    if code not in states:
        print(f"{code} is not in this dataset. Covered: {', '.join(sorted(states))}", file=sys.stderr)
        return 2

    s = states[code]
    print(f"{s['name']} ({code}) — tax year {doc['tax_year']}, verified {doc['last_verified']}\n")

    if s["income_tax"] == "none":
        print(f"  Schedule C net profit   ${a.profit:,.0f}")
        print("  state income tax        $0")
        print(f"\n  {s['note']}")
        print(f"\n  {s['agency']} — {s['guide_url']}")
        return 0

    base = a.profit
    base_label = "Schedule C net profit"
    if s["starts_from"] == "federal_agi" and a.agi is not None:
        base = a.agi
        base_label = "federal AGI"

    key = "brackets_single" if a.filing == "single" else "brackets_joint"
    sub = s["subtraction"]
    sub_amount = sub["single_usd"] if a.filing == "single" else sub["joint_usd"]
    taxable = max(0.0, base - sub_amount)
    tax = tax_from_brackets(taxable, s[key])

    credit = 0.0
    if "personal_exemption_credit" in s:
        c = s["personal_exemption_credit"]
        credit = c["single_usd"] if a.filing == "single" else c["joint_usd"]
    tax = max(0.0, tax - credit)

    sub_names = {"none": "no deduction/exemption",
                 "standard_deduction": "state standard deduction",
                 "personal_exemption": "personal exemption"}

    print(f"  {base_label:<24} ${base:,.0f}   (state starts from {s['starts_from']})")
    print(f"  {sub_names[sub['type']]:<24} -${sub_amount:,.0f}")
    print(f"  {'state taxable income':<24} ${taxable:,.0f}")
    if credit:
        print(f"  {'exemption credit':<24} -${credit:,.0f}")
    print(f"  {'state income tax':<24} ${tax:,.0f}   ({tax / base * 100:.1f}% of the base)")

    print(f"\n  estimated tax: Form {s['estimated_tax_form']}, required at "
          f"{s['estimated_payment_threshold']}")
    print(f"  installments: {' / '.join(str(x) + '%' for x in s['installment_split_pct'])} on "
          f"{', '.join(d['due'] for d in s['due_dates_2026'])}")
    if not s["conforms_federal_qbi_199a"]:
        print("  note: this state does not copy the federal 20% QBI deduction, so its taxable "
              "income is higher than the federal one.")
    print(f"\n  {s['agency']} — {s['guide_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
