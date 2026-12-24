from pacore import *

META = {"id": "customer", "title": "Customer Behaviour Agent", "tier": "specialized", "stage": "descriptive", "after": ["cleaner"],
        "does": "Repeat behaviour, value concentration and customers who have gone quiet."}
WORDS = {"customer", "client", "user", "buyer", "member", "account", "subscriber", "shopper", "patient", "donor"}


def find(p):
    return next((c for c in p["entities"] if set(tokens(c)) & WORDS), None)


def applies(p, cfg):
    c = find(p)
    t = cfg.get("target")
    ok = bool(c and cfg.get("time") and t in p["measures"] and p["columns"][t].get("agg") == "sum")
    return ok, f"{c} repeats over time" if ok else "Needs a repeating customer column, dates and an amount"


def run(ctx):
    c, t = find(ctx.profile), ctx.target
    d = ctx.df[[c, ctx.time, t]].dropna()
    end = d[ctx.time].max()
    d = d.assign(day=d[ctx.time].dt.normalize())
    g = d.groupby(c).agg(value=(t, "sum"), visits=("day", "nunique"), first=("day", "min"), last=("day", "max"))
    rep = g["visits"] >= 2
    if g["value"].sum() <= 0:
        return ctx.caveat("Customer analysis skipped: total value is not positive.")
    ctx.finding(f"{pct(rep.mean())} of {len(g):,} {c} values were active on more than one day, and they bring {pct(g.loc[rep, 'value'].sum() / g['value'].sum())} of {t}.",
                {"customers": len(g), "repeat_share": rep.mean(), "repeat_value_share": g.loc[rep, "value"].sum() / g["value"].sum()},
                stage="descriptive", caveat="Recent customers have had less time to return.")
    r = g[g["visits"] >= 3]
    if len(r) >= 10:
        gap = (r["last"] - r["first"]).dt.days / (r["visits"] - 1)
        quiet = (end - r["last"]).dt.days > np.maximum(3 * gap, 45)
        q = r[quiet]
        if len(q):
            span = (r["last"] - r["first"]).dt.days.clip(lower=30)
            yearly = float((r["value"] / span * 365)[quiet].sum())
            yearly = min(yearly, float(q["value"].sum()))
            ctx.out["data"]["quiet"] = {"count": len(q), "past_value": q["value"].sum(), "yearly_value": yearly}
            ctx.finding(f"{len(q)} regular customers have gone quiet: they have been away over 3 times their usual gap and at least 45 days. They spent {fmt(q['value'].sum())} in the past, "
                        f"{pct(q['value'].sum() / g['value'].sum())} of all {t}.",
                        {"customers": len(q), "regulars": len(r), "past_value": q["value"].sum(), "share": q["value"].sum() / g["value"].sum()},
                        "medium", "Some may have left for reasons the data do not show.", "diagnostic")
            top = q.sort_values("value", ascending=False).head(15)
            ctx.table("Quiet regular customers, by past value", [c, "Past value", "Active days", "Last seen"],
                      [[lab(i), fmt(x["value"]), int(x["visits"]), str(x["last"].date())] for i, x in top.iterrows()])
    b = pd.cut(g["visits"], [0, 1, 2, 5, 10, np.inf], labels=["1 day", "2 days", "3-5 days", "6-10 days", "Over 10 days"])
    v = g.groupby(b, observed=True)["value"].sum()
    if len(v) > 1:
        ctx.chart("bar", f"{t} by how often customers come back", "Grouped by number of active days", labels=v.index, values=v.values, unit=ctx.unit(t))
