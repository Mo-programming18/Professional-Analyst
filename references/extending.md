# Adding an agent

One file is one agent. Put it in `<run>/custom_agents/` (this project) or `scripts/agents/` (every project), then call `plan` again: it is listed, scheduled in parallel, quality checked and shown in the report.

```python
from pacore import *                      # np, pd, math, re, fmt, pct, lab, tokens, period_table, bh_adjust ...

META = {
    "id": "returns",                      # unique; also the prefix of finding ids
    "title": "Returns Agent",
    "stage": "diagnostic",                # descriptive | diagnostic | predictive | prescriptive
    "after": ["cleaner"],                 # what must finish first; "*" = all analysis agents
    "does": "Return rate by product and reason.",
}

def applies(p, cfg):
    """p = dataset profile, cfg = its plan. Return (use it?, reason shown to the user)."""
    ok = "returned" in p["columns"]
    return ok, "There is a returned column" if ok else "No returned column"      # the dashboard shows the reason, so name what is missing

def run(ctx):
    rate = ctx.num("returned").groupby(ctx.df["category"]).agg(["mean", "size"])
    rate = rate[rate["size"] >= 30].sort_values("mean", ascending=False)
    if rate.empty:
        return ctx.caveat("Too few rows per category to compare return rates.")
    ctx.finding(f"{rate.index[0]} has the highest return rate, {pct(rate['mean'].iloc[0])}.",
                {"category": rate.index[0], "rate": rate["mean"].iloc[0], "rows": rate["size"].iloc[0]},
                strength="high", caveat=None, stage="diagnostic")
    ctx.table("Return rates", ["Category", "Rows", "Rate"], [[i, r["size"], pct(r["mean"])] for i, r in rate.iterrows()])
    ctx.chart("bar", "Return rate by category", labels=rate.index, values=100 * rate["mean"], unit="%")
```

## What ctx offers
- `ctx.df` cleaned data; `ctx.num(col)` as numbers; `ctx.target`, `ctx.time`, `ctx.dims`, `ctx.measures`; `ctx.agg(col)`; `ctx.cfg`; `ctx.profile`; `ctx.depth`.
- `ctx.results[agent]["findings"]` and `["data"]`, only if `after` contains `"*"`.
- `ctx.out["data"]` for values other agents may need. The insight check accepts every number in it, so put long lists of single values for drawing in `ctx.out["page"]` instead.
- Charts: `bar` (labels, values, unit, signed), `line` (x, series=[{name, values, ref}], band={lo, hi}, marks, unit; two series at most besides the dashed reference), `hist` (edges, counts, xlabel, unit), `heatmap` (labels, matrix from -1 to 1), `matrix` (rows, cols, matrix, unit), `box` (labels, boxes=[[low, q1, median, q3, high, rows, unusual]], unit), `scatter` (x, y, xlabel, ylabel, unit, xunit; 600 points at most).
- `ctx.title(col)` adds the SPSS label to a column name; `ctx.order(col)` gives the answer order from the file, or None.

## Rules that keep agents trustworthy
- Every number in a statement goes in its evidence, because the insight check looks there.
- Guard small samples. Use `ctx.caveat(...)` when the analysis could not run, and `ctx.finding(...)` for a real "no difference" result, because only findings can be cited.
- Column names differ between files (`region`, `Region`). Look columns up in the profile by role or with `tokens(name)`, as `applies` in `customer.py` does.
- When testing many things, adjust with `bh_adjust`.
- Do not change the data or write files. A crash is contained and reported as a failed agent.
- For a permanent agent, run `python scripts/selftest.py` (or one part: `main`, `spss`, `dashboard`, `crm`), and add a check there with data whose right answer you know.
