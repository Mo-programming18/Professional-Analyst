# Commands and settings

| Command | Purpose |
|---|---|
| `profile FILE... --out RUN [--encoding cp1256]` | Load and describe. A folder loads every supported file in it. |
| `plan RUN [--goals ...] [--depth ...] [--question ...] [--set ...] [--add ...] [--drop ...] [--skip a,b] [--reset]` | Create or change the plan. Settings add up; `--reset` starts over. Any change needs approval again. |
| `run RUN --approved [--only a,b] [--workers N]` | Run the plan. Exit code 3 means an agent failed. |
| `status RUN` | Progress in text. `RUN/progress.html` is the live page. |
| `compare RUN [--datasets a,b] [--map a.col=b.col]` | Compare datasets after a run. |
| `check RUN` | Test figures, dates, direction words and citations against the evidence. Exit code 2 means something needs fixing. |
| `report RUN [--draft] [--no-dashboard]` | Build reports, then the interactive dashboard. `--draft` allows missing insights. |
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
| `dayfirst` | `true`, `false` | Read 03/04 as 3 April or March 4 |
| `freq` | `D`, `W`, `M`, `Q`, `Y` | Period for trends and forecasts |
| `horizon` | number | Periods to forecast. Shortened if history is too short |
| `missing` | `keep` (default), `drop`, `median` | `drop` removes rows without target or date |
| `outliers` | `flag` (default), `cap`, `remove` | Extreme values are kept unless you choose otherwise |
| `duplicates` | `auto` (default), `keep`, `drop` | `auto` drops exact copies only if the table has an ID column |
| `blank.COLUMN` | `999999;-1`, `<0;>100`, `TBD` | Treat these values as missing, once the user agrees they are wrong |
| `accept` | `col1,col2` | The user confirmed these columns are right: stop asking about them |
| `merge.COLUMN` | `wrong>right;wrong2>right2` | Merge labels |

Goals: `descriptive` (always on), `diagnostic`, `predictive`, `prescriptive`, `segmentation`.

## Run folder

```
RUN/plan.md, plan.json, status.json, progress.html
RUN/<dataset>/profile.json, clean.csv, findings.md, insights.json, results/<agent>.json
RUN/comparison/findings.md, insights.json
RUN/reports/dashboard.html, *.html, *.md
```
