# gig-tax-data

**Open, machine-readable tax reference data for US gig workers.**

IRS standard mileage rates going back to 2011, the deduction categories rideshare and
delivery contractors actually use, how each platform reports income, and the reporting
thresholds that decide whether you get a form at all.

Every number carries a link to the IRS page it came from. A scheduled job checks the
dataset against irs.gov and fails when the IRS publishes something we do not have.

No dependencies. Plain JSON. Python 3.10+ only for the helper scripts.

---

## Why this exists

If you are building anything for gig workers — a calculator, a bookkeeping tool, an
accounting integration — you need this data and there is no clean canonical source for it.
So everyone retypes it from blog posts, and blog posts are wrong in three specific ways:

**Mid-year rate changes get flattened.** In 2026 the IRS business rate was **72.5 cents
through 30 June and 76 cents from 1 July**. The same thing happened in 2022 and 2011.
Apply one rate to the whole year and you are wrong:

```
$ python examples/mileage_deduction.py 2026 18000 --split 2026-06-30=9000

2026 — rate changed mid-year, calculating per period:

  2026-01-01/2026-06-30       9,000 mi x  72.5c = $    6,525.00
  2026-07-01/2026-12-31       9,000 mi x    76c = $    6,840.00

  total                     18,000 mi            = $   13,365.00

  Using only the later rate for the whole year would be $315.00 too high.
```

**The 1099-K threshold is widely misreported.** It is currently **$20,000 and more than
200 transactions** — both conditions. The planned drop to $600 is not what the IRS page
says today, and plenty of published guidance still quotes the number that never took effect.

**Gross is mistaken for net.** Rideshare platforms report fares on Form 1099-K at *gross*,
before commission. Deduct the withheld fees as expenses; do not quietly report a smaller
income figure to make it match your bank deposits.

---

## The data

| File | What it holds |
| --- | --- |
| [`data/mileage-rates.json`](data/mileage-rates.json) | IRS standard mileage rates, 2011–2026, split by period. Business, charity and medical/military-moving rates, each with its IRS release number and URL. |
| [`data/deduction-categories.json`](data/deduction-categories.json) | 18 expense categories with the Schedule C line they belong on, the condition that decides whether they qualify, and the ones that are **not** deductible. |
| [`data/platforms.json`](data/platforms.json) | 8 platforms: worker classification, which forms they issue, whether their mileage figure can be trusted, and what it leaves out. |
| [`data/reporting-thresholds.json`](data/reporting-thresholds.json) | 1099-K, 1099-NEC and W-2 thresholds, what each form reports, and the gotcha attached to each. |

### Shape of a mileage entry

```json
{
  "year": 2026,
  "period": "2026-07-01/2026-12-31",
  "business": 76,
  "charity": 14,
  "medical_or_military_moving": 23.5,
  "source": "IR-2026-29",
  "source_url": "https://www.irs.gov/irb/2026-29_irb"
}
```

Rates are in **cents per mile**. Periods are `YYYY-MM-DD/YYYY-MM-DD`, newest first, and
every calendar year is covered end to end with no gaps or overlaps — the validator
enforces that, which is how the split years stay trustworthy.

### Categories that are deliberately marked *not* deductible

Four entries exist to stop people claiming them: commuting miles, everyday clothing,
your own meals while working locally, and traffic fines. These are the four that come up
in every gig forum thread and they are wrong every time.

---

## Using it

Fetch the raw JSON directly, no install:

```python
import json, urllib.request

URL = "https://raw.githubusercontent.com/gigwriteoffs/gig-tax-data/main/data/mileage-rates.json"
rates = json.load(urllib.request.urlopen(URL))["rates"]

current = rates[0]
print(current["business"], "cents/mile", current["period"])
```

Or clone and use the helpers:

```bash
git clone https://github.com/gigwriteoffs/gig-tax-data
cd gig-tax-data

python examples/mileage_deduction.py 2026-03-14 4200   # a single date
python examples/mileage_deduction.py 2025 18000        # a whole, unsplit year
python scripts/validate.py                             # check every dataset
python scripts/check_irs.py                            # compare against live irs.gov
```

`check_irs.py` exits non-zero when the IRS has a rate this repo does not. It runs weekly
in CI, so the dataset announces its own staleness instead of rotting quietly.

---

## Keeping it honest

- **Every rate links to its IRS source.** If you do not trust an entry, click through.
- **`last_verified` is a real date**, not a build timestamp.
- **The validator checks structure *and* logic** — period continuity, plausible rate
  ranges, source URLs that actually point at irs.gov, cross-references between categories.
- **Corrections are welcome.** Open an issue with the IRS citation and it gets fixed.

## This is not tax advice

It is reference data. Whether any expense is deductible for you depends on facts a JSON
file cannot know. The datasets carry their own `disclaimer` fields for exactly this reason.
Talk to a tax professional before filing.

---

## Contributing

Most useful contributions, in order:

1. A correction with an IRS citation
2. A new platform entry, with a note on what its mileage figure actually counts
3. State-level data — currently out of scope, but a well-structured proposal is welcome

Run `python scripts/validate.py` before opening a pull request. CI runs it too.

## Licence

MIT for the scripts. The underlying rates and thresholds are facts published by the IRS
and are not subject to copyright; the compilation is released for unrestricted use.

Maintained alongside [GigWriteOffs](https://gigwriteoffs.com), a tax write-off calculator
for Uber, Lyft, DoorDash, Instacart and Amazon Flex drivers.
