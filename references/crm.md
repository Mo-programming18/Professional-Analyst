# CRM data

Read this when `profile` prints `CRM` lines, or when the user talks about leads, deals, customers, follow-ups, quotations or subscriptions.

## Steps
1. `PA profile` prints the recognised sections and columns. Show the user the clear matches in one short list.
2. Ask about each CRM `ASK` line, together with your other questions. Never answer one yourself. Use the `--set` shown beside it.
3. `PA plan`, get approval, then `PA run RUN --approved` as usual.
4. `PA crm RUN` links the tables, calculates the figures and prints the findings. It may ask about links, statuses or the report date. Set the answers with `plan`, then `run` and `crm` again.
5. Write `RUN/crm/insights.json` in the format of `references/team.md`, then `check` and `report`.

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

Sections: leads, opportunities, customers, activities, quotations, sales, subscriptions, support. Fields and status words are in `scripts/crm/schema.py`.

## Reading the results
- **Missed** is an empty source value. **Not calculable** is a figure that lacks data; give its reason. **-** means it does not apply.
- Actual revenue comes only from confirmed sales. Expected revenue is amount x probability of open deals. Never add them or present one as the other.
- Total sales is a number of sales, not money.
- Currencies are never added or converted. Quote each one.
- Say how many records were left out, and why, next to the figure.
- "Based on few records" means under 30. Treat the rate as a hint.
- Retention and customer growth need dates showing when customers left. Do not estimate them.
- Possible duplicates and conflicts are for the user to decide. Nothing is merged.

`RUN/crm/` holds names, emails and phones. Say so before the user shares the folder. `reports/crm.html` leaves out emails, phones and addresses.
