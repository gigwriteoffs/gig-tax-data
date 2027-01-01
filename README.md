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

**The 1099-NEC threshold moved and almost nobody noticed.** For tax years beginning after
2025 it is **$2,000, not $600**, and it may be indexed for inflation from 2027 (Instructions
for Forms 1099-MISC and 1099-NEC, rev. 12/2026). The practical effect for a part-time
driver: a platform that sent a form for 2025 may send nothing for 2026 while the tax owed
is identical. Anything that hard-codes 600 as "the 1099 threshold" is now wrong.

**Gross is mistaken for net.** Rideshare platforms report fares on Form 1099-K at *gross*,
before commission. Deduct the withheld fees as expenses; do not quietly report a smaller
income figure to make it match your bank deposits.

---

## The data

| File | What it holds |
| --- | --- |
| [`data/mileage-rates.json`](data/mileage-rates.json) | IRS standard mileage rates, 2011–2027, split by period. Business, charity and medical/military-moving rates, each with its IRS release number and URL, plus the depreciation component of the business rate. |
| [`data/deduction-categories.json`](data/deduction-categories.json) | 18 expense categories with the Schedule C line they belong on, the condition that decides whether they qualify, and the ones that are **not** deductible. |
| [`data/platforms.json`](data/platforms.json) | 8 platforms: worker classification, which forms they issue, whether their mileage figure can be trusted, and what it leaves out. |
| [`data/reporting-thresholds.json`](data/reporting-thresholds.json) | 1099-K, 1099-NEC and W-2 thresholds, what each form reports, and the gotcha attached to each. |
| [`data/state-estimated-tax.json`](data/state-estimated-tax.json) | 11 states: individual income tax brackets, what the state subtracts before applying them, whether it starts from federal AGI or from Schedule C profit, QBI conformity, estimated-tax form, threshold and installment split. |
| [`data/state-estimated-tax-deadlines.json`](data/state-estimated-tax-deadlines.json) | Deadlines, forms and filing thresholds for state estimated tax, one record per jurisdiction, each with the agency page it was read from and the date it was read. **All 51** — see below. |
| [`data/federal-tax-2026.json`](data/federal-tax-2026.json) | The federal side of the same calculation: self-employment tax rates and wage base, 2026 standard deduction, all three rate schedules, and the section 199A rules as amended for 2026. |
| [`data/benchmarks-2026.csv`](data/benchmarks-2026.csv) | 192 worked scenarios: 8 income levels x 8 mileage levels x 3 filing statuses, with every intermediate figure. Generated from the file above and re-checked row by row in CI. |

### The two things that actually differ between states

The headline rate is the least useful number in state tax. Two structural facts decide what a
driver really owes, and `state-estimated-tax.json` records both for every state:

**`starts_from`** — a state that begins at federal adjusted gross income inherits the
deduction for half of self-employment tax and the federal standard deduction. A state that
begins at Schedule C net profit does not. New Jersey taxes gig profit at rates starting at
1.4% and Pennsylvania at a flat 3.07%, yet both start from the profit itself, which is why
they can collect more than a state with a far higher top rate.

**`conforms_federal_qbi_199a`** — the 20% qualified business income deduction is federal.
Every state in this dataset that has an income tax declines to copy it, so the same profit
produces two different taxable incomes on the same tax return.

The `installment_split_pct` field matters for the same reason: it is `[25, 25, 25, 25]` in
most states but `[30, 40, 0, 30]` in California, so paying the IRS's even quarters to
California leaves you underpaid in April and June.

### April 15 / June 15 / September 15 / January 15 is a federal calendar, not a national one

Almost every calculator, blog post and chatbot answer repeats the four federal dates and then
says "your state may differ" without saying how. `state-estimated-tax-deadlines.json` is where
the difference is written down.

Two states in the file break the pattern, and they break it in opposite directions.

**Iowa** moves every installment to the **end** of the month — April 30, June 30, September 30 and
January 31 — and its threshold for having to pay at all went from $200 to **$1,000** for tax years
beginning on or after January 1, 2026. A driver who copies the federal calendar there is two weeks
early four times a year, which is harmless; a driver who copies an old $200 threshold into a 2026
answer is wrong.

**Virginia** moves only the first one, and it moves it *later*: the first 2026 installment is due
**May 1**, the other three are the federal dates. This is the one that actually costs money in the
other direction — a Virginia driver who reads "April 15" in a national article and pays on April 15
is fine, but a tool that prints Virginia's own four dates from the federal template shows the wrong
first date. Virginia also flips to mandatory electronic payment for everything afterwards once a
single estimated installment exceeds $1,500.

Thresholds vary far more than dates. **Missouri and South Carolina ask for a declaration of
estimated tax at $100** (Section 143.521.1, RSMo; SC1040ES instructions) — a tenth of the federal
$1,000, and low enough that a part-time driver with a few thousand dollars of profit in those states
is already over it. Above that: New York **$300**, New Jersey **$400**, Alabama, California, Kansas,
Michigan, Minnesota, Nebraska, Ohio and Wisconsin **$500**, Illinois, Indiana, Iowa, North Carolina,
Oregon and Virginia **$1,000**, and Arizona does not ask most drivers for estimated payments at all
until federal AGI passes **$75,000** in two consecutive years. That is a tenfold spread below the
federal number and a sevenfold spread above it, hidden behind one sentence of boilerplate.

And the threshold is not always measured on the same thing. **Indiana's $1,000** counts state *and*
county tax together, because Indiana's local income tax is assessed on the same return — so the same
profit crosses the line sooner in a high-LIT county. **Nebraska's $500** is measured *after* the
personal exemption credit ($176 per exemption for 2026), not before it.

Two more details that only show up in the agency's own text. **Ohio** collects school district
income tax on the same OUPC coupon as the state tax, so a driver in one of those districts has two
taxes on one date, not one. **Oregon** applies its $1,000 test *before* you subtract any prior-year
refund you rolled forward, which is the opposite of how most people read the same sentence.

### A state can tax income and still have no quarterly calendar at all (Idaho)

Idaho is the row that broke this file's schema, and the reason the schema now has
`individual_quarterly_requirement`. Idaho taxes income, but it puts no individual on a quarterly
schedule: Idaho Code [section 63-3036A](https://legislature.idaho.gov/statutesrules/idstat/Title63/T63CH30/SECT63-3036A/),
the provision that imposes the estimated-tax duty, applies to "any corporation subject to this
chapter". Form 51, which is literally titled *Estimated Payment of Individual Income Tax*, carries no
quarterly due dates — it is one voucher, used to pay what a valid filing extension requires (100% of
last year's tax or 80% of this year's estimate, by April 15; under $50 can be skipped) and to make
optional prepayments towards next year. There is no extension to pay, so interest runs from April 15.

The practical read for a driver: in Idaho you still owe the four *federal* payments, but the state
itself wants nothing until you file. A tool that prints four state deadlines for Idaho is inventing
them. That is why a row like this has `due_dates: null`, `threshold: null` and
`follows_federal_schedule: false`, and why CI now rejects any row that claims no quarterly
requirement while still carrying dates, a split or a threshold.

### Paying 100% of last year's tax does not protect you everywhere (Arkansas, DC)

The advice everyone repeats — "just pay 100% of last year's tax and you cannot be penalised" — is a
*federal* rule (110% above $150,000 of AGI), and two jurisdictions in this file do not offer it.

**Arkansas** offers no prior-year shelter at all. The AR1000ES instructions for 2026 require the
taxpayer to estimate "an amount not less than ninety percent (90%) of the amount actually due", and
failing to pay that on a quarterly due date adds a penalty of **10% per annum, assessed quarterly**,
on the underestimate. There is no sentence anywhere in the booklet letting last year's number stand
in for this year's.

**The District of Columbia** offers 110% and nothing below it: OTR lists the individual safe harbours
as a current-year liability under $100, no DC liability in the preceding year, 90% of this year, or
110% of last year — for a full-year resident. There is no plain-100% option at any income level, and
underpayment interest is 10% **compounded daily**, charged automatically since 2005.

That is why rows now carry an optional `prior_year_safe_harbor` field with one of `100%`, `110%`,
`none`, or `not stated on the pages read`. The last value is deliberate: North Dakota's agency pages
do not state the percentages and we would not guess them. CI rejects any other value, and requires a
`note` whenever the answer is `none` or unverified.

### A state can require estimated tax with no dollar threshold (New Mexico), or demand two conditions (North Dakota)

Every other jurisdiction here answers "when must I pay?" with an amount. Two do not.

**New Mexico** ties the duty to the duty to file: Section 7-2-12.2 NMSA 1978 requires estimated tax
from *every individual who must file a New Mexico personal income tax return*. The $1,000 figure that
appears on the department's page is not a threshold for paying — it is the point above which the
department computes an underpayment penalty. New Mexico also accepts something no other state in this
file does: a single lump sum paid on April 15 of the tax year instead of four instalments.

**North Dakota** needs both conditions true at once — you must be required to pay *federal* estimated
tax **and** expect more than $1,000 of North Dakota net tax liability. Fail either and the state wants
nothing. In practice a driver fails the second one anyway, because North Dakota's bottom bracket is
**0%**: on the rate table the agency had published as of 2026-12-28 (still labelled tax year 2025),
the first $48,475 of North Dakota taxable income for a single filer is taxed at zero, then 1.95%, then
2.50%. Note the date — that is the third agency in this file publishing stale numbers, after Idaho's
rate page and Kentucky's "4 percent".

### A driver in DC may also be an "unincorporated business"

The District taxes unincorporated businesses separately from personal income, and D.C. Code
[Sec. 47-1808.01](https://code.dccouncil.gov/us/dc/council/code/sections/47-1808.01) excludes a trade
or business only where **more than 80% of gross income is from personal services actually rendered
and capital is not a material income-producing factor**. For a rideshare or delivery driver the second
half of that test is an open question, not a settled no: the car is the capital. If the tax applies,
the exemption is $5,000
([Sec. 47-1808.04](https://code.dccouncil.gov/us/dc/council/code/sections/47-1808.04)), the estimated
threshold becomes $1,000 instead of $100, and the fourth business instalment is due **December 15**,
not January 15. This file records the question in the DC `note`; it does not answer it, because the
agency pages do not.

### Three states move the goalposts rather than the dates (Delaware, Oklahoma, Louisiana)

Most of the variation in this file is in the dollar trigger. Three jurisdictions move something else.

**Delaware** moves the calendar. Its first instalment — and its annual return — fall on **April 30**,
two weeks after the federal date, after which the year rejoins the federal schedule on June 15,
September 15 and January 15. Its trigger is **$800**, a figure used nowhere else: not the $500 of the
mid-sized group, not the federal $1,000. See Form PIT-EST instructions for 2026 (rev. 11/10/25).

**Oklahoma** moves the percentage. Everywhere else in this file the current-year test is 90%; Form
OW-8-ES asks for **70%** — you may legally prepay only seven tenths of this year's Oklahoma tax. The
bill for that generosity arrives as underpayment interest of **20% a year**, the highest rate here, and
it is switched off entirely when the tax shown on the return is under $1,000. That pairing is why the
record carries a `current_year_safe_harbor_pct` field: a tool that assumes 90% everywhere will tell an
Oklahoma driver to overpay, and a tool that assumes the federal interest rate will understate the cost
of getting it wrong. CI now requires a `note` whenever that field is not 90.

**Louisiana** moves the trigger for couples. It is the only jurisdiction in this file where filing
jointly doubles the figure: **$1,000 single, $2,000 joint** (Form IT-540ESi, 2026). Two drivers filing
together can therefore owe twice as much before the state wants anything in advance. Louisiana is also
the simplest arithmetic of any state with an income tax from 2026-01-01 — a flat 3% on federal AGI less
a $12,875 / $25,750 standard deduction — and the only one whose estimated-tax instructions never
mention a prior-year safe harbour at all; its record says `not stated on the pages read` rather than
guessing that the federal 100% rule carries over.

### Two conditions, two ways (North Dakota and Maine)

North Dakota builds its second condition out of *federal* law: you must owe federal estimated tax **and**
more than $1,000 of North Dakota tax. **Maine** builds its second condition out of *last year*: 36 M.R.S.
section 5228 requires $1,000 or more of Maine tax this year **and** a prior-year Maine liability that was
also $1,000 or more. The consequence is worth stating plainly, because no summary of "Maine estimated
tax" says it: a driver whose first substantial year is 2026 owes Maine no instalments at all, because the
prior-year leg fails. **Connecticut** reaches the same place by a different route — if you were a
Connecticut resident last year and filed no return because you had no liability, no estimated tax is due
this year whatever you earn.

And one more trap that only shows up when you read the form a driver would actually use: **West
Virginia's** $600 trigger is switched off when the unwithheld amount is under **10% of total estimated
tax**, the reverse of the usual "small amounts still count". Its instruction booklet (IT-140ESI, dated
September 2023) also still prints the pre-cut rate schedule of 2.36%–5.12%, while the department's own
2025 schedule is 2.22%–4.82% and no 2026 schedule had been published as of 2026-12-29. Filling in that
worksheet as printed overstates the tax. That is the fifth agency in this file publishing stale numbers,
after Idaho, Kentucky, North Dakota and Georgia's 500-ES worksheet — and in Oklahoma's case the
department's own link to the tax-year-2026 OW-8-ES returns 404 from its server, so the rules in that row
were read in the 2027 form and confirmed word for word in the 2025 one.

### Hawaii is the one state that does not use the 15th

Every other jurisdiction in this file that has instalments puts them on the 15th of a month, or moves
one of them (Delaware's April 30, Virginia's May 1) or all of them (Iowa's month-ends). **Hawaii** keeps
the four-payment shape and shifts every single date forward five days: **April 20, June 20 and September
20, 2026, and January 20, 2027** (Form N-11 instructions, rev. 2026). A
calendar built by copying the federal dates and relabelling the state is therefore five days early in
Hawaii, which is harmless, and a calendar built from a secondary "states follow the federal schedule"
claim is wrong in a way that costs an instalment.

Hawaii is also the softest current-year test anywhere in this file. Form N-210's instructions set the
required annual payment at the smaller of **60% of this year's tax** or 100% of last year's — thirty
points below the federal 90%, ten below Colorado and Oklahoma, with no 110% step-up for higher incomes
and underpayment interest of only 2/3% a month. Three different numbers now live in
`current_year_safe_harbor_pct` (60, 70, 80), which is the reason that field exists: a tool that assumes
90% everywhere tells a Hawaii driver to prepay half as much again as the state asks for.

### Two states tax income and still have no quarterly calendar (Idaho and Utah)

Idaho was the first: Idaho Code 63-3036A imposes the estimated-tax duty on corporations only, and Form 51
carries no due dates. **Utah** is the second, and the proof is the absence rather than a sentence. Part 5
of the Individual Income Tax Act is where every procedural duty lives — who must file, when tax is paid,
interest, penalties — and it runs 501, 502, 503, 504, 505, 507 through 522, then 527 through 552, with no
estimated-tax section anywhere in it. Quarterly instalments in Utah exist only for corporations, in
chapter 7. What individuals get instead is a single test at the return due date: section 59-10-516 holds
off the section 59-1-401 penalty during an extension if 90% of this year's tax or 100% of last year's has
been paid by April 15.

Both rows carry `individual_quarterly_requirement: false`, and CI already refuses to let such a row also
carry four invented due dates. Utah's rate is flat **4.45%** from 2026-01-01 (section 59-10-104, as
amended by chapter 250 of the 2026 General Session) — a figure most summaries have not caught up with,
and H.B. 62 is already filed for the 2027 session.

### When the agency will not let us read the form (Colorado and Utah)

`tax.colorado.gov` and `tax.utah.gov` both answer a real browser with a Cloudflare challenge, so for
these two we could not read the voucher at its source. We did not guess the form number from memory, and
we did not leave the field blank without saying why — a blank `estimated_tax_form` next to an income-tax
state reads as *"this state has no form"*, which is a different and false claim. Both rows set
`estimated_tax_form` to `null` and carry a new **`estimated_tax_form_note`** explaining what was blocked
and where the rule itself came from, and CI now requires that pairing: the note may not sit next to a
form number it would contradict, and an income-tax row may not have neither.

For Colorado the rule came from the statute, which is better than the form anyway. C.R.S. section
39-22-605 sets four 25% instalments on the federal dates, a required annual payment of the lesser of
**70%** of this year's Colorado liability or 100% of last year's (110% above $150,000 of prior-year
federal AGI, $75,000 filing separately), no addition to tax when the year's tax after credits is under
$1,000, and — stated explicitly, which is unusual — that the interest under section 39-21-110.5 is *the
only* penalty for underpaying.

### Nine states, not six, have no individual income tax (Alaska, New Hampshire, Wyoming)

The familiar list is Texas, Florida, Washington, Tennessee, Nevada and South Dakota. Three more belong on
it for 2026, and each got there by a different route — which is part of why all three are badly covered.

**Alaska** is the strange one: it *has* an income-tax chapter, and that chapter says it does not apply to
you. AS 43.20.010, *Tax on individuals, fiduciaries, and corporations*, was repealed by section 13 of
chapter 70, SLA 1975, and AS 43.20.012(a) now reads that the tax imposed by the chapter "does not apply
to ... an individual". Then AS 43.20.012(b) together with AS 43.20.013 lets an individual file a return
under that same chapter anyway, for the single purpose of claiming a credit of up to $100 for certain
contributions — a return under an income tax that does not apply to the filer.

**New Hampshire** is the one most likely to be stale in a tool written before 2025. It never taxed wages
or self-employment income, but it did tax interest and dividends, and a lot of current writing still tells
residents to file Form DP-10 and estimate against it. RSA chapter 77, *Taxation of Incomes*, is **repealed
in its entirety** by 2021, 91:99, II, effective January 1, 2025. For 2026 there is nothing left to
estimate.

**Wyoming** we could only prove from the agency's own report, and the row says exactly that. Neither the
statute viewer nor the statute-download page at `wyoleg.gov` would serve us, so the citation is the
Department of Revenue's **2026 Annual Report** (fiscal year ending 30 June 2026): the department is made
up of the Liquor, Excise, Administrative Services, Mineral and Property Tax divisions, and the word
"income" does not appear anywhere in it. Note what the row does *not* claim: unlike Texas and Nevada,
no constitutional prohibition is cited, because we have not read one at a primary source. "Levies none
today" and "could never levy one" are different statements and this file only makes the first.

### Kentucky is the only state that triggers on gross income, not on tax

Every other threshold in this file is an amount of *tax* — $100 in DC, $500 in California, $1,000 in
Oregon. **Kentucky** measures something else entirely. KRS 141.305(1)(a) starts the duty once gross income
from sources other than wages subject to Kentucky withholding is reasonably expected to exceed **$5,000**,
which a full-time driver passes in roughly two months of gross fares. What saves most of them is
KRS 141.305(2): no estimated tax at all if the liability is expected to be **$500 or less**. So the
correct logic for Kentucky is two tests in order, not one, and a tool that models only the dollar-of-tax
threshold will tell a $30,000-gross driver with a small liability that Kentucky never applied to them —
right answer, wrong reason, and wrong the moment the liability crosses $500.

Kentucky also writes none of the mechanics down: KRS 141.305(3) simply adopts 26 U.S.C. section 6654 for
both timing and arithmetic, with four substitutions (the Kentucky liability is the base, federal-only
provisions drop out, the addition to tax becomes a penalty under KRS 131.180, and the underpayment rate
comes from KRS 131.183 rather than section 6621). The rate is a flat 3.5% from 1 January 2026 (HB 1, 2025
Regular Session) — the department's own site was still printing "4 percent" when we checked it.

### Mississippi: when even the rule has no reachable source

Mississippi is the only row in this file published with its estimated-tax rule **unverified**, and it is
worth explaining why we published it at all rather than leaving a hole at 50 of 51.

Everything is blocked. `dor.ms.gov` answers *"you have been blocked"*. `sos.ms.gov`, which publishes the
Administrative Code containing the department's own income-tax regulations, answers a Cloudflare challenge
even to a real browser. The Legislature publishes bill text but not the Code. There is no primary source
for the Mississippi estimated-tax schedule that we can reach.

What we can reach is the enrolled bill, and it carries the part that matters most to a driver. H.B. 1 of
the 2025 Regular Session (*As Sent to Governor*), amending Miss. Code section 27-7-5, levies **no tax at
all on the first $10,000** of taxable income — the first $5,000 since 2022, the next $5,000 since 2023 —
and above $10,000 sets 4.7% (2024), 4.4% (2025), **4% (2026)**, 3.75% (2027), 3.5% (2028), 3.25% (2029)
and 3% from 2030, with further triggered cuts from 2031 once the Working Cash-Stabilization Reserve Fund
is full. S corporations are outside the tax entirely.

So the row ships with `state_income_tax: true`, `individual_quarterly_requirement: **null**`, and a new
**`unverified_at_source`** array naming every field we could not fill. That third state of knowledge is
the point: `false` means *we read the law and there is no quarterly requirement* (Idaho, Utah), `null`
plus `unverified_at_source` means *we could not read anything*. CI enforces the difference — a null row
may not carry invented dates, a threshold, a split or a guessed `follows_federal_schedule`, and it must
name the missing fields and explain in `note` what *is* verified.

### Rhode Island's $250, and why the statute beat the form

**Rhode Island** has the second-lowest trigger in the file after the $100 of DC, Missouri and South
Carolina, and it lives in the statute rather than on a form: R.I. Gen. Laws section 44-30-55(a) requires a
declaration once the Rhode Island tax can reasonably be expected to exceed allowable credits by **$250 or
more**, *whether or not* a federal declaration is required — so the federal $1,000 trigger tells a Rhode
Island driver nothing. Section 44-30-56 then fixes four **equal** instalments on the federal dates.

`tax.ri.gov` would not serve us, so this row too has `estimated_tax_form: null` with a note. Two details
came out of the statute that a voucher would probably not have shown: the declaration itself is due on the
15th day of the *fourth month* of the taxable year, and filing the return with full payment by the 15th
day of the *second month* after year end counts as the declaration if none was otherwise due. The
prior-year shelter is in neither section, so it is recorded as `"not stated on the pages read"` rather
than assumed to be the federal 100%.

### Maryland prices in your county, and asks for 110% from everyone

Two things about **Maryland** break assumptions a federal-shaped tool makes. First, the prior-year
shelter is **110% with no income condition**: the 2026 PV worksheet tells anyone expecting more income
than last year to pay at least 110% of the prior year's tax, where the federal rule and nearly every
state only step up above $150,000 of AGI. Second, the **county** income tax rides on the same voucher, so
the $500 trigger is measured on state plus local tax together — county rates for 2026 run from 2.25%
(Worcester, and the rate nonresidents use) to 3.30% (Dorchester and Kent), with Anne Arundel and Frederick
on graduated local schedules. A driver in Dorchester County therefore crosses Maryland's $500 line at a
noticeably lower profit than the state rate alone implies. Maryland also lets you drop the January 15
instalment by filing the return and paying the balance by **January 31**.

### "No income tax" states still have a definition problem (Nevada)

Nevada's ban is constitutional, not merely legislative — Article 10, Section 1(9): *"No income tax
shall be levied upon the wages or personal income of natural persons."* The same subsection leaves
business income taxable, and Nevada's commerce tax reaches further than drivers expect: under NRS
363C.030(2)(b) a natural person **is** a "business entity" if they file a Schedule C. The relief is
in the rate section, not the definition — the tax is imposed only on Nevada gross revenue above
**$4,000,000** (NRS 363C.200), and the Department *may not* require a return from anyone at or below
that figure. So the answer for a driver is still "you file nothing with Nevada", but the reason is a
threshold, not an exemption, and that distinction is what gets lost when a chatbot compresses this to
"Nevada has no taxes".

The file is published while incomplete on purpose. `coverage` states how many of the 51
jurisdictions are in it, and the rule we hold ourselves to: a row is added only after that
state's own agency page or form instructions has been read, never from memory and never from a
secondary source. CI enforces that every row carries `source_urls` and `verified_on`, and that
`follows_federal_schedule` still agrees with the dates next to it.

### No income tax is not the same as no tax on driving

Washington is the entry worth reading before you repeat "Washington has no state tax."
It is true for income tax in 2026, and the state still taxes the activity: Washington DOR's
own table of tax classifications files **"Ride Share/Food Delivery Drivers"** under the
**public utility tax** — 0.642% for urban transportation, 1.926% for motor transportation —
charged on *gross income* in lieu of the business and occupation tax, with no deduction for
mileage or expenses. That is recorded in a `gross_receipts_tax` object on the Washington entry.

The exemption there is the part that gets copied wrong. RCW 82.16.040 exempts a person whose
total gross income is **less than $2,000 for a monthly period** — but it also says that at
$2,000 or more "no exemption or deductions from the gross operating revenue is allowed."
It is a cliff, not an allowance: it does not shave $2,000 off a good month, it stops applying
to the month entirely. Hence `monthly_exemption_is_a_cliff: true`.

Washington also has a future income tax on the books: Senate Bill 6346 (2026) imposes 9.9%
from January 1, 2028 on adjusted gross income over $1 million, first returns due in 2029.
That is in `future_income_tax`, not in `rate_max_pct`, because it is not the 2026 rate.

### The state bill can be zero while the city bill is not (Ohio)

Ohio is the opposite of the Washington case above. Its **Business Income Deduction** makes the
first **$250,000** of business income ($125,000 married filing separately) 100% deductible and
taxes only the excess, at a flat **3%** — and the department's own FAQ confirms that a sole
proprietorship counts as business income. So a driver with a Schedule C profit and no other income
owes **$0 of Ohio state income tax**, which is why the bracket table on the Ohio entry applies to
nonbusiness income only.

What is easy to get wrong is what follows. Two local taxes sit under the state one and neither
honours that deduction, so they are recorded in a `local_taxes` array:

- **Municipal income tax.** R.C. 718.01(D)(1) defines "net profit" for an individual as the net
  profit required to be reported on Schedule C, E or F. That is the driving profit itself. R.C.
  718.04 caps the rate at **1% without a vote of the municipality's electors**, with pre-March 23,
  2015 ordinances grandfathered above it.
- **School district income tax**, paid on the same OUPC coupon as the state tax but with its own
  separate "more than $500" estimated-payment test. Whether it reaches a driver depends on the base
  the district chose: R.C. 5748.01 defines the earned-income base to include net earnings from
  self-employment under IRC 1402(a), to the extent included in modified adjusted gross income.

One more detail for anyone computing Ohio tax from the brackets: the state's published table is not
continuous. It reads 0% to $26,050, then **$342.00 plus 2.750%**, then **$2,394.32 plus 3.125%** —
and $2,394.32 is $18.69 more than carrying the lower rate up to $100,000. Those base amounts are in
`base_tax_usd`, the record sets `bracket_table_is_discontinuous: true`, and CI now refuses a record
that carries base amounts without that flag.

### When the state has not published its own 2026 number

Arizona's `subtraction` object carries `tax_year_of_amounts: 2025`. That is not an oversight.
A.R.S. 43-1041 sets the standard deduction at $15,750 / $31,500 / $23,625 and has ADOR index
it like the federal basic standard deduction under IRC 63 — but as of December 2026 the 2026
figures were still unpublished, and ADOR's own 2026 Form 140ES worksheet tells filers to enter
their **2025** standard deduction on line 15. Where a state tells you to use last year's
number, this dataset uses last year's number and says so, rather than inventing an indexed one.

### The section 199A change nobody has updated yet

Almost every page explaining the qualified business income deduction still says the same
thing: "20% of your business profit." For tax year 2026 that sentence is incomplete in both
directions, and `federal-tax-2026.json` records why.

OBBBA section 70105 amended IRC 199A(i) for tax years beginning after 31 December 2025:

- the deduction is **at least $400**, and
- you need **at least $1,000 of qualified business income** to get anything at all.

Both amounts are inflation-adjusted for tax years beginning after 2026. For a driver who
cleared $900 of profit after mileage, the deduction went from "20% of $900" to zero. For a
driver with a small profit and little taxable income, the $400 floor is larger than the
20% figure. Neither case is exotic — part-time delivery with a lot of miles lands there
routinely. Source: [Rev. Proc. 2025-32](https://www.irs.gov/pub/irs-drop/rp-25-32.pdf),
section 2.12.

The validator refuses to accept any other pair of numbers for 2026 without a source, because
this is the field most likely to be "fixed" back to the old rule by someone working from memory.

### The benchmark CSV, and why a generated file lives in a data repo

`benchmarks-2026.csv` is output, not input: every row is computed from
`federal-tax-2026.json` and `mileage-rates.json`. It is published anyway because the useful
thing about tax arithmetic is rarely one number — it is the shape. Reading down a column
shows what another 10,000 miles does to the same income; reading across a row shows that the
filing-status gap is smaller than people expect, because self-employment tax does not care
about filing status.

Columns: `gross_income`, `annual_miles`, `filing_status`, `mileage_deduction`,
`other_expenses`, `net_profit`, `se_tax`, `qbi_deduction`, `taxable_income`,
`federal_income_tax`, `total_federal_tax`, `effective_rate_on_gross_pct`,
`effective_rate_on_net_pct`, `quarterly_payment`.

Assumptions, stated once: Schedule C sole proprietor, no other income, standard mileage
method, half the miles in each 2026 rate period, **zero other expenses** (so the grid
isolates the effect of miles), no credits, no state tax. `other_expenses` is a real column
rather than a hidden constant precisely so it is obvious that it is zero.

`scripts/validate.py` recomputes all 192 rows and fails if any cell drifts by more than a
cent from the published inputs. A generated file that nobody checks is how stale numbers
spread; this one cannot go stale quietly.

The same tables, with the method written out in English, Spanish and Russian:
<https://gigwriteoffs.com/benchmarks/>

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

### 2027 is 76.5 cents, and it is one rate for the whole year

The IRS announced it on **28 December 2026** (IR-2026-155, Notice 2027-2): **76.5 cents**
per business mile for all of 2027, up half a cent from the 76 cents that applied from July
2026. Medical and military-moving went the other way, **down one cent to 22.5**; charity
stayed at 14, because that one is fixed by statute (section 170(i)) rather than by the
annual cost study, which is why it has not moved since 2011.

Two traps worth knowing if you are consuming this file during filing season:

1. **76.5 does not belong on a 2026 return.** The return due 15 April 2027 is tax year
   2026, and 2026 needs both of its periods: 72.5 through June, 76 from July.
2. **The IRS rate table lagged its own notice.** On 1 January 2027 the table at
   `irs.gov/tax-professionals/standard-mileage-rates` still ended with the
   2026-07-01/2026-12-31 period — four days after the notice was published, and with the
   page stamped "Page Last Reviewed or Updated: 28-Jul-2026". `scripts/check_irs.py`
   scrapes that table, so it cannot be the only source you watch. The notice wins.

### The depreciation inside the rate (`basis_reduction`)

Section 4 of Notice 2027-2 sets the part of the business rate treated as depreciation:
**36 cents per mile for 2027** (35 for 2026, 33 for 2025, 30 for 2024, 28 for 2023). It is
now a top-level `basis_reduction` object in the file.

This is the number that almost never appears in mileage articles, and it is the one that
bites later: every business mile deducted at the standard rate cuts the vehicle's tax
basis by that amount. Thirty thousand business miles in 2027 is a **$10,800** cut to basis,
so a car sold or traded above its reduced basis produces taxable gain. A tool that shows a
mileage deduction without ever mentioning basis is telling half the story.

The validator refuses a depreciation figure larger than the business rate for the same
year — the component cannot exceed the whole — and refuses a year that has no rate on file.
The 2027 entry also carries `favr_max_standard_automobile_cost_usd` (**$62,200**), the
FAVR cap from section 5 of the same notice, for anyone reimbursing rather than deducting.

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

python examples/federal_tax.py 45000 24000 --other 1500  # a whole federal year
python examples/state_tax.py NJ 25680                  # state tax on a profit figure
python examples/mileage_deduction.py 2026-03-14 4200   # a single date
python examples/mileage_deduction.py 2025 18000        # a whole, unsplit year
python scripts/validate.py                             # check every dataset
python scripts/check_irs.py                            # compare against live irs.gov
```

`check_irs.py` exits non-zero when the IRS has a rate this repo does not. It runs weekly
in CI, so the dataset announces its own staleness instead of rotting quietly.

---

## Not writing code? Embed the calculator instead

Most people who land here want one thing: the mileage number, correct for 2026, on a page
their readers already visit. You do not need this repo for that — the same calculation is
published as an embeddable widget:

```html
<iframe src="https://gigwriteoffs.com/embed/mileage-calculator/" title="2026 IRS mileage deduction calculator" width="100%" height="690" style="border:1px solid #e5e7eb;border-radius:12px;max-width:640px" loading="lazy"></iframe>
<p>Calculator by <a href="https://gigwriteoffs.com/mileage-calculator/">GigWriteOffs</a> — 2026 IRS mileage rates (72.5¢ Jan–Jun, 76¢ Jul–Dec).</p>
```

Free for any site including commercial ones, no API key and no sign-up. It sets no cookies,
loads no analytics and no third-party scripts, and makes no network request after the page
itself — the arithmetic runs in the visitor's browser, so nothing a reader types reaches us
or you. When the IRS changes a rate we change the widget and your page follows, which is the
whole point of embedding instead of typing a rate into an article.

Also available in Spanish (`/es/embed/mileage-calculator/`) and Russian
(`/ru/embed/mileage-calculator/`). Measured heights, an optional auto-resize snippet and the
terms of use: [gigwriteoffs.com/widget/](https://gigwriteoffs.com/widget/).

---

## Keeping it honest

- **Every rate links to its IRS source.** If you do not trust an entry, click through.
- **State entries link to the state revenue agency**, not to secondary reporting, and each
  one was read from the primary source rather than copied from a summary.
- **`last_verified` is a real date**, not a build timestamp.
- **A missing number is recorded as missing.** `mileage-rates.json` carries a `next_year`
  block saying, with the date we checked, what is not published yet. On 2027-01-01 that
  became 2028: the 2027 rate landed on 2026-12-28 and is now in `rates`. Guessing a rate
  from the trend would be wrong in both directions: 2026 alone had two rates.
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
3. A state not yet in `state-estimated-tax.json`, sourced from that state's revenue agency

Run `python scripts/validate.py` before opening a pull request. CI runs it too.

## Licence

MIT for the scripts. The underlying rates and thresholds are facts published by the IRS
and are not subject to copyright; the compilation is released for unrestricted use.

Maintained alongside [GigWriteOffs](https://gigwriteoffs.com), a tax write-off calculator
for Uber, Lyft, DoorDash, Instacart and Amazon Flex drivers.
