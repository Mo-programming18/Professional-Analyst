# CRM data

Read this when `profile` prints `CRM` lines, or when the user talks about leads, deals, customers, follow-ups, quotations or subscriptions.

## Steps
1. `PA profile` prints the recognised sections and columns. Show the user the clear matches in one short list.
2. Ask about each CRM `ASK` line, together with your other questions. Never answer one yourself. Use the `--set` shown beside it.
3. `PA plan`, get approval, then `PA run RUN --approved` as usual.
4. `PA crm RUN` links the tables, calculates the figures, runs the four analyses, ranks the insights and prints the findings. It may ask about links, statuses or the report date. Set the answers with `plan`, then `run` and `crm` again.
5. Read `RUN/crm/findings.md`, write `RUN/crm/insights.json` in the format of `references/team.md`, then `check` and `report`. Interpret the ranked insights; do not repeat the figure list.
6. `report` also builds `reports/crm-dashboard.html`. Link it first when you present the result.

Questions worth asking, only when the request does not answer them: which sections, which of the four analyses, quick or detailed, and the days after which a customer counts as idle or lost.

## Options of `PA crm`

| Option | Meaning |
|---|---|
| `--sections leads,sales` | Analyse only these sections. Links still use all tables |
| `--compare employee` | Compare groups, only when the user asks. Also `source`, `product`, `plan`, `type`, `month`, `year`; pick groups with `"source=Web,Fair"`. Repeat for more |
| `--history FOLDER` | Keep results in this folder and show earlier ones. Offer it when the user analyses the same CRM regularly. Without it the history stays in the run folder |

The four analyses follow the goals of the plan: trends (descriptive), what a change came from and which groups differ (diagnostic), forecasts (predictive, at least 8 complete periods), actions with their records (prescriptive).

Linking CRM tables is not a dataset comparison, so it needs no comparison request.

## Settings (`--set DATASET.crm...=value`)

| Setting | Meaning |
|---|---|
| `crm.section=leads` | Section of the table. A flat table may hold several: `leads,opportunities`. `none` leaves it out |
| `crm.field.COLUMN=owner` | Meaning of a column, or `none`. Use `leads.status` when a flat table has two of them |
| `crm.status.COLUMN=Parked>open;Dead>lost` | Meaning of status words |
| `crm.currency=JOD` | Currency of amounts that do not say |
| `crm.link.COLUMN=customers.email` | Approve a link by email, phone or name |
| `crm.group=main` | Tables of one CRM. Needed when two tables hold the same section |
| `crm.sales=confirmed` | All sales are confirmed, though there is no status column |
| `crm.totals=add` | Totals on product rows are line totals. `repeat` says they are not |
| `crm.probability=percent` | 0 to 100. `fraction` means 0 to 1 |
| `*.crm.date=2026-12-30` | Report date. Today if not set |
| `*.crm.idle_days=60`, `*.crm.lost_days=180` | Days without a sale or activity |

Sections: leads, opportunities, customers, activities, quotations, sales, subscriptions, support, usage (log of features and time). Fields and status words are in `scripts/crm/schema.py`.

## Reading the results
- **Missed** is an empty source value. **Not calculable** is a figure that lacks data; give its reason. **-** means it does not apply.
- Actual revenue comes only from confirmed sales. Expected revenue is amount x probability of open deals. Never add them or present one as the other.
- Total sales is a number of sales, not money.
- Currencies are never added or converted. Quote each one.
- Say how many records were left out, and why, next to the figure.
- "Based on few records" means under 30. Treat the rate as a hint.
- Retention and customer growth need dates showing when customers left. Do not estimate them.
- Possible duplicates and conflicts are for the user to decide. Nothing is merged.
- Every insight has a status. Keep it: "Fact from the data", "Possible explanation, not proven", "Forecast, not guaranteed". A group that differs is not a cause.
- A rate is not compared by a value known for under 90% of the records. Customer type, for example, often exists only for won deals, which would make every win rate 100%. Say this instead of working around it.

## The CRM dashboard
One offline file with eight main pages, each divided into named parts:

| Page | Parts |
|---|---|
| Overview Dashboard | Key figures, top insights, revenue and sales trends, overall performance |
| Lead Analytics | Key figures, sources and qualification, conversion and performance, growth and forecast, follow-ups |
| Opportunity Analytics | Key figures, pipeline and expected revenue, won and lost deals, deal performance, overdue deals |
| Customer Analytics | Key figures, growth and forecast, segments, retention and behaviour, subscriptions, support |
| Activities Analytics | Key figures, status and trends, follow-ups and reminders, employee performance, use of features |
| Sales Analytics | Key figures, revenue trends and forecast, products and customers, quotations |
| Statistics & Rankings | See below |
| AI Insights | Findings, problems, trends, unusual changes, causes, opportunities, predictions, recommendations |

Below them, under Tools: Records, Compare, Report builder, Data quality, History.
- A part appears only when the data have something for it. "On this page" jumps to a part.
- Lead to Sales pages link to their own insights: causes, predictions and recommendations are read there.
- When you add a card, put it in a part of `PAGES` in `assets/crm_ui.js`. Cards keep their ID, because saved layouts use it; `scripts/selftest_crm.py` fails if one disappears.
- Filters apply to all pages and stay when the user moves on. The page says which sections a filter cannot reach. Insights, forecasts and data quality always cover all records.
- Every figure and most charts open their records; a record opens its details and linked records.
- Customize hides and shows cards, moves them within their part and saves layouts. The report builder saves reports. Both live in that browser only; Customize has a backup file to move them.
- Charts are saved as PNG or SVG, tables as CSV or Excel, pages as PDF by printing. `PA export` also makes `crm-dashboard.pdf`.
- Reminders are lists of overdue and coming items on the report date. An offline file cannot send notifications or answer questions. Say so if asked, and answer questions about the data yourself from the findings.
- On opening, the page recalculates every figure and the saved rankings, and warns if one differs from the report. If the user sees that warning, treat it as a fault to fix.

### Statistics & Rankings
The page offers only what the data support. `scripts/crm/rankings.py` builds the list from the KPIs that could be calculated, the number columns, the columns that can group records, and the dates. Nothing has to be set.

| Part | Shows |
|---|---|
| Top and bottom rankings | Groups by any measure: employee, lead source, product, customer, plan, type and other text columns whose values repeat |
| Highest and lowest values | Single records by any amount or number, with average and median |
| Performance comparison | Chosen groups against the average, all records, the highest group or one group, and a scorecard of several figures with ranks |
| Rankings over time | Highest and lowest weeks, months, quarters or years, how places changed between the last two, and the highest groups per period |

Controls: measure, group, fewest records per group, how many to show, highest or lowest, period, and sorting by any column. The shared filters apply. A bar or name opens its records.

Rules to keep when quoting a ranking:
- `Missed` is never ranked as a group, and a group without a result is named, not shown as 0. The page says how many records were left out.
- Currencies are ranked apart. Sales count only when confirmed.
- Highest is not always best: a high loss rate or many overdue activities are bad. Say which it is.
- Equal values share a rank. `*` marks a rate or average from under 30 records; its place may be chance.
- Rates are not ranked by a group known for under 90% of the records, nor by the status that defines them.
- Only complete periods are ranked. Newer leads, deals and quotations have had less time to convert or close.
- A place in a ranking is not a test and not a cause. For that, use the group differences of the diagnostic analysis.

The report has the same results as a Rankings table and `crm_rankings` findings for the main measures. Not possible: ranking by a stage at an earlier date or by time spent in a stage, because exports hold only the current status; and ranking by a target or quota, because no such column is recognised.

`RUN/crm/` holds names, emails and phones. Say so before the user shares the folder. `reports/crm.html` leaves out emails, phones and addresses. `reports/crm-dashboard.html` holds names and record values, but leaves out emails, phones, addresses and notes unless the user asks for them: `PA report RUN --contacts`.
