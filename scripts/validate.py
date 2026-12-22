#!/usr/bin/env python3
"""Validate every dataset in data/. No third-party dependencies."""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

errors: list[str] = []


def err(where: str, message: str) -> None:
    errors.append(f"{where}: {message}")


def load(name: str) -> dict:
    path = DATA / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        err(name, f"invalid JSON — {exc.msg} at line {exc.lineno}")
        return {}


def check_iso_date(where: str, value: str) -> None:
    try:
        date.fromisoformat(value)
    except (ValueError, TypeError):
        err(where, f"not an ISO date: {value!r}")


def validate_mileage(doc: dict) -> None:
    name = "mileage-rates.json"
    rates = doc.get("rates")
    if not isinstance(rates, list) or not rates:
        err(name, "missing or empty 'rates'")
        return

    check_iso_date(name, doc.get("last_verified", ""))

    # Optional block that says, with a date, that the next year's rate is not out yet.
    nxt = doc.get("next_year")
    if isinstance(nxt, dict):
        if not isinstance(nxt.get("published"), bool):
            err(name, "next_year.published must be true or false")
        check_iso_date(f"{name}.next_year", nxt.get("checked", ""))
        for field in ("year", "note", "watch_url"):
            if field not in nxt:
                err(f"{name}.next_year", f"missing field {field!r}")
        if nxt.get("published") is False and any(r.get("year") == nxt.get("year") for r in rates):
            err(name, f"next_year says {nxt.get('year')} is unpublished but rates contain that year")

    seen_periods: set[str] = set()

    for i, r in enumerate(rates):
        where = f"{name}[{i}]"
        for field in ("year", "period", "business", "charity", "medical_or_military_moving",
                      "source", "source_url"):
            if field not in r:
                err(where, f"missing field {field!r}")

        period = r.get("period", "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}/\d{4}-\d{2}-\d{2}", period):
            err(where, f"period must be 'YYYY-MM-DD/YYYY-MM-DD', got {period!r}")
        else:
            start, end = period.split("/")
            check_iso_date(where, start)
            check_iso_date(where, end)
            if date.fromisoformat(start) > date.fromisoformat(end):
                err(where, "period starts after it ends")
            if not start.startswith(str(r.get("year"))):
                err(where, "period year does not match 'year'")
            if period in seen_periods:
                err(where, f"duplicate period {period}")
            seen_periods.add(period)

        for field in ("business", "charity", "medical_or_military_moving"):
            v = r.get(field)
            if not isinstance(v, (int, float)) or not 0 < v < 200:
                err(where, f"{field} is not a plausible cents-per-mile value: {v!r}")

        url = r.get("source_url", "")
        if not url.startswith("https://www.irs.gov/"):
            err(where, f"source_url must point at irs.gov, got {url!r}")

    years = [r["year"] for r in rates if "year" in r]
    if years != sorted(years, reverse=True):
        err(name, "entries must be ordered newest first")

    # Every year must cover the full calendar year with no gap and no overlap.
    by_year: dict[int, list[tuple[date, date]]] = {}
    for r in rates:
        if "period" not in r or "/" not in r["period"]:
            continue
        s, e = r["period"].split("/")
        try:
            by_year.setdefault(r["year"], []).append((date.fromisoformat(s), date.fromisoformat(e)))
        except ValueError:
            continue
    for year, spans in by_year.items():
        spans.sort()
        if spans[0][0] != date(year, 1, 1):
            err(name, f"{year} does not start on 1 January")
        if spans[-1][1] != date(year, 12, 31):
            err(name, f"{year} does not end on 31 December")
        for (_s1, e1), (s2, _e2) in zip(spans, spans[1:]):
            if (s2 - e1).days != 1:
                err(name, f"{year} has a gap or overlap around {e1} → {s2}")


def validate_platforms(doc: dict) -> None:
    name = "platforms.json"
    items = doc.get("platforms")
    if not isinstance(items, list) or not items:
        err(name, "missing or empty 'platforms'")
        return
    known_forms = {"1099-K", "1099-NEC", "W-2"}
    ids: set[str] = set()
    for i, p in enumerate(items):
        where = f"{name}[{i}]"
        pid = p.get("id", "")
        if not re.fullmatch(r"[a-z0-9-]+", pid):
            err(where, f"id must be lowercase-kebab, got {pid!r}")
        if pid in ids:
            err(where, f"duplicate id {pid!r}")
        ids.add(pid)
        if p.get("category") not in {"rideshare", "delivery"}:
            err(where, f"unexpected category {p.get('category')!r}")
        if p.get("worker_classification") not in {"independent_contractor", "employee", "mixed"}:
            err(where, f"unexpected worker_classification {p.get('worker_classification')!r}")
        forms = p.get("forms_commonly_issued", [])
        if not forms:
            err(where, "forms_commonly_issued is empty")
        for f in forms:
            if f not in known_forms:
                err(where, f"unknown form {f!r}")
        for flag in ("annual_summary", "tracks_online_miles"):
            if not isinstance(p.get(flag), bool):
                err(where, f"{flag} must be a boolean")


def validate_categories(doc: dict) -> None:
    name = "deduction-categories.json"
    items = doc.get("categories")
    if not isinstance(items, list) or not items:
        err(name, "missing or empty 'categories'")
        return
    ids = {c.get("id") for c in items}
    for i, c in enumerate(items):
        where = f"{name}[{i}]"
        if not re.fullmatch(r"[a-z0-9-]+", c.get("id", "")):
            err(where, f"id must be lowercase-kebab, got {c.get('id')!r}")
        if not isinstance(c.get("typically_deductible"), bool):
            err(where, "typically_deductible must be a boolean")
        if not c.get("condition"):
            err(where, "condition is required — it is what makes the entry usable")
        for applies in c.get("applies_to", []):
            if applies not in {"rideshare", "delivery"}:
                err(where, f"unexpected applies_to value {applies!r}")
        for other in c.get("mutually_exclusive_with", []):
            if other not in ids:
                err(where, f"mutually_exclusive_with references unknown id {other!r}")
        line = c.get("schedule_c_line")
        if line is not None and not re.fullmatch(r"\d+[a-z]?", str(line)):
            err(where, f"schedule_c_line should be a line number or null, got {line!r}")


def validate_thresholds(doc: dict) -> None:
    name = "reporting-thresholds.json"
    items = doc.get("forms")
    if not isinstance(items, list) or not items:
        err(name, "missing or empty 'forms'")
        return
    for i, f in enumerate(items):
        where = f"{name}[{i}]"
        t = f.get("current_threshold", {})
        if not isinstance(t.get("amount_usd"), (int, float)):
            err(where, "current_threshold.amount_usd must be numeric")
        if t.get("logic") not in {"both", "either", "amount_only", "any_amount"}:
            err(where, f"unexpected threshold logic {t.get('logic')!r}")
        if not f.get("source_url", "").startswith("https://www.irs.gov/"):
            err(where, "source_url must point at irs.gov")


def validate_states(doc: dict) -> None:
    name = "state-estimated-tax.json"
    items = doc.get("states")
    if not isinstance(items, list) or not items:
        err(name, "missing or empty 'states'")
        return

    check_iso_date(name, doc.get("last_verified", ""))
    seen: set[str] = set()

    for i, s in enumerate(items):
        where = f"{name}[{i}]"
        code = s.get("code", "")
        if not re.fullmatch(r"[A-Z]{2}", str(code)):
            err(where, f"code must be a two-letter state code, got {code!r}")
        if code in seen:
            err(where, f"duplicate state code {code!r}")
        seen.add(code)

        kind = s.get("income_tax")
        if kind not in {"none", "flat", "graduated"}:
            err(where, f"unexpected income_tax {kind!r}")

        if not s.get("sources"):
            err(where, "every state must cite at least one official source")
        for j, src in enumerate(s.get("sources") or []):
            if not str(src.get("url", "")).startswith("https://"):
                err(f"{where}.sources[{j}]", "url must be https")

        if kind == "none":
            if s.get("rate_max_pct") not in (0, 0.0):
                err(where, "a state with no income tax must have rate_max_pct 0")
            continue

        for field in ("brackets_single", "brackets_joint", "subtraction", "starts_from",
                      "estimated_tax_form", "estimated_payment_threshold", "installment_split_pct"):
            if field not in s:
                err(where, f"missing field {field!r}")

        if s.get("starts_from") not in {"federal_agi", "schedule_c_net_profit"}:
            err(where, f"unexpected starts_from {s.get('starts_from')!r}")

        sub = s.get("subtraction") or {}
        if sub.get("type") not in {"none", "standard_deduction", "personal_exemption"}:
            err(where, f"unexpected subtraction.type {sub.get('type')!r}")

        split = s.get("installment_split_pct") or []
        if len(split) != 4 or sum(split) != 100:
            err(where, f"installment_split_pct must be four percentages summing to 100, got {split!r}")

        for key in ("brackets_single", "brackets_joint"):
            brackets = s.get(key) or []
            if brackets and brackets[0].get("over_usd") != 0:
                err(f"{where}.{key}", "first bracket must start at 0")
            thresholds = [b.get("over_usd") for b in brackets]
            if thresholds != sorted(thresholds):
                err(f"{where}.{key}", "brackets must be sorted by over_usd")

        for d in s.get("due_dates_2026") or []:
            check_iso_date(f"{where}.due_dates_2026", d.get("due", ""))


def main() -> int:
    validate_mileage(load("mileage-rates.json"))
    validate_platforms(load("platforms.json"))
    validate_categories(load("deduction-categories.json"))
    validate_thresholds(load("reporting-thresholds.json"))
    validate_states(load("state-estimated-tax.json"))

    if errors:
        print(f"{len(errors)} problem(s) found:\n")
        for e in errors:
            print(f"  {e}")
        return 1
    print("all datasets valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
