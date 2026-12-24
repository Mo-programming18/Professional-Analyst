"""Compares datasets on what they share. Runs only when the user asks for it."""
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pacore import *
from scipy import stats


def norm(c):
    return "".join(tokens(c))


def counter(ids):
    """True for running numbers such as O100000, O100001 ..., which match across files by chance."""
    v = [int(m[1]) for i in ids if (m := re.search(r"(\d{1,15})$", i))]
    return len(v) > .95 * len(ids) and len(set(v)) > .9 * (max(v) - min(v) + 1)


def growth(ctx, names, D, plan, alias, cats):
    """Change over the same recent and earlier periods in every dataset."""
    S, meta = {}, {n: plan["datasets"][n] for n in names}
    P = {n: read_json(ctx.run_dir / n / "profile.json")["columns"] for n in names}
    agg = {n: meta[n].get("agg", {}).get(meta[n]["target"]) or P[n][meta[n]["target"]].get("agg") for n in names if meta[n].get("target")}
    if len(agg) < len(names) or set(agg.values()) != {"sum"} or not all(meta[n].get("time") for n in names):
        return
    order = "DWMQY"
    fr = [meta[n].get("freq") or pick_freq(D[n][meta[n]["time"]]) for n in names]
    if None in fr:
        return
    f = max(fr, key=order.index)
    for n in names:
        S[n] = period_table(D[n], meta[n]["time"], meta[n]["target"], "sum", f)[0]
    common = sorted(set.intersection(*[set(s.index) for s in S.values()]))
    m = SEASON[f]
    w = m if len(common) >= 2 * m and m > 1 else len(common) // 2
    if w < 3:
        return ctx.caveat("The datasets share too few complete periods to compare their growth.")
    now, was = common[-w:], common[-2 * w:-w]
    label, res = f"{was[0]} to {was[-1]} vs {now[0]} to {now[-1]}", {}
    for n in names:
        a, b = S[n][was].sum(), S[n][now].sum()
        if a <= 0:
            return
        res[n] = {"before": a, "after": b, "change": b / a - 1}
    ctx.finding(f"Comparing {label}: " + ", ".join(f"{n} {100 * r['change']:+.1f}%" for n, r in res.items()) + ".", {"growth": res, "window": label},
                caveat="Whether each change is beyond normal variation is stated in that dataset's own findings.", stage="comparison")
    ctx.chart("bar", "Change in the main measure", label, labels=names, values=[100 * res[n]["change"] for n in names], unit="%", signed=True)
    top = None
    for k in cats[:6]:
        G = {}
        for n in names:
            per, key = D[n][meta[n]["time"]].dt.to_period(f), D[n][alias[n][k]].map(lab, na_action="ignore")
            y = D[n][meta[n]["target"]].astype(float)
            a, b = y[per.isin(was)].groupby(key).agg(["sum", "size"]), y[per.isin(now)].groupby(key).sum()
            a = a[(a["size"] >= 20) & (a["sum"] > 0)]
            G[n] = b.reindex(a.index).fillna(0) / a["sum"] - 1
        g = pd.DataFrame(G).dropna()
        if len(g) < 2:
            continue
        name = alias[names[0]][k]
        ctx.table(f"Change by {name} ({label})", [name, *names], [[i, *[f"{100 * v:+.1f}%" for v in r]] for i, r in zip(g.index, g.values)])
        spread = g.max(axis=1) - g.min(axis=1)
        if top is None or spread.max() > top[0]:
            top = (spread.max(), name, spread.idxmax(), g.loc[spread.idxmax()].to_dict())
    if top and top[0] >= .1:
        ctx.finding(f"The datasets diverge most for {top[1]} = {top[2]}: " + ", ".join(f"{n} {100 * v:+.1f}%" for n, v in top[3].items()) + ".",
                    {"dimension": top[1], "value": top[2], "change": top[3]}, stage="comparison")


def compare(run_dir, names, mapping=None):
    run_dir = Path(run_dir)
    plan = read_json(run_dir / "plan.json")
    P = {n: read_json(run_dir / n / "profile.json") for n in names}
    D = {n: pd.read_pickle(run_dir / n / "clean.pkl") for n in names}
    ctx = Context("comparison", run_dir, "comparison", {}, {"columns": {}}, {})
    alias = {n: {norm(c): c for c in D[n].columns} for n in names}
    for left, right in mapping or []:          # a.col=b.col
        (a, ca), (b, cb) = left, right
        alias[b][norm(ca)] = cb
        alias[a][norm(ca)] = ca
    shared = [k for k in alias[names[0]] if all(k in alias[n] for n in names)]
    role = lambda n, k: P[n]["columns"][alias[n][k]]["role"]
    nums = [k for k in shared if all(role(n, k) in ("measure", "binary") for n in names)]
    cats = [k for k in shared if all(role(n, k) == "category" for n in names)]
    ctx.out["data"]["shared"] = {"datasets": names, **{w: [{n: alias[n][k] for n in names} for k in ks] for w, ks in (("measures", nums), ("dims", cats))}}
    ctx.table("Datasets side by side", ["", *names],
              [["Rows", *[f"{len(D[n]):,}" for n in names]], ["Columns", *[len(D[n].columns) for n in names]],
               ["Main measure", *[plan["datasets"][n].get("target") or "-" for n in names]],
               ["Dates", *[f"{D[n][t].min().date()} to {D[n][t].max().date()}" if (t := plan["datasets"][n].get("time")) and D[n][t].notna().any()
                           else "-" for n in names]]])
    spans = {}
    for n in names:
        t = plan["datasets"][n].get("time")
        if t and D[n][t].notna().any():
            spans[n] = (D[n][t].min(), D[n][t].max())
    same_span = len(spans) == len(names) and all(
        abs((spans[a][0] - spans[b][0]).days) <= 7 and abs((spans[a][1] - spans[b][1]).days) <= 7 for a, b in combinations(names, 2))
    if len(spans) == len(names) and not same_span:
        ctx.caveat("The datasets cover different dates, so totals are not like for like. Use averages per row or per day.")
    if not nums and not cats:
        ctx.caveat("The datasets share no comparable columns. Only their overall shape and separate findings can be set side by side. "
                   "If two columns mean the same thing, map them with --map.")
    growth(ctx, names, D, plan, alias, cats)
    rows, tests = [], []
    for k in nums:
        aggs = {n: P[n]["columns"][alias[n][k]].get("agg", "sum") for n in names}
        additive = all(a == "sum" for a in aggs.values())
        col = alias[names[0]][k]
        if len({P[n]["columns"][alias[n][k]].get("unit", "") for n in names}) > 1:
            ctx.caveat(f"{col} uses different units across datasets; check before comparing.")
        S = {n: D[n][alias[n][k]].astype(float).dropna() for n in names}
        if any(len(s) < 2 for s in S.values()):
            continue
        for n in names:
            days = max((spans[n][1] - spans[n][0]).days + 1, 1) if n in spans else None
            rows.append([col, n, len(S[n]), fmt(S[n].sum()) if additive else "-", fmt(S[n].sum() / days) if additive and days else "-",
                         fmt(S[n].mean()), fmt(S[n].median())])
        for a, b in combinations(names, 2):
            x, y = S[a], S[b]
            if x.std() + y.std() == 0:
                continue
            se = math.sqrt(x.var() / len(x) + y.var() / len(y))
            d = float(y.mean() - x.mean())
            sd = math.sqrt((x.var() + y.var()) / 2)
            tests.append({"column": col, "a": a, "b": b, "mean_a": x.mean(), "mean_b": y.mean(), "difference": d, "low": d - 1.96 * se,
                          "high": d + 1.96 * se, "relative": d / abs(x.mean()) if x.mean() else None, "effect": d / sd if sd else 0,
                          "p": float(stats.ttest_ind(x, y, equal_var=False).pvalue), "additive": additive,
                          "total_a": x.sum(), "total_b": y.sum(), "rows_a": len(x), "rows_b": len(y)})
    if rows:
        ctx.table("Shared measures", ["Measure", "Dataset", "Rows", "Total", "Total per day", "Average", "Median"], rows)
    for t, q in zip(tests, bh_adjust([t["p"] for t in tests])):
        t["adjusted_p"] = q
    main = {norm(plan["datasets"][n].get("target") or "") for n in names}
    tests.sort(key=lambda t: (norm(t["column"]) not in main, -abs(t["effect"])))
    for t in tests[:8]:
        clear = t["adjusted_p"] < .05 and abs(t["effect"]) >= .1
        size = "large" if abs(t["effect"]) >= .8 else "moderate" if abs(t["effect"]) >= .4 else "small"
        txt = (f"Average {t['column']} is {'higher' if t['difference'] > 0 else 'lower'} in {t['b']} ({fmt(t['mean_b'])}) than in {t['a']} "
               f"({fmt(t['mean_a'])}), a gap of {pct(abs(t['relative'] or 0))}. Single rows vary widely, so next to that spread the difference is {size}.") if clear else \
              f"Average {t['column']} is practically the same in {t['a']} ({fmt(t['mean_a'])}) and {t['b']} ({fmt(t['mean_b'])})."
        ctx.finding(txt, t, "high" if clear else "medium", stage="comparison")
        if t["additive"] and norm(t["column"]) in main and t["total_a"]:
            d = t["total_b"] - t["total_a"]
            vol = (t["rows_b"] - t["rows_a"]) * t["mean_a"]
            ctx.finding(f"Total {t['column']}: {t['b']} has {fmt(t['total_b'])} and {t['a']} has {fmt(t['total_a'])}, a gap of {fmt(d)}. "
                        f"The number of rows explains {fmt(vol)} and the average per row {fmt(d - vol)}.",
                        {"total_a": t["total_a"], "total_b": t["total_b"], "gap": d, "volume_effect": vol, "value_effect": d - vol},
                        "high" if same_span else "medium", None if same_span else "The datasets do not cover the same dates.", "comparison")
    for k in [k for k in nums if norm(k) in main][:2]:
        ctx.chart("bar", f"Average {alias[names[0]][k]} by dataset", "", labels=names, values=[D[n][alias[n][k]].astype(float).mean() for n in names], unit="")
    for k in cats[:6]:
        col = alias[names[0]][k]
        sh = pd.DataFrame({n: D[n][alias[n][k]].map(lab, na_action="ignore").value_counts(normalize=True) for n in names}).fillna(0)
        if len(sh) > 50 or (sh > 0).all(axis=1).sum() == 0:
            continue
        gap = (sh.max(axis=1) - sh.min(axis=1)).sort_values(ascending=False)
        c = gap.index[0]
        only = {n: sh.index[(sh[n] > 0) & (sh.drop(columns=n) == 0).all(axis=1)].tolist()[:5] for n in names}
        if gap.iloc[0] >= .03 or any(only.values()):
            ctx.finding(f"The mix of {col} differs most for {c}: " + ", ".join(f"{pct(sh.loc[c, n])} of rows in {n}" for n in names) + "."
                        + "".join(f" Only in {n}: {', '.join(v)}." for n, v in only.items() if v),
                        {"value": c, "shares": sh.loc[c].to_dict(), "only_in": only}, "medium", stage="comparison")
        ctx.table(f"Share of rows by {col}", [col, *names], [[i, *[pct(r[n]) for n in names]] for i, r in sh.head(20).iterrows()])
    for a, b in combinations(names, 2):
        for k in [k for k in alias[a] if k in alias[b]]:
            ca, cb = alias[a][k], alias[b][k]
            if "id" in (role(a, k), role(b, k)):
                x, y = set(D[a][ca].dropna().map(lab)), set(D[b][cb].dropna().map(lab))
                if x and y and not (counter(x) and counter(y)) and len(x & y) / min(len(x), len(y)) > .3:
                    ctx.finding(f"{a} and {b} may be joinable on {ca}: {len(x & y):,} values match, {pct(len(x & y) / len(x))} of {a} and {pct(len(x & y) / len(y))} of {b}.",
                                {"column": ca, "matches": len(x & y), "share_a": len(x & y) / len(x), "share_b": len(x & y) / len(y)}, "medium", "If both sides number their records from the same start, matches can be coincidence. Check a few before joining.", "comparison")
    ctx.out["status"] = "done"
    write_json(run_dir / "comparison" / "results" / "comparison.json", ctx.out)
    return ctx.out
