# CRM foundation: design (part 1 of 4)

Date: 2026-12-30. Status: design approved in conversation, waiting for review of this document.

## 1. Goal

Teach professional-analyst to recognise CRM data, link its records, check its quality and calculate CRM KPIs that can each be traced to source records. Results are saved as data, so later parts never recalculate them.

### The four parts

| Part | Content |
|---|---|
| **1. Foundation (this document)** | Sections, links, the `Missed` rule, data quality, KPIs, a CRM report |
| 2. Analysis | Descriptive, diagnostic, predictive and prescriptive analysis per section; AI Insights; comparisons |
| 3. Dashboard | One offline HTML file with seven pages, shared filters and drill-down to records |
| 4. Personal features | Report builder, saved layouts, history, chart image export |

Each part has its own spec and plan. Requirements belonging to parts 2 to 4 are out of scope here.

### Decisions already made

- The dashboard stays one offline HTML file. Follow-ups appear as lists; there are no live notifications.
- CRM data may arrive as separate tables or one flat table. Only unclear columns are asked about.
- The CRM code is a module inside professional-analyst, separate from the generic engine.

## 2. Structure

| File | Responsibility | Depends on |
|---|---|---|
| `scripts/crm/schema.py` | Sections, fields, column-name synonyms, standard statuses. Data only | nothing |
| `scripts/crm/detect.py` | Profiles in, proposed mapping and questions out | schema |
| `scripts/crm/link.py` | Mapped tables in, links and match counts out | schema |
| `scripts/crm/kpis.py` | KPI registry: formula, required fields, calculation | schema |
| `scripts/crm/quality.py` | CRM checks and possible duplicates | schema |
| `scripts/crm/build.py` | Loads data, runs the steps in order, writes results | all of the above, pacore |
| `references/crm.md` | Instructions Claude reads only for CRM data | |

Small changes to existing files:

- `pa.py`: the `crm` command, CRM settings, and `crm` added to the reserved dataset names.
- `cleaner.py`: save the original row position of every kept row (it is currently lost when the index is reset).
- `report.py`: include the CRM page, in the way the comparison page is included today.
- `SKILL.md`: a short CRM section pointing to `references/crm.md`, and CRM words in the description.
- `selftest.py`: the tests in section 11.
- Files that display missing values: see section 7.

## 3. Flow

1. `profile` works as today, and also prints a proposed CRM mapping if CRM sections are found.
2. Claude shows the clear matches and asks about the unclear ones, together with its usual questions.
3. `plan` stores the answers. They persist like other settings, and any change needs approval again.
4. `run` cleans and analyses each dataset in parallel, unchanged.
5. `crm RUN` maps, links, checks and calculates across the cleaned datasets.
6. `check` and `report` cover the CRM results too.

Linking CRM tables is not a dataset comparison, so it does not need a comparison request. Linked tables must be in the same run. If the run holds exports from two different CRMs, the user says which tables belong together; the default is to ask, not to mix them.

### Settings

| Setting | Meaning |
|---|---|
| `DATASET.crm.section=leads` | Set the section. Several are allowed for a flat table: `leads,opportunities`. `none` leaves it out |
| `DATASET.crm.field.COLUMN=owner` | Set a column's meaning, or `none` |
| `DATASET.crm.status.COLUMN=Closed Won>won;Dead>lost` | Map status words |
| `DATASET.crm.currency=JOD` | Currency of amounts that carry none, as stated by the user |
| `DATASET.crm.link.COLUMN=customers.email` | Approve a link that is not automatic |
| `DATASET.crm.group=NAME` | Say which tables belong together |
| `*.crm.date=2026-12-30` | Report date |
| `*.crm.idle_days`, `*.crm.lost_days` | Days without activity, as stated by the user |

## 4. Recognition

**Sections:** leads, opportunities, customers, activities, quotations, sales, subscriptions, support requests.

**Fields:** those listed in the requirements for each section, plus an ID and a creation date where the source has them. Synonyms live in `schema.py` as plain data, so another CRM's wording or another language can be added without touching logic.

**Evidence** is the column name, then the values (for example dates, emails or known status words). Each column gets one of three results:

- **Clear:** the name matches a synonym and the values fit. Used, and listed for the user.
- **Unclear:** the name or the values fit but not both, or two columns compete for one field. Becomes a question.
- **Unknown:** kept in the data, listed, and not used in KPIs.

Two or more clear fields plus one that is specific to the section are needed to propose a section. "Name" and "Email" alone are not enough to choose between leads and customers.

**Standard statuses**

| Section | Statuses |
|---|---|
| Leads | new, working, qualified, unqualified, converted |
| Opportunities | open, won, lost |
| Activities | pending, completed, cancelled |
| Quotations | pending, accepted, rejected, expired, cancelled |
| Sales | draft, confirmed, cancelled |
| Customers | active, idle, lost |
| Subscriptions | active, ended, paused |
| Support requests | open, resolved |

Original words are always kept beside the standard one, so stage reports use the user's own stage names. Unmapped words are asked about; until answered, those records count in totals but not in KPIs that need the status, and the number left out is shown.

**Flat tables.** One row may feed several sections if its columns support each. A customer record is created only from a customer ID, a converted or customer status, or a confirmed sale. Rows with the same section ID are one record. If their fields disagree, the record is reported as a conflict: it still counts as one record, but the disputed field is treated as unresolved and left out of KPIs that need it. Nothing is resolved by choice.

**Line items.** Quotation and sales files often have one row per product. Rows that share a document number but differ in product, quantity or rate are lines of one document, not a conflict. A grand total repeated on every line counts once. If the totals differ between lines, the user is asked whether they are line totals to be added.

## 5. Original values

The generic loader reads some IDs and phones as numbers and removes currency symbols. For ID, phone and amount columns, the module therefore reads the source again as unconverted values, matched by the saved row position. Three rules follow:

- IDs are compared as text after trimming outer spaces. `00123` and `123` differ. Excel cells holding whole numbers become text without a decimal part.
- An amount's currency comes from a currency column, then a symbol or code in the value, then the `crm.currency` setting. Otherwise it is `Missed`.
- The symbol `$` and similar shared symbols count as unclear if the file gives no other hint, and lead to a question.

The source's file hash is checked first. If the file changed since profiling, the command stops and says so.

## 6. Linking

A link is **automatic** only if all of these hold:

1. The column's name points to the target section (for example `lead_id` in opportunities).
2. The IDs on the target side are unique.
3. At least half of the filled values match.

If the name does not point to a section, a link is only suggested, and never when both sides are running numbers that could match by chance (`counter()` in `compare.py` already detects this).

- Email or phone matches are suggested and used only once approved.
- Names never link by themselves. With the user's approval a name may link, but only where it is unique on both sides; the rest stay unlinked.
- One lead or customer may have many opportunities, and one opportunity many quotations and sales.
- A value matching more than one target stays unlinked and is counted as ambiguous.

Each link reports matched, unmatched, ambiguous and empty counts. Unmatched records stay in every total they belong to.

## 7. The `Missed` rule

- An empty source value displays as exactly `Missed` in reports, tables, exports and the dashboard, for all datasets and not only CRM.
- `Missed` is a display label. Saved data keeps a true empty value, so it can never be mistaken for text or counted as a number.
- `Missed` is never used for a KPI that cannot be calculated. That shows `Not calculable` and the reason. Values that simply do not apply, such as the change for the first period, show `-`.
- If the source really contains the word "Missed", for example a missed call, it displays as `Missed (status in data)` so the two cannot be confused.
- In the dashboard trend, a period with records whose amounts are all missing becomes a gap. A period with no records keeps 0 for totals, because nothing was recorded.
- Zero stays 0. Filling in values stays available only on request (`missing=median`), and its results are labelled as filled in.

Files affected: `descriptive.py`, `diagnostic.py`, `modeler.py`, `prescriptive.py`, `dashboard.py`, `pacore.py`, `export.py`, `report.html` and `dashboard.html`.

## 8. KPIs

Each KPI result holds: name, section, value, unit or currency, formula in words, period, numerator and denominator, the IDs of records used, the number left out with reasons, and a state: `calculated`, `calculated_with_gaps` or `not_calculable`. All KPIs are labelled as calculated, to keep them apart from source values.

Unless a period is named, KPIs cover all records. "New" and growth KPIs use the last complete month, quarter or year, chosen from the length of the history. "Records with a known status" always excludes unmapped and empty statuses.

| KPI | Definition |
|---|---|
| Total leads, opportunities, customers, activities, quotations | Distinct records by ID, or rows if there is no ID (stated) |
| New leads, new customers | Records created, or customer since, in the period |
| Lead conversion rate | Leads that are converted, linked to a customer, or linked to a won opportunity / all leads created in the period |
| Lead to opportunity rate | Leads linked to at least one opportunity / all leads created in the period. Needs the link |
| Lead qualification rate | Qualified and converted / leads with a known status |
| Leads by source, by status; customer segments | Counts and shares, with `Missed` as its own group |
| Win rate, loss rate | Won, or lost / (won + lost) |
| Expected revenue | Sum of amount x probability over open opportunities having both |
| Average deal value | Amount of won opportunities / won opportunities with an amount |
| Lead growth rate | (New leads in the period - previous period) / previous period |
| Customer growth rate | (Customers at end - customers at start) / customers at start |
| Customer acquisition rate | New customers in the period / customers at start |
| Customer retention rate | Customers active at start and still active at end / active at start |
| Completed, pending, overdue activities | Overdue: due before the report date, neither completed nor cancelled. Overdue is a subset of pending |
| Follow-up completion rate | Completed / activities due by the report date, without cancelled ones |
| Average resolution time | Mean time from opening to resolution, for resolved support requests with both dates; also shown for activities that have a creation and completion date |
| Accepted, rejected quotations; acceptance rate | Accepted / (accepted + rejected) |
| Total sales | Number of confirmed sales |
| Actual revenue | Sum of the grand total of confirmed sales |
| Average sales value | Actual revenue / confirmed sales with an amount |
| Sales growth rate | (Actual revenue in the period - previous period) / previous period |
| Subscriptions by plan, status and price | Counts, and average actual price per plan |

Rules:

- **Currency.** Amounts in different currencies are never added. Each money KPI is given per currency, and nothing is converted.
- **Actual and expected revenue** are never added or shown as one figure. Won opportunities without a sale are not actual revenue.
- **Sales without a status column** count as confirmed only if the user says so.
- **Grand total** is used as given, so revenue includes tax if the source total does; the report says so. If it is missing it is not rebuilt from quantity and rate.
- **Probability** may be 0 to 1 or 0 to 100. The whole column decides the scale. If every value is 0 or 1, the user is asked.
- **Growth** needs a complete earlier period above zero. The unfinished current period is never compared.
- **Customer growth** needs end dates to subtract lost customers. Without them, only new customers and the acquisition rate are given, and growth is not calculable.
- **Retention** needs dated history, such as subscription start and end dates. Today's status alone is not enough.
- **Idle and lost** come from the status column. Without one, the user is asked for the number of days; if there is no answer, they are not calculable.
- **Small samples.** A rate with a denominator under 30 is marked as based on few records.

**Report date.** The default is today, and it is always shown. If the newest activity, sale or creation date is more than 30 days earlier, the data may be an old export, so the user is asked.

## 9. Data quality

Checks per section, each with count, share, affected record IDs and affected KPIs:

- Missing values, and completeness: filled values / expected values in recognised fields. Fields that need not apply yet, such as the completion date of an open activity, are not expected.
- Exact duplicates, and possible duplicates sharing an email, phone or name. Possible ones are listed and never merged.
- Invalid emails: no single `@` or no domain. Invalid phones: fewer than 7 or more than 15 digits after removing separators. The report says that this checks the form, not whether the address or number works.
- Mixed formats, wrong types and outliers, from the existing cleaner and profile.
- Contradictions: probability outside its scale, closing or completion before creation, end before start, won with no amount, negative totals, valid-until before the quotation date.

Source files are never changed. The existing cleaning log is part of the CRM report. If the user chose cleaning that caps or removes values, the affected KPIs say so.

## 10. Results, report and errors

```
RUN/crm/mapping.json      sections, columns, statuses, questions
RUN/crm/records/*.pkl     one table per section: standard fields, original values, source row
RUN/crm/links.json        links and match counts
RUN/crm/kpis.json         KPI results
RUN/crm/results/crm.json  findings, tables and charts in the shape the report already reads
RUN/crm/findings.md       numbered findings for Claude
RUN/crm/insights.json     written by Claude, checked like any other
RUN/reports/crm.html, crm.md
```

The report shows, in order: verdict, summary, recognised sections, KPIs with formulas, data quality, link results, and limitations. It leaves out emails, phones and addresses; problem records are identified by ID only. `RUN/crm/` does hold customer details, so Claude warns the user before that folder is shared.

**Errors**

- One section failing does not stop the others. The report names what failed and the verdict becomes "Needs revision".
- Open questions about a mapping make only the affected KPIs not calculable, and appear as caveats.
- Before writing, section totals are reconciled with the cleaned data: record counts, and amounts per currency including those with a `Missed` currency, with repeated document totals counted once and unresolved amounts listed. A mismatch gives "Needs revision".
- If no CRM section is found, `crm` says so and points to the mapping settings.
- Text inside the data is never treated as instructions.

## 11. Testing

`selftest.py` creates small made-up files whose right answers are written in the test:

1. **Separate tables:** eight sections with IDs; every KPI in section 8 equals its hand-worked value.
2. **Flat table:** the correct sections come out, and leads do not become customers without evidence.
3. **Links:** leading-zero IDs, duplicate target IDs, running numbers matching by chance, two people with the same name, one lead with several opportunities.
   Also one quotation spread over several product rows, whose total counts once.
4. **Missing values:** empty next to real 0, the word "Missed" as a real status, and a trend gap.
5. **Currencies:** mixed symbols and an unknown currency; no total mixes them.
6. **Not calculable:** each reason in section 8 appears instead of a number.
7. **Quality:** each check finds its planted problem and nothing in a clean file.
8. **Privacy:** no email, phone or address appears in `crm.html` or `crm.md`.
9. **Failure:** a section forced to fail leaves the others intact.
10. **No CRM data:** existing tests still pass, apart from expected `Missed` label changes.

## 12. Done when

- All tests pass.
- A separate-table and a flat-table example each go from `profile` to a finished CRM report using only the documented commands.
- The report has been opened and looked at in a browser.
- `SKILL.md`, `references/crm.md` and `references/commands.md` describe the new behaviour.
