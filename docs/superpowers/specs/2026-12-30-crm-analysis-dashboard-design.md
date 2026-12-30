# CRM analysis, dashboard and personal features: design

Parts 2 to 4 of the CRM requirements. Part 1 (`2026-12-30-crm-foundation-design.md`) gives linked records and KPIs.
The user asked for all of it to be built without a stop for approval at each part. Earlier decisions still hold: one offline HTML file, no live notifications, `Missed` for empty values.

## 1. Structure

| File | Responsibility |
|---|---|
| `scripts/crm/scope.py` | What each record can be filtered by (source, owner, plan ...), directly or through its links. Subsets of a model |
| `scripts/crm/analysis.py` | Trends, causes, forecasts and actions. Returns data, draws nothing |
| `scripts/crm/insights.py` | Ranks the results of the four analyses. Not a fifth analysis |
| `scripts/crm/compare.py` | Comparison on request only |
| `scripts/crm/history.py` | Saves and reads earlier results |
| `scripts/crm/dashboard.py` | Packs the results into one file |
| `assets/crm_core.js` | Filters, KPIs and series in the browser. No page code, so it can be tested alone |
| `assets/crm_ui.js`, `assets/crm.html` | Pages, charts, builder, layouts, exports |

## 2. The four analyses

- **Descriptive:** monthly series (weekly for short data) of leads, customers, completed activities, quotations, confirmed sales and actual revenue per currency. Only complete periods count. A series ends at the report date or the newest record in the data, whichever is earlier, so an old export does not end in false zeros. A period with sales but no usable amount is `Missed`, not 0.
- **Diagnostic:** (a) where a change came from, as exact parts of the change by source, owner, type, product or plan; (b) rate differences between groups, each group against the rest, Fisher's exact test with Holm correction, groups of at least 10; (c) stated reasons for lost deals; (d) deal size of won and lost deals (Mann-Whitney). (a) and (c) are facts. (b) and (d) are possible explanations and say so.
- **Predictive:** the existing forecasting methods, chosen by past error, with an 80% range. Needs 8 complete periods, otherwise the reason is shown.
- **Prescriptive:** rules that fire only on a finding. Every action cites it and lists the records to act on. No invented effect sizes.
- `--sections` limits the output. The goals chosen in the plan decide which analyses run. Links and KPIs always use all tables.

## 3. Insights

Each has: kind (finding, problem, trend, unusual, cause, opportunity, prediction, recommendation), section, text, why it matters, evidence, status (**fact**, **possible explanation**, **forecast**, **suggestion**), limits and records. Ranked by size and certainty. The Overview shows the top three from different sections. An interpretation written by Claude in `insights.json` is shown above them once it passes `check`.

Insights describe all records. They do not change with the filters, and the page says so.

## 4. Filters

Date range, CRM section, customer type, lead source, lead status, employee, opportunity status, subscription plan.

- A filter applies to a record through its own field or its links: a sale has the lead source of its customer's lead.
- A section that has no way to know a value is not filtered by it, and the page says which ones.
- A record in a filtered section with no value belongs to `Missed`.
- Dates use the main date of the section. Records without one are left out while a date filter is on, and counted.
- Filters live in the page address, so they stay when moving between pages and records.

## 5. The same figures twice

KPIs are calculated in Python (report) and in the browser (filters). When the dashboard opens it recalculates every unfiltered KPI and compares it with Python's. A difference shows a warning that names the KPI. Tests also compare filtered figures.

## 6. Pages

Overview, Leads, Opportunities, Customers, Activities, Sales, AI Insights. Beside them: Records, Compare, Report builder, Data quality, History. A page without data says what is missing.

Every KPI and chart opens its records. A record opens its details and its linked records. Filters stay.

## 7. Personal features

- **Layouts:** hide, show and move cards, choose KPIs, several named layouts.
- **Report builder:** section, columns, KPIs, chart, dates, filters, preview, save, reopen.
- **Storage:** the browser, with a backup file to move it. If the browser blocks storage, the page says so.
- **History:** each `crm` run saves its KPIs and insights in `RUN/crm/history/`. `--history FOLDER` uses a folder shared by several runs. No record details are saved.
- **Export:** charts as PNG or SVG, tables and reports as CSV or Excel, any page as PDF through printing. `pa.py export` still makes the complete PDF and Excel files.

## 8. Privacy

The dashboard holds names and record values, because it shows records. Emails, phones, addresses and notes are left out unless the user asks with `--contacts`. The command says what the file holds. `crm.html`, the report, still holds none.

## 9. Small additions to part 1

Fields `reason` (lost reason), `tax`; a `usage` section (user activity log) with time per feature.

## 10. Not possible in an offline file

Live notifications and a chat inside the page. Reminders are lists of overdue and upcoming items. Questions about the data are answered by Claude in the session.
