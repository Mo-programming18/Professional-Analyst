# Commands and settings

| Command | Purpose |
|---|---|
| `profile FILE... --out RUN [--encoding cp1256]` | Load and describe. A folder loads every supported file in it. |
| `plan RUN [--goals ...] [--depth ...] [--question ...] [--set ...] [--add ...] [--drop ...] [--skip a,b] [--reset]` | Create or change the plan. Settings add up; `--reset` starts over. Any change needs approval again. |
| `run RUN --approved [--only a,b] [--workers N]` | Run the plan. Exit code 3 means an agent failed. |
| `status RUN` | Progress in text. `RUN/progress.html` is the live page. |
| `compare RUN [--datasets a,b] [--map a.col=b.col]` | Compare datasets after a run. |
| `crm RUN [--sections a,b] [--compare employee] [--history FOLDER]` | After a run, link CRM tables, calculate CRM figures and analyse them. Settings: `references/crm.md`. |
| `check RUN` | Test figures, dates, direction words and citations against the evidence. Exit code 2 means something needs fixing. |
| `report RUN [--draft] [--no-dashboard] [--no-points] [--ids] [--contacts]` | Build reports, then the interactive dashboard. `--draft` allows missing insights. `--no-points` keeps single rows out of the dashboard, which removes its histogram, box and scatter plots and its record ranking. `--ids` shows ID columns in the record ranking. `--contacts` adds emails, phones, addresses and notes to the CRM dashboard. |
| `export RUN [--formats pdf,xlsx]` | Save the finished reports and dashboard as PDF and Excel. PDF needs Chrome, Edge or Chromium; `PA_BROWSER` can hold its path. |
| `agents [RUN]` | List agents, including the run's custom ones. |

## Settings: `--set dataset.key=value` (`*` = every dataset)

| Key | Values | Meaning |
|---|---|---|
| `target` | column or `none` | Main measure |
| `time` | date column or `none` | Time axis |
| `breakdowns` | `col1,col2` | Columns to split by |
| `exclude` | `col1,col2` | Leave out of the analysis |
| `agg.COLUMN` | `sum`, `mean` | How a measure adds up. Check this for prices, rates and balances |
| `type.COLUMN` | `number`, `text`, `date`, `boolean` | Correct a misread type |
| `role.COLUMN` | `measure`, `category`, `binary`, `id`, `time`, `text` | Correct a misread role |
| `level.COLUMN` | `nominal`, `ordinal`, `scale` | Correct a measurement level in an SPSS file |
| `tests` | `a~b; a*b; a<>b` | Run only these tests: compare `a` between groups of `b`; cross-tabulate; compare two paired columns |
| `dayfirst` | `true`, `false` | Read 03/04 as 3 April or March 4 |
| `freq` | `D`, `W`, `M`, `Q`, `Y` | Period for trends and forecasts |
| `horizon` | number | Periods to forecast. Shortened if history is too short |
| `missing` | `keep` (default), `drop`, `median` | `drop` removes rows without target or date |
| `outliers` | `flag` (default), `cap`, `remove` | Extreme values are kept unless you choose otherwise |
| `duplicates` | `auto` (default), `keep`, `drop` | `auto` drops exact copies only if the table has an ID column |
| `blank.COLUMN` | `999999;-1`, `<0;>100`, `TBD` | Treat these values as missing, once the user agrees they are wrong |
| `accept` | `col1,col2` | The user confirmed these columns are right: stop asking about them. Also lets a yes/no model use a column that already seems to show the answer, once the user confirms it is known beforehand |
| `merge.COLUMN` | `wrong>right;wrong2>right2` | Merge labels |

CRM settings start with `crm.` and are listed in `references/crm.md`.

Goals: `descriptive` (always on), `diagnostic`, `predictive`, `prescriptive`, `segmentation`, `statistics`. The first four are the default.

## Statistics

| Question | Test | Effect size |
|---|---|---|
| Measure between two groups | Welch t-test, or Mann-Whitney for ordered answers and small skewed groups | Hedges g, rank-biserial r |
| Measure between three or more groups | Welch ANOVA, or Kruskal-Wallis; pairs with Holm correction | eta squared, epsilon squared |
| Two categories | Chi-square, or Fisher for small 2x2 tables | Cramer's V |
| Two paired columns | Paired t-test, or Wilcoxon | Cohen dz |
| Two measures | Pearson and Spearman | the coefficient |

Unless `tests` is set, p values are corrected for the number of tests (Benjamini-Hochberg) within each dataset; asked tests are corrected together in the same way. Not covered: survey weights, repeated measures with more than two columns, factor analysis, regression tables.

## Dashboard figures

| Figure | Rule |
|---|---|
| Data quality score | Average of completeness (filled cells), uniqueness (rows that are not copies) and validity (values that can be read and are plausible), for the file as received. Outliers do not count. No score below 20 rows |
| Category ranking | At least 3 groups with 5 rows each. Smaller groups are named as left out. Equal values share a rank. Follows the filters |
| Record ranking | Highest and lowest 10 per numeric column, on all rows, from 20 rows. Shows the row number in the source |
| Scenarios | 25%, 50% and 100% of the gap between a group's average and the overall average, times its rows. Only for a measure that adds up |
| Pie chart | At most one, for 2 to 6 parts of a whole |

## Run folder

```
RUN/plan.md, plan.json, status.json, progress.html
RUN/<dataset>/profile.json, clean.csv, clean_codes.sav (SPSS only), findings.md, insights.json, results/<agent>.json
RUN/comparison/findings.md, insights.json
RUN/crm/mapping.json, links.json, kpis.json, quality.json, analysis.json, findings.md, insights.json, records/*.pkl, history/*.json
RUN/reports/dashboard.html, <dataset>-dashboard.html (several datasets), crm-dashboard.html, *.html, *.md; after export: *.pdf, analysis.xlsx
```
