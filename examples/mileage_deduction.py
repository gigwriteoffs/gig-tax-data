#!/usr/bin/env python3
"""Work out a mileage deduction, handling years where the IRS rate changed mid-year.

    python examples/mileage_deduction.py 2026-03-14 4200
    python examples/mileage_deduction.py 2026 18000 --split 2026-06-30=9000

The second form matters: in 2026 the business rate was 72.5 cents through June and
76 cents from July. Applying a single rate to the whole year is wrong in both
directions depending on when you drove.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "mileage-rates.json"


def load_periods() -> list[dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))["rates"]


def rate_for(day: date) -> dict:
    """The IRS period covering a given date."""
    for r in load_periods():
        start, end = (date.fromisoformat(x) for x in r["period"].split("/"))
        if start <= day <= end:
            return r
    raise SystemExit(f"no IRS rate on file for {day}")


def periods_in_year(year: int) -> list[dict]:
    rows = [r for r in load_periods() if r["year"] == year]
    if not rows:
        raise SystemExit(f"no IRS rates on file for {year}")
    return sorted(rows, key=lambda r: r["period"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("when", help="a date (YYYY-MM-DD) or a year (YYYY)")
    p.add_argument("miles", type=float, help="business miles driven")
    p.add_argument("--split", action="append", default=[],
                   help="for a whole year: 'YYYY-MM-DD=miles' driven on or before that date")
    args = p.parse_args()

    if len(args.when) == 4 and args.when.isdigit():
        year = int(args.when)
        periods = periods_in_year(year)

        if len(periods) == 1:
            r = periods[0]
            total = args.miles * r["business"] / 100
            print(f"{year}: {args.miles:,.0f} miles x {r['business']}c = ${total:,.2f}")
            return

        # Split year. Allocate miles across periods.
        allocated: dict[str, float] = {}
        for item in args.split:
            day_str, miles_str = item.split("=")
            day = date.fromisoformat(day_str)
            allocated[rate_for(day)["period"]] = float(miles_str)

        if not allocated:
            print(f"{year} had {len(periods)} different rates:\n")
            for r in periods:
                print(f"  {r['period']}  {r['business']}c/mile   ({r['source']})")
            print("\nSplit your miles with --split, for example:")
            first_end = periods[0]["period"].split("/")[1]
            print(f"  --split {first_end}=<miles driven in the first period>")
            print("\nApplying one rate to the whole year will be wrong.")
            raise SystemExit(1)

        remaining = args.miles - sum(allocated.values())
        last = periods[-1]["period"]
        allocated[last] = allocated.get(last, 0.0) + remaining

        total = 0.0
        print(f"{year} — rate changed mid-year, calculating per period:\n")
        for r in periods:
            miles = allocated.get(r["period"], 0.0)
            amount = miles * r["business"] / 100
            total += amount
            print(f"  {r['period']}  {miles:>10,.0f} mi x {r['business']:>5}c = ${amount:>12,.2f}")
        print(f"\n  {'total':<22}{args.miles:>10,.0f} mi{'':>12}= ${total:>12,.2f}")

        naive = args.miles * periods[-1]["business"] / 100
        diff = naive - total
        if abs(diff) >= 1:
            print(f"\n  Using only the later rate for the whole year would be "
                  f"${abs(diff):,.2f} {'too high' if diff > 0 else 'too low'}.")
        return

    day = date.fromisoformat(args.when)
    r = rate_for(day)
    total = args.miles * r["business"] / 100
    print(f"{day}: {args.miles:,.0f} miles x {r['business']}c = ${total:,.2f}")
    print(f"period {r['period']}, source {r['source']}")


if __name__ == "__main__":
    main()
