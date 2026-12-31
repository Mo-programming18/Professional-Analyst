from pacore import *

META = {"id": "descriptive", "title": "Descriptive Analysis Agent", "tier": "core", "stage": "descriptive",
        "after": ["cleaner"], "does": "What happened: totals, averages, breakdowns and concentration."}


def applies(p, cfg):
    return True, "Explains what happened"


def run(ctx):
    df, t = ctx.df, ctx.target
    k = [{"label": "Rows analysed", "value": len(df), "unit": ""}]
    show = [c for c in dict.fromkeys(([t] if t else []) + ctx.measures) if c in df][:5]
    totals = {}
    for c in show:
        s, a = ctx.num(c).dropna(), ctx.agg(c)
        if s.empty:
            continue
        v = s.sum() if a == "sum" else s.mean()
        rate = ctx.cols[c]["role"] == "binary"
        totals[c] = {"agg": a, "value": float(v), "rows": len(s)}
        k.append({"label": f"{c} ({'share' if rate else 'total' if a == 'sum' else 'average'})",
                  "value": float(v * 100) if rate else float(v), "unit": "%" if rate else ctx.unit(c)})
    ctx.out["data"] = {"kpis": k, "totals": totals, "segments": {}, "numeric": [], "frequencies": []}
    rows = []
    for c in ctx.measures:
        s = ctx.num(c).dropna()
        if len(s):
            m = modes(s)
            ctx.out["data"]["numeric"].append({"name": ctx.title(c), "unit": ctx.unit(c), "rows": len(s), "missing": int(len(df) - len(s)),
                                               "total": s.sum() if ctx.agg(c) == "sum" else None, "mean": s.mean(), "median": s.median(), "mode": m,
                                               "min": s.min(), "max": s.max(), "std": s.std()})
            rows.append([c, len(s), fmt(s.sum()) if ctx.agg(c) == "sum" else "-", fmt(s.mean()), fmt(s.median()),
                         (", ".join(map(fmt, m["values"])) + (f" and {m['tied'] - 3} more" if m["tied"] > 3 else "")) or "None",
                         fmt(s.std()), fmt(s.min()), fmt(s.max())])
    if rows:
        ctx.table("Numeric summary", ["Column", "Rows", "Total", "Average", "Median", "Mode", "Std dev", "Min", "Max"], rows)
    for d in ctx.dims:
        c = with_missed(df[d]).value_counts()
        if ctx.order(d):
            c = c.reindex([v for v in ctx.order(d) if v in c.index] + [v for v in c.index if v not in ctx.order(d)])
        ctx.out["data"]["frequencies"].append({"name": ctx.title(d), "values": [[k, int(v), v / len(df)] for k, v in c.items()]})
    if not t or t not in df:
        for d in ctx.dims[:4]:
            c = df[d].map(lab, na_action="ignore").value_counts()
            ctx.finding(f"The most common {d} is {c.index[0]} with {pct(c.iloc[0] / c.sum())} of rows.",
                        {"value": c.index[0], "rows": c.iloc[0], "share": c.iloc[0] / c.sum()}, stage="descriptive")
            ctx.chart("bar", f"Rows by {d}", "", labels=c.index[:12], values=c.values[:12], unit="", dim=d)
        return
    y, a, rate = ctx.num(t), ctx.agg(t), ctx.cols[t]["role"] == "binary"
    total = y.sum() if a == "sum" else y.mean()
    shown = lambda v: pct(v) if rate else fmt(v, ctx.unit(t))
    if t in totals:
        ctx.finding(f"{'Total' if a == 'sum' else 'Average'} {t} is {shown(total)} across {len(y.dropna()):,} rows"
                    + (f" ({fmt(y.mean())} per row on average)." if a == "sum" else "."),
                    {"value": total, "rows": len(y.dropna()), "mean": y.mean(), "median": y.median()}, stage="descriptive")
    limit = {"quick": 2, "standard": 4}.get(ctx.depth, 8)
    for d in [x for x in ctx.dims if x != t][:limit]:
        key = with_missed(df[d])
        g = y.groupby(key).agg(["sum", "mean", "count"])
        g = g[g["count"] > 0]
        if len(g) < 2:
            continue
        g = g.sort_values("sum" if a == "sum" else "mean", ascending=False)
        ctx.out["data"]["segments"][d] = {i: {"sum": r["sum"], "mean": r["mean"], "count": r["count"]} for i, r in g.iterrows()}
        ctx.table(f"{t} by {d}", [d, "Rows", "Total", "Average per row"] if a == "sum" else [d, "Rows", "Average"],
                  [[i, int(r["count"])] + ([fmt(r["sum"])] if a == "sum" else []) + [shown(r["mean"]) if a != "sum" else fmt(r["mean"])]
                   for i, r in g.head(25).iterrows()])
        big = g[g["count"] >= max(10, 0.005 * len(df))]
        if a == "sum" and total > 0 and (g["sum"] >= 0).all():
            top = g.iloc[0]
            ctx.finding(f"{g.index[0]} is the largest {d} with {shown(top['sum'])} of {t}, {pct(top['sum'] / total)} of the total; "
                        f"{g.index[-1]} is the smallest with {pct(g['sum'].iloc[-1] / total)}.",
                        {"top": g.index[0], "top_total": top["sum"], "top_share": top["sum"] / total,
                         "bottom": g.index[-1], "bottom_total": g["sum"].iloc[-1],
                         "bottom_share": g["sum"].iloc[-1] / total}, stage="descriptive")
        elif a == "mean" and len(big) > 1:
            hi, lo = big["mean"].idxmax(), big["mean"].idxmin()
            ctx.finding(f"Average {t} is highest for {d} = {hi} ({shown(big['mean'].max())}) and lowest for {lo} "
                        f"({shown(big['mean'].min())}).",
                        {"highest": hi, "highest_mean": big["mean"].max(), "highest_rows": big.loc[hi, "count"],
                         "lowest": lo, "lowest_mean": big["mean"].min(), "lowest_rows": big.loc[lo, "count"]},
                        "high" if big["count"].min() >= 30 else "medium",
                        None if big["count"].min() >= 30 else "Some groups have fewer than 30 rows.", "descriptive")
        col = "sum" if a == "sum" else "mean"
        h = g.head(12)
        if ctx.order(d):
            h = h.reindex([v for v in ctx.order(d) if v in h.index] + [v for v in h.index if v not in ctx.order(d)])
        vals, labels = list(h[col] * (100 if rate else 1)), list(h.index)
        if len(g) > 12 and a == "sum":
            vals.append(g["sum"].iloc[12:].sum())
            labels.append(f"Other ({len(g) - 12})")
        ctx.chart("bar", f"{'Total' if a == 'sum' else 'Average'} {t} by {d}", "" if len(g) <= 12 or a == "sum" else "Top 12",
                  labels=labels, values=vals, unit="%" if rate else ctx.unit(t), dim=d)
    ents = [e for e in ctx.profile["entities"] if e in df and e != t]
    if ents and a == "sum" and (y.dropna() >= 0).all() and total:
        e = ents[0]
        g = y.groupby(df[e].map(lab, na_action="ignore")).sum().sort_values(ascending=False)
        k10 = max(1, round(0.1 * len(g)))
        sh = g.iloc[:k10].sum() / g.sum()
        ctx.finding(f"The top 10% of {e} values ({k10} of {len(g)}) hold {pct(sh)} of {t}.",
                    {"top_count": k10, "all": len(g), "share": sh}, stage="descriptive")
