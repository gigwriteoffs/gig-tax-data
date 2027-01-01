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

    # The depreciation component of the business rate. It is part of the rate, so it can
    # never exceed the business rate for the same year; a value above it would mean the
    # IRS treats more than the whole deduction as depreciation, which is impossible.
    br = doc.get("basis_reduction")
    if isinstance(br, dict):
        for field in ("description", "source", "source_url", "cents_per_mile"):
            if field not in br:
                err(f"{name}.basis_reduction", f"missing field {field!r}")
        cpm = br.get("cents_per_mile", {})
        if not isinstance(cpm, dict) or not cpm:
            err(f"{name}.basis_reduction", "cents_per_mile must be a non-empty object keyed by year")
            cpm = {}
        for year_key, cents in cpm.items():
            where = f"{name}.basis_reduction.cents_per_mile[{year_key}]"
            if not re.fullmatch(r"\d{4}", str(year_key)):
                err(where, "year key must be a four-digit year")
                continue
            if not isinstance(cents, (int, float)) or cents <= 0:
                err(where, f"must be a positive number, got {cents!r}")
                continue
            business = [r.get("business") for r in rates if r.get("year") == int(year_key)]
            if not business:
                err(where, f"no business rate on file for {year_key}")
            elif cents > min(b for b in business if isinstance(b, (int, float))):
                err(where, f"depreciation {cents} exceeds the business rate for {year_key}")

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

        for key in ("brackets_single", "brackets_joint"):
            rows = s.get(key) or []
            tops = [r.get("over_usd") for r in rows]
            if tops != sorted(tops):
                err(f"{where}.{key}", "brackets must be listed in ascending order of over_usd")
            if any("base_tax_usd" in r for r in rows) and not s.get("bracket_table_is_discontinuous"):
                err(f"{where}.{key}", "a bracket carries base_tax_usd, so the record must set bracket_table_is_discontinuous - consumers that sum rates will be wrong otherwise")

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


def validate_federal(doc: dict) -> None:
    name = "federal-tax-2026.json"
    if not doc:
        err(name, "missing or unreadable")
        return
    check_iso_date(name, doc.get("last_verified", ""))

    se = doc.get("self_employment_tax", {})
    for field, lo, hi in (("net_earnings_factor", 0.5, 1.0), ("social_security_pct", 1, 25),
                          ("medicare_pct", 0.5, 10), ("combined_pct", 1, 35)):
        v = se.get(field)
        if not isinstance(v, (int, float)) or not lo <= v <= hi:
            err(f"{name}.self_employment_tax", f"{field} is not plausible: {v!r}")
    if round(se.get("social_security_pct", 0) + se.get("medicare_pct", 0), 2) != se.get("combined_pct"):
        err(f"{name}.self_employment_tax", "combined_pct is not the sum of its parts")
    if not isinstance(se.get("social_security_wage_base_usd"), int):
        err(f"{name}.self_employment_tax", "social_security_wage_base_usd must be an integer")

    statuses = ("single", "married_filing_jointly", "head_of_household")
    sd = doc.get("standard_deduction_usd", {})
    for st in statuses:
        if not isinstance(sd.get(st), int):
            err(f"{name}.standard_deduction_usd", f"missing or non-integer {st}")

    for st in statuses:
        br = doc.get("brackets", {}).get(st) or []
        if not br:
            err(f"{name}.brackets", f"missing {st}")
            continue
        if br[0].get("over_usd") != 0:
            err(f"{name}.brackets.{st}", "first bracket must start at 0")
        overs = [b.get("over_usd") for b in br]
        rates = [b.get("rate_pct") for b in br]
        if overs != sorted(overs) or len(set(overs)) != len(overs):
            err(f"{name}.brackets.{st}", "thresholds must increase")
        if rates != sorted(rates) or len(set(rates)) != len(rates):
            err(f"{name}.brackets.{st}", "rates must increase")

    q = doc.get("qbi_section_199a", {})
    # The 2026 floor is the easiest thing in this file to get wrong, so it is checked hard.
    if q.get("minimum_deduction_usd") != 400 or q.get("minimum_qbi_to_qualify_usd") != 1000:
        err(f"{name}.qbi_section_199a",
            "for 2026 the minimum deduction is $400 and the minimum qualifying QBI is $1,000 "
            "(OBBBA sec. 70105); change these only with a source")
    if q.get("effective_for_tax_years_beginning_after") != 2025:
        err(f"{name}.qbi_section_199a", "the minimum deduction applies to tax years beginning after 2025")

    for url in doc.get("sources", []):
        if not url.startswith("https://www.irs.gov/"):
            err(name, f"source must point at irs.gov, got {url!r}")


def validate_benchmarks(fed: dict) -> None:
    """Recompute every row of the benchmark CSV from federal-tax-2026.json.

    The CSV is generated output, so the only question worth asking is whether it still
    agrees with the inputs published next to it. If someone edits a rate and forgets the
    CSV, this fails.
    """
    name = "benchmarks-2026.csv"
    path = DATA / name
    if not path.exists():
        err(name, "missing")
        return
    if not fed:
        return

    mileage = load("mileage-rates.json")
    periods = sorted((r for r in mileage.get("rates", []) if r.get("year") == 2026),
                     key=lambda r: r.get("period", ""))
    if len(periods) != 2:
        err(name, "expected exactly two 2026 mileage periods to split the year")
        return
    r1, r2 = (p["business"] / 100 for p in periods)

    se_cfg, q_cfg = fed["self_employment_tax"], fed["qbi_section_199a"]
    sd, brackets = fed["standard_deduction_usd"], fed["brackets"]

    def income_tax(taxable: float, br: list[dict]) -> float:
        tax = 0.0
        for i, b in enumerate(br):
            low = b["over_usd"]
            high = br[i + 1]["over_usd"] if i + 1 < len(br) else float("inf")
            if taxable > low:
                tax += (min(taxable, high) - low) * b["rate_pct"] / 100
        return tax

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    header = lines[0].split(",")
    expected = ["gross_income", "annual_miles", "filing_status", "mileage_deduction", "other_expenses",
                "net_profit", "se_tax", "qbi_deduction", "taxable_income", "federal_income_tax",
                "total_federal_tax", "effective_rate_on_gross_pct", "effective_rate_on_net_pct",
                "quarterly_payment"]
    if header != expected:
        err(name, f"unexpected columns: {header}")
        return

    checked = 0
    for n, line in enumerate(lines[1:], start=2):
        cells = line.split(",")
        if len(cells) != len(expected):
            err(f"{name}:{n}", "wrong number of columns")
            continue
        gross, miles = float(cells[0]), float(cells[1])
        filing = cells[2]
        if filing not in sd:
            err(f"{name}:{n}", f"unknown filing_status {filing!r}")
            continue

        deduction = miles / 2 * r1 + miles / 2 * r2
        net = gross - deduction
        if net <= 0:
            se = qbi = taxable = tax = 0.0
        else:
            base = net * se_cfg["net_earnings_factor"]
            se = 0.0 if base < se_cfg["filing_floor_net_earnings_usd"] else (
                min(base, se_cfg["social_security_wage_base_usd"]) * se_cfg["social_security_pct"] / 100
                + base * se_cfg["medicare_pct"] / 100)
            agi = net - se * se_cfg["deductible_share_of_se_tax"]
            before = max(0.0, agi - sd[filing])
            qbi = 0.0 if agi < q_cfg["minimum_qbi_to_qualify_usd"] else max(
                float(q_cfg["minimum_deduction_usd"]), q_cfg["rate_pct"] / 100 * min(agi, before))
            taxable = max(0.0, before - qbi)
            tax = income_tax(taxable, brackets[filing])

        for column, value in (("mileage_deduction", deduction), ("net_profit", net), ("se_tax", se),
                              ("qbi_deduction", qbi), ("taxable_income", taxable),
                              ("federal_income_tax", tax), ("total_federal_tax", se + tax)):
            got = float(cells[expected.index(column)])
            if abs(got - value) > 0.01:
                err(f"{name}:{n}", f"{column} is {got}, recomputed {value:.2f}")
        checked += 1

    if checked < 100:
        err(name, f"only {checked} rows — the published grid should be larger")


def validate_deadlines(doc: dict) -> None:
    """State estimated-tax deadlines.

    The whole point of this file is that the federal calendar is not universal, so the
    checks are about honesty rather than completeness: every record must carry the
    agency source it was read from and the date it was read, the dates must be real
    ISO dates, and `follows_federal_schedule` must agree with the dates themselves
    (that flag is what consumers branch on, so it must never drift from the data).
    """
    name = "state-estimated-tax-deadlines.json"
    fed = doc.get("federal_schedule") or {}
    fed_dates = {q: fed.get(q) for q in ("q1", "q2", "q3", "q4")}
    for q, value in fed_dates.items():
        check_iso_date(f"{name} federal_schedule.{q}", value)

    states = doc.get("states") or []
    if not states:
        err(name, "no state records")
    seen = set()
    for s in states:
        code = s.get("code", "?")
        where = f"{name} [{code}]"
        if code in seen:
            err(where, "duplicate state code")
        seen.add(code)
        if not s.get("source_urls"):
            err(where, "no source_urls — a row without the agency page it came from is not usable")
        check_iso_date(f"{where} verified_on", s.get("verified_on", ""))

        # Some agencies will not serve us at all (Colorado and Utah both answer a real
        # browser with a Cloudflare challenge). A row may still be published when the
        # rule itself was read in the state's own code, but then the form number is a
        # thing we have NOT seen, and saying so is the whole point: a blank form field
        # with no explanation reads as "this state has no form", which is a different
        # and wrong claim. So the two must travel together, and an explanation must not
        # sit next to a form number it would contradict.
        if s.get("estimated_tax_form_note") and s.get("estimated_tax_form"):
            err(where, "estimated_tax_form_note explains a form that could not be read, so estimated_tax_form must be null")
        if s.get("state_income_tax") and not s.get("estimated_tax_form") and not s.get("estimated_tax_form_note"):
            err(where, "no estimated_tax_form and nothing explaining its absence")

        # Optional, being backfilled: what the state accepts as a prior-year shelter.
        # Federally, paying 100% of last year's tax protects you (110% above $150,000 of
        # AGI). That is not universal: Arkansas offers no prior-year shelter at all and
        # the District of Columbia only offers 110%. Those two answers are the ones that
        # cost money, so a row that claims either must spell it out in note, and a row
        # that simply has not been verified must say that rather than imply "none".
        harbor = s.get("prior_year_safe_harbor")
        if harbor is not None:
            allowed = {"100%", "110%", "none", "not stated on the pages read"}
            if harbor not in allowed:
                err(where, f"prior_year_safe_harbor={harbor!r} is not one of {sorted(allowed)}")
            elif harbor in {"none", "not stated on the pages read"} and not s.get("note"):
                err(where, "prior_year_safe_harbor says there is no verified prior-year shelter, so note must explain it")
        # Optional, being backfilled: how much of THIS year the state is willing to
        # accept. Federally the figure is 90%, and almost every state copies it, so a
        # row that says anything else is either a real exception (Oklahoma asks for 70%)
        # or a transcription mistake. Either way it must be explained in note, because a
        # consumer that trusts a wrong number here underpays by design.
        cur = s.get("current_year_safe_harbor_pct")
        if cur is not None:
            if not isinstance(cur, int) or not 0 < cur <= 100:
                err(where, f"current_year_safe_harbor_pct={cur!r} is not a percentage")
            elif cur != 90 and not s.get("note"):
                err(where, f"current-year test is {cur}%, not the usual 90%, so note must say so")

        # Mississippi: the state plainly has an income tax, but neither its revenue
        # department nor the Secretary of State (who publishes the department's
        # regulations) will serve us, and the Legislature publishes bill text rather than
        # the Code, so the estimated-tax rule has no primary source we can reach at all.
        # That is a third state of knowledge, distinct from "no quarterly requirement",
        # and it must not be able to masquerade as either of the other two: a consumer
        # has to be able to tell "we checked and there is nothing" from "we could not
        # check". So the row carries individual_quarterly_requirement=None plus an
        # explicit list of the fields that are missing, and may not invent any of them.
        if s.get("state_income_tax") and s.get("individual_quarterly_requirement") is None \
                and "individual_quarterly_requirement" in s:
            unverified = s.get("unverified_at_source")
            if not isinstance(unverified, list) or not unverified:
                err(where, "individual_quarterly_requirement is null, so unverified_at_source must list what could not be read")
            else:
                for field in unverified:
                    if s.get(field) not in (None, [], {}):
                        err(where, f"{field} is listed in unverified_at_source but carries a value")
                if "individual_quarterly_requirement" not in unverified:
                    err(where, "individual_quarterly_requirement is null but is not listed in unverified_at_source")
            if s.get("follows_federal_schedule") is not None:
                err(where, "the quarterly rule was not read, so follows_federal_schedule must be null, not a guess")
            if not s.get("estimated_tax_form_note"):
                err(where, "say in estimated_tax_form_note which sources refused us")
            if not s.get("note"):
                err(where, "a row published with its rule unverified must explain in note what IS verified")
        elif s.get("state_income_tax") and s.get("individual_quarterly_requirement") is False:
            # A state can tax income and still put no individual on a quarterly calendar
            # (Idaho). Such a row must say so instead of inventing four dates, and it has
            # to carry the statute or the form that proves the absence.
            if s.get("due_dates") or s.get("installment_split_pct") or s.get("threshold"):
                err(where, "no individual quarterly requirement, so it must not carry due dates, a split or a threshold")
            if s.get("follows_federal_schedule") is not False:
                err(where, "no individual quarterly requirement, so follows_federal_schedule must be false")
            if not s.get("note"):
                err(where, "a state that taxes income but sets no quarterly schedule must explain that in note")
            if not s.get("estimated_tax_form") and not s.get("estimated_tax_form_note"):
                err(where, "name the voucher the state does use, or say in estimated_tax_form_note why it could not be read")
        elif s.get("state_income_tax"):
            dates = s.get("due_dates") or {}
            if sorted(dates) != ["q1", "q2", "q3", "q4"]:
                err(where, "due_dates must have q1..q4")
            for q, value in dates.items():
                check_iso_date(f"{where} due_dates.{q}", value)
            if not s.get("estimated_tax_form") and not s.get("estimated_tax_form_note"):
                err(where, "state has an income tax but no estimated_tax_form")
            if not s.get("threshold"):
                err(where, "state has an income tax but no threshold — the threshold is the first thing a driver needs")
            # New Mexico ties the duty to the duty to file, not to an amount. A row may
            # say so, but it must not leave a consumer guessing which it meant.
            if "no dollar trigger" in (s.get("threshold") or "").lower() and not s.get("note"):
                err(where, "threshold says there is no dollar trigger, so note must explain what the duty follows instead")
            matches = dates == fed_dates
            if s.get("follows_federal_schedule") is not matches:
                err(where, "follows_federal_schedule disagrees with due_dates")
            if not matches and not s.get("note"):
                err(where, "dates differ from the federal calendar but nothing explains why — that note is the reason this file exists")
            split = s.get("installment_split_pct")
            if split and sum(split) != 100:
                err(where, f"installment_split_pct sums to {sum(split)}, not 100")
        else:
            if s.get("due_dates") or s.get("estimated_tax_form"):
                err(where, "no state income tax, so it must not carry state due dates or a form")

    covered = (doc.get("coverage") or {}).get("covered")
    if covered != len(states):
        err(name, f"coverage.covered={covered} but the file holds {len(states)} records")


def main() -> int:
    validate_mileage(load("mileage-rates.json"))
    validate_platforms(load("platforms.json"))
    validate_categories(load("deduction-categories.json"))
    validate_thresholds(load("reporting-thresholds.json"))
    validate_states(load("state-estimated-tax.json"))
    validate_deadlines(load("state-estimated-tax-deadlines.json"))
    federal = load("federal-tax-2026.json")
    validate_federal(federal)
    validate_benchmarks(federal)

    if errors:
        print(f"{len(errors)} problem(s) found:\n")
        for e in errors:
            print(f"  {e}")
        return 1
    print("all datasets valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
