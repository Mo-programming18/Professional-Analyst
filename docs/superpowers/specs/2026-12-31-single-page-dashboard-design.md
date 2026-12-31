# Single-page analysis dashboard: design

Date: 2026-12-31. Status: design approved, spec awaiting review.

## Goal

Replace the general dashboard with one professional page per dataset that shows every analysis result at once: overview, the four types of analysis, rankings, data quality, insights and export. The page adapts to the data and says plainly when an analysis cannot be done.

**Out of scope:** the CRM dashboard. It keeps its eight pages and moves to this layout in a second project. Its files must still build and pass their tests unchanged.

## Decisions

1. Extend the existing engine, template and SVG chart code. No framework or chart library. The page stays one offline HTML file.
2. One complete page per dataset, with no tabs.
3. All four analysis types are attempted by default.
4. Names and IDs of ranked records are left out unless `--ids` is given.

## Files produced

| Run | Files in `reports/` |
|---|---|
| One dataset | `dashboard.html`, the full page |
| Several datasets | `<name>-dashboard.html` for each, and `dashboard.html`, which links them with verdict and KPIs and holds the comparison if one was run |

`report` deletes older dashboard files before building. Links in the reports lead to the right dashboard. `export` prints every dashboard to PDF. A dataset whose dashboard fails is named with its reason and never stops the report.

## Layout

- **Sidebar:** fixed, with the dataset name, an anchor link per section and links to other datasets' pages. The current section is highlighted while scrolling. Below 900 px it becomes a horizontally scrolling link bar at the top.
- **Main column:** a filter bar, then the sections in the order below. Two chart columns on wide screens, one on narrow ones.
- **Nothing hidden:** no tabs, `<details>` elements or "show more" buttons. The verdict's reasons and the statistics tables are always open. "Show as table" under each chart is replaced by a visible line of key statistics, a data download, and a table for screen readers only.
- **Long tables:** more than 25 rows scroll inside a fixed height with a sticky header and a visible row count. A table cut for file size says how many rows it leaves out.
- **Style:** the report's existing colors, type and light and dark themes. No gradients, decoration or animation.
- **Print:** all sections, without the sidebar and controls.

## Filters

Date range, breakdowns and measure, as today. They update the KPIs, descriptive charts, group comparisons and category ranking. Everything else carries an **All rows** label, because it is calculated by the engine and cannot be recalculated in the page: statistics tables, correlations, drivers, forecasts, models, scenarios, record ranking, quality and insights.

## Sections

### 1. Overview
Dataset name, file, analysis date, question and verdict; rows and columns; count of columns by type; missing values; duplicate rows; quality score; KPIs; summary. The summary is the written one from `insights.json`, or else up to five strong findings labelled automatic.

### 2. Descriptive: what happened?
- Table per numeric column: rows, total where adding makes sense, mean, median, mode, minimum, maximum, standard deviation. Mode reads "none" when no value repeats, and lists up to three when tied.
- Frequency table per breakdown: count and share.
- Line chart by period, bars per breakdown, histogram, box plot.
- Pie only for a measure that adds up, with 2 to 6 non-negative groups forming the whole. It replaces the bar chart of that breakdown.

### 3. Diagnostic: why did it happen?
- Findings on changes, drivers and anomalies, with the note that association is not cause.
- Correlation heat map (three or more measures), scatter plot, group comparison, driver strength, and where the latest change came from.

### 4. Predictive: what might happen?
- Forecast with its range, method, typical error and gain over repeating the last value.
- Past forecasts against what happened, from the engine's tests on held-back history.
- Model result on held-back rows. For a numeric target: actual against predicted, and the distribution of prediction errors. For a yes/no target: the actual rate per tenth of predicted probability, and the distribution of predicted probabilities.
- Regression plot: a fitted line on the scatter of the target against its strongest numeric driver, with R² and row count, when that link passed the driver test.
- A forecast or model that did no better than its baseline is labelled so, and is not used for recommendations.

### 5. Prescriptive: what should we do?
- Candidate actions with evidence, size, assumption, risk and how to check.
- Scenarios for closing 25%, 50% and 100% of the gap already found by the prescriptive agent, as a table and chart.
- A what-if slider from 0 to 100% using the same arithmetic. The three scenarios stay visible beside it.
- A decision chart comparing the sizes of candidate actions, only when at least two share the same unit and meaning.
- Fixed wording: these are upper limits under stated assumptions, not guaranteed outcomes. No gap, no scenarios.

### 6. Ranking and performance
Each ranking states its metric, aggregation, order, rows used and exclusions. Equal values share a rank.

| Ranking | Rule | Follows filters |
|---|---|---|
| Categories | Any measure; at least 3 groups with 5 rows each. Smaller groups are listed as excluded | Yes |
| Top and bottom 10 records | Each non-binary measure; at least 20 rows with a value. Calculated on all rows, not the chart sample | No |
| Model features | Only when the model was useful | No |

The user picks breakdown, metric and ascending or descending. Tables show rank, item, value, rows, share where meaningful, and difference from the overall figure.

Records are identified by source row number and breakdown values. `--ids` adds ID columns. `--no-points` leaves record ranking out, and the section says so. "Top" means highest value; the page does not claim that higher is better.

### 7. Data quality
- Missing, duplicate, unreadable, possibly invalid and mistyped values, and outliers: a count, share and status mark per column.
- Charts of missing values and outliers per column, only when there are any.
- Cleaning log, open questions and the engine's quality checks.
- **Score:** the plain average of three shares, each shown beside it, describing the file as received:
  - Completeness: cells that are not empty.
  - Uniqueness: rows that are not exact duplicates.
  - Validity: non-empty values that could be read and are not flagged as impossible. Values the user accepted count as valid.
- Outliers do not lower the score. Below 20 rows there is no score, with the reason.

### 8. AI insights and recommendations
- **Statistical finding:** calculated by the engine; strength and caveat shown.
- **AI interpretation:** from `insights.json`; confidence shown, with links to the findings it cites. Those findings are always on the page, so every link works.
- Groups: patterns, anomalies, insights, opportunities, recommendations, limits. Empty groups are left out.
- Without `insights.json`, the section says no interpretation has been written and shows findings only.

### 9. Export
- In the page: CSV of any table, SVG or PNG of any chart, all statistics as one CSV, all results as JSON, print to PDF, and a link to the full report.
- Excel comes from `PA export`, and the page says so.
- CSV cells that could run as formulas are neutralised, as today.

## Unsupported analyses

A section or block is never silently missing. The page distinguishes three states, each with its reason:

1. **Not possible with this data**, for example "Only 5 complete months; at least 8 are needed."
2. **Not requested**, when the user left out that goal.
3. **Failed**, with a pointer to the error.

Agents today return one general reason such as "Needs the predictive goal, dates and a target". They will return the specific unmet need. The reasons travel from `plan.json` and agent caveats to the page.

## Chart rules

- A chart is drawn only if its type suits the data and it has enough values: 5 for distributions and scatter plots, 2 periods for a line, 2 groups for bars.
- The same measure and breakdown is not drawn twice in the same way. Where the engine and the live page both make a chart, the live one is used.
- Every chart has a title, a description and a statistics line.
- Category bars show at most 12 groups and state how many exist.

## Code structure

| Unit | Responsibility |
|---|---|
| `scripts/agents/*.py` | New figures: mode, frequencies, past forecasts, predictions, regression line, scenarios, specific reasons |
| `scripts/rankings.py` (new) | Record rankings from clean data and source row numbers |
| `scripts/dataquality.py` (new) | Quality counts and score from the profile and cleaning log |
| `scripts/dashboard.py` | Gathers everything into one JSON payload and writes the files |
| `assets/dashboard.html` | Page shell and styles |
| `assets/dashboard.js` (new) | Filters, sections, rankings, export |
| `assets/report.html` | Shared chart code, extended with pie, fitted line and reference line |

The build inlines the script, so the output is still one file. Existing payload fields used by the Excel export keep their names.

## Errors and privacy

- Totals must match the checked analysis or the dashboard is not built, as today.
- One section failing in the browser shows its error there and leaves the others working. In print mode a failure still blanks the page, so the export rejects it.
- Dataset text is written as text, never as HTML.
- ID and free-text columns stay out unless `--ids` is given, which adds ID columns only. `report` prints what the file contains.

## Testing

`scripts/selftest.py` gains checks for:
- mode, frequencies, score and scenarios against hand-calculated values
- rankings, including ties, both orders, small groups and too few rows
- past forecasts and predictions using held-back data only
- each unsupported state showing its reason and no figures
- no `<details>` or tabs, and every sidebar and evidence link having a target
- no row IDs by default, and ID columns with `--ids`
- one page per dataset, plus comparison, PDF and Excel

`scripts/selftest_crm.py` must pass unchanged. The page is also checked in a browser at 1440, 768 and 375 px, in light and dark, with a full dataset, one without dates and a very small one.

## Documentation

Update `SKILL.md`, `references/commands.md`, `references/extending.md` and `README.md`: four default goals, one page per dataset, `--ids`, and the new sections.
