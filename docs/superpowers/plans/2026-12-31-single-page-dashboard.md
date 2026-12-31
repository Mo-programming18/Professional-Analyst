# Single-page dashboard implementation plan

> Carried out in one session by its author, with a commit per task. Interfaces and checks are fixed here; the code lives in the commits.

**Goal:** one offline page per dataset that shows all analyses at once, as specified in `docs/superpowers/specs/2026-12-31-single-page-dashboard-design.md`.

**Architecture:** engine agents calculate every figure. `dashboard.py` gathers results into one JSON payload. `dashboard.js` renders it and recalculates only what the filters can change, from the existing sums and counts per group.

**Stack:** Python with pandas, numpy and scipy; plain JavaScript and SVG; tests in `scripts/selftest.py`.

## Global constraints

- No new dependency and nothing loaded from outside. Output stays one HTML file per page.
- No `<details>`, tabs or "show more" in the dashboard.
- Dataset text is written with `textContent` only.
- `scripts/selftest_crm.py` and the CRM dashboard stay unchanged.
- Bulk values for drawing go in `ctx.out["page"]`, never in `ctx.out["data"]`: the insight check accepts any number found in `data`, so thousands of raw values there would let invented figures pass. `report.results_of` drops `page`.
- Excel export keeps reading the same fields of `report.json`.

## Task 1: engine figures

Files: `scripts/pacore.py`, `scripts/pa.py`, `scripts/report.py`, agents `descriptive`, `diagnostic`, `timeseries`, `forecaster`, `modeler`, `prescriptive`.

Produces:
- `pacore.modes(s) -> {"values": [up to 3], "count": int, "tied": int}`; `values` is empty when nothing repeats
- `pacore.unmet([(ok, text), ...]) -> str`, the failed needs joined
- descriptive `data.numeric` and `data.frequencies`
- forecaster `page.past = {periods, actual, predicted}`, each predicted from earlier periods only
- modeler `page.test`: `{kind: "number", actual, predicted, errors: {edges, counts}, of}` or `{kind: "yesno", tenths: [[expected %, actual %, rows]], spread: {edges, counts}, of}`
- diagnostic `page.line = {x, slope, intercept, r2, rows, px, py}`
- prescriptive `data.options = [{dim, segment, rows, mean, overall, gap, share}]` and `data.total`, or `data.no_options`
- default goals include `predictive`

Checks: mode and frequencies equal hand counts; the line equals `numpy.polyfit`; past forecasts do not change when later periods change; the largest option equals (overall average - group average) x rows.

## Task 2: rankings and data quality

Files: create `scripts/rankings.py`, `scripts/dataquality.py`.

Produces:
- `rankings.records(df, rows, measures, dims, ids) -> [{measure, rows, missing, average, top, bottom}]` or `{measure, why}`; an item is `[rank, data row, value, difference, [breakdowns], [ids]]`
- `dataquality.summary(profile, cfg, cleaner, checks) -> {columns, totals, score | why, log, questions, checks}`

Checks: ties share a rank; 19 rows give a reason and no ranking; the score equals a hand calculation; outliers do not change it; accepted values count as valid.

## Task 3: payload and files

Files: `scripts/dashboard.py`, `scripts/report.py`, `scripts/pa.py` (`--ids`), `assets/report.html` (link target).

Produces `dashboard.html`, and `<name>-dashboard.html` when a run has several; each block's state is `{"ok": true}` or `{"ok": false, "kind": "impossible" | "not_requested" | "failed", "why": str}`.

Checks: file names; states with reasons; no IDs by default; ID columns with `--ids`; no single rows with `--no-points`.

## Task 4: the page

Files: `assets/dashboard.html`, create `assets/dashboard.js`, `assets/report.html` (shared `draw.pie`, `draw.scatter` with a fitted or equality line).

Checks in a real browser: no `<details>`; all nine sections present; every `#` link has a target; the category ranking equals pandas, unfiltered and filtered; hostile text does not run; no error blocks.

## Task 5: documentation, visual check, push

`SKILL.md`, `references/commands.md`, `references/extending.md`, `README.md`. Look at 1440, 768 and 375 px in light and dark. Run every test, then push `main`.
