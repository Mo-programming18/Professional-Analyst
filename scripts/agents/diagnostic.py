from pacore import *
from scipy import stats

META = {"id": "diagnostic", "title": "Diagnostic Analysis Agent", "tier": "specialized", "stage": "diagnostic",
        "after": ["cleaner"], "does": "Why it happened: breaks changes into their sources and ranks associated factors."}


def applies(p, cfg):
    if "diagnostic" not in cfg["goals"]:
        return False, "Not among the goals"
    why = unmet([(cfg.get("target"), "No main measure was found, so there is nothing to explain"), (p["rows"] >= 30, f"Only {p['rows']} rows; at least 30 are needed")])
    return not why, why or "You want to know why"


def run(ctx):
    changes(ctx)
    drivers(ctx)


def changes(ctx):
    df, t, a = ctx.df, ctx.target, ctx.agg(ctx.target)
    if not ctx.time:
        return
    freq = ctx.cfg.get("freq") or pick_freq(df[ctx.time])
    if not freq:
        return
    s, _ = period_table(df, ctx.time, t, a, freq)
    n = len(s)
    if n < 4:
        return
    m = SEASON[freq]
    w = m if n >= 2 * m and m > 1 else n // 2
    now, was = s.index[-w:], s.index[-2 * w:-w]
    per = df[ctx.time].dt.to_period(freq)
    y = ctx.num(t)
    A, B = per.isin(was) & y.notna(), per.isin(now) & y.notna()
    if A.sum() < 5 or B.sum() < 5:
        return
    rate = ctx.cols[t]["role"] == "binary"
    sh = lambda v: (f"{100 * v:+.1f} points" if rate else f"{'+' if v >= 0 else '-'}{fmt(abs(v), ctx.unit(t))}")
    label = f"{was[0]} to {was[-1]} vs {now[0]} to {now[-1]}"
    if a == "sum":
        v0, v1, n0, n1 = y[A].sum(), y[B].sum(), int(A.sum()), int(B.sum())
        d, m0, m1 = v1 - v0, y[A].mean(), y[B].mean()
        vol, val = (n1 - n0) * m0, n1 * (m1 - m0)
        rel = d / abs(v0) if v0 else None
        diff = s.values[-w:] - s.values[-2 * w:-w]
        test = stats.ttest_1samp(diff, 0) if w == m else stats.ttest_ind(s.values[-w:], s.values[-2 * w:-w], equal_var=False)
        p = float(test.pvalue) if w >= 3 and np.isfinite(test.pvalue) else None
        if p is not None and p >= 0.05:
            ctx.finding(f"Comparing {label}, {t} changed by {sh(d)} ({pct(rel) if rel is not None else '-'}), which is within its normal "
                        f"{FREQ_NAME[freq]}-to-{FREQ_NAME[freq]} variation. There is no reliable change to explain.",
                        {"before": v0, "after": v1, "change": d, "relative": rel, "p": p, "reliable": False}, "medium", stage="diagnostic")
            return
        main = f"{'more' if vol > 0 else 'fewer'} rows (volume)" if abs(vol) >= abs(val) else f"a different average {t} per row"
        ctx.finding(f"Comparing {label}, {t} changed by {sh(d)} ({pct(rel) if rel is not None else '-'}). Volume contributed {sh(vol)} "
                    f"and average {t} per row contributed {sh(val)}, so the main source is {main}.",
                    {"before": v0, "after": v1, "change": d, "relative": rel, "volume_effect": vol, "value_effect": val, "p": p,
                     "rows_before": n0, "rows_after": n1, "mean_before": m0, "mean_after": m1}, stage="diagnostic",
                    caveat=None if w % m == 0 or m == 1 else "The windows do not cover full seasonal cycles, so part of this may be seasonal.")
    else:
        v0, v1 = y[A].mean(), y[B].mean()
        d = v1 - v0
        p = float(stats.ttest_ind(y[A], y[B], equal_var=False).pvalue) if y[A].std() + y[B].std() > 0 else 1.0
        if p >= 0.05:
            ctx.finding(f"Comparing {label}, average {t} did not change reliably ({sh(d)}).",
                        {"before": v0, "after": v1, "change": d, "p": p}, "medium", stage="diagnostic")
            return
        ctx.finding(f"Comparing {label}, average {t} moved by {sh(d)}.",
                    {"before": v0, "after": v1, "change": d, "p": p}, stage="diagnostic")
    if not d:
        return
    best = None
    for c in [x for x in ctx.dims if x != t]:
        key = with_missed(df[c])
        g0, g1 = y[A].groupby(key[A]).agg(["sum", "mean", "count"]), y[B].groupby(key[B]).agg(["sum", "mean", "count"])
        idx = g0.index.union(g1.index)
        g0, g1 = g0.reindex(idx).fillna(0), g1.reindex(idx).fillna(0)
        if a == "sum":
            con = g1["sum"] - g0["sum"]
        else:        # mix effect + within-group effect; adds up to the total change
            w0, w1 = g0["count"] / g0["count"].sum(), g1["count"] / g1["count"].sum()
            m0 = g0["mean"].where(g0["count"] > 0, g1["mean"])
            m1 = g1["mean"].where(g1["count"] > 0, m0)
            con = (w1 - w0) * (m0 - y[A].mean()) + w1 * (m1 - m0)
        if len(con) < 2:
            continue
        base = g0["count"] / max(g0["count"].sum(), 1)
        surprise = float((con - d * base).abs().sum() / abs(d))   # departs from 'everyone moved equally'
        if best is None or surprise > best[0]:
            best = (surprise, c, con)
    if best:
        _, c, con = best
        con = con.sort_values(key=lambda s: -s.abs())
        lead, against = con[np.sign(con) == np.sign(d)], con[np.sign(con) == -np.sign(d)]
        if len(lead):
            ctx.finding(f"By {c}, {lead.index[0]} accounts for {sh(lead.iloc[0])} of the net {sh(d)} change"
                        + (f", while {against.index[0]} pulled the other way ({sh(against.iloc[0])})." if len(against) else "."),
                        {"dimension": c, "lead": lead.index[0], "lead_change": lead.iloc[0], "net_change": d,
                         "contributions": con.head(10).to_dict()}, stage="diagnostic",
                        caveat="This shows where the change sits, not what caused it.")
            if a == "sum" and lead.index[0] != MISSED:
                drill(ctx, y, per, s.index, c, lead.index[0], was, now, name=FREQ_NAME[freq])
        h = con.head(12)
        ctx.chart("bar", f"Where the change in {t} came from, by {c}", label, labels=h.index, values=h.values * (100 if rate else 1),
                  unit=" pts" if rate else ctx.unit(t), signed=True)


def drill(ctx, y, per, index, dim, seg, was, now, name):
    """Follows the main contributor one level down: size, orders or value, start date, spread.
    Only the main one, because its fall shows through in every other breakdown."""
    df, t = ctx.df, ctx.target
    inside = with_missed(df[dim]).eq(seg).fillna(False).astype(bool)
    A, B = per.isin(was) & y.notna(), per.isin(now) & y.notna()
    a, b, ra, rb = y[A & inside], y[B & inside], y[A & ~inside].sum(), y[B & ~inside].sum()
    if len(a) < 10 or a.sum() <= 0 or len(b) == 0:
        return
    ch, rest = b.sum() / a.sum() - 1, rb / ra - 1 if ra > 0 else None
    ctx.finding(f"Within {dim} = {seg}, {t} changed by {100 * ch:+.1f}%: rows went from {len(a):,} to {len(b):,} and the average per row from "
                f"{fmt(a.mean())} to {fmt(b.mean())}." + (f" Everything else together changed by {100 * rest:+.1f}%." if rest is not None else ""),
                {"segment": seg, "change": ch, "before": a.sum(), "after": b.sum(), "rows_before": len(a), "rows_after": len(b),
                 "mean_before": a.mean(), "mean_after": b.mean(), "rest_change": rest, "rest_before": ra, "rest_after": rb}, stage="diagnostic")
    v = y[inside].groupby(per[inside]).sum().reindex(index).fillna(0).to_numpy(float)[-(len(was) + len(now)):]
    idx, n = index[-len(v):], len(v)
    if n >= 10:
        def best(x):
            cs, i = np.cumsum(x), np.arange(3, n - 2)
            m1, m2 = cs[i - 1] / i, (cs[-1] - cs[i - 1]) / (n - i)
            gain = i * (n - i) / n * (m1 - m2) ** 2
            k = int(gain.argmax())
            return gain[k], int(i[k]), m1[k], m2[k]
        g, i, m1, m2 = best(v)
        rng = np.random.default_rng(0)
        p = (1 + sum(best(rng.permutation(v))[0] >= g for _ in range(999))) / 1000
        if p < .01 and m1 > 0 and abs(m2 / m1 - 1) > .15 and (m2 - m1) * ch > 0:
            ctx.finding(f"The level of {seg} shifted around {idx[i]}: about {fmt(m1)} per {name} before and {fmt(m2)} since ({100 * (m2 / m1 - 1):+.1f}%).",
                        {"start": str(idx[i]), "before": m1, "after": m2, "change": m2 / m1 - 1, "p": p}, "high" if p <= .002 else "medium",
                        f"Look for what changed around then. The exact {name} is an estimate.", "diagnostic")
            ctx.chart("line", f"{t} for {dim} = {seg}", f"Dashed line shows the level before and since {idx[i]}", x=[str(k) for k in idx], unit=ctx.unit(t),
                      series=[{"name": seg, "values": v}, {"name": "Average level", "values": [m1] * i + [m2] * (n - i), "ref": True}])
    for d in [x for x in ctx.dims if x not in (dim, t)][:3]:
        key = df[d].map(lab, na_action="ignore")
        g0, g1 = a.groupby(key).agg(["sum", "size"]), b.groupby(key).sum()
        g0 = g0[(g0["size"] >= 15) & (g0["sum"] > 0)]
        if not 2 <= len(g0) <= 12:
            continue
        r = g1.reindex(g0.index).fillna(0) / g0["sum"] - 1
        same = int((np.sign(r) == np.sign(ch)).sum())
        ctx.finding(f"Inside {seg}, {same} of {len(r)} {d} values moved the same way ({r.idxmin()} {100 * r.min():+.1f}% to {r.idxmax()} {100 * r.max():+.1f}%), so the change is "
                    + ("broad." if same == len(r) and r.max() - r.min() < .3 else f"uneven across {d}."),
                    {"dimension": d, "changes": r.to_dict(), "same_direction": same}, "medium", stage="diagnostic")


def drivers(ctx):
    df, t = ctx.df, ctx.target
    y = ctx.num(t)
    mech = mechanical_columns(df, t, ctx.measures)
    if mech:
        ctx.out["data"]["mechanical"] = mech
        ctx.caveat("Left out of the factor ranking because they define the target: "
                   + "; ".join(f"{c} ({why})" for c, why in mech.items()) + ".")
    rows = []
    for c in [x for x in ctx.dims if x != t]:
        key = df[c].map(lab, na_action="ignore")
        ok = y.notna() & key.notna()
        vc = key[ok].value_counts()
        ok &= key.isin(vc[vc >= 5].index)
        groups = [g.values for _, g in y[ok].groupby(key[ok])]
        if len(groups) < 2 or y[ok].std() == 0:
            continue
        gm = y[ok].mean()
        k, N = len(groups), int(ok.sum())
        eta = sum(len(g) * (g.mean() - gm) ** 2 for g in groups) / ((y[ok] - gm) ** 2).sum()
        eta = max(0.0, 1 - (1 - eta) * (N - 1) / max(N - k, 1))     # adjusted for group count
        rows.append([c, "group", eta, float(stats.kruskal(*groups).pvalue), N, None])
    for c in [x for x in ctx.measures if x != t and x not in mech]:
        d = pd.concat([y, ctx.num(c)], axis=1).dropna()
        if len(d) >= 30 and d.iloc[:, 1].nunique() > 2 and d.iloc[:, 0].nunique() > 1:
            r, p = stats.spearmanr(d.iloc[:, 0], d.iloc[:, 1])
            rows.append([c, "number", float(r * r), float(p), len(d), float(r)])
    if not rows:
        return
    for r, q in zip(rows, bh_adjust([r[3] for r in rows])):
        r[3] = q
    rows.sort(key=lambda r: -r[2])
    ctx.table(f"Factors associated with {t}", ["Factor", "Share of variation", "Direction", "Adjusted p", "Rows"],
              [[r[0], pct(r[2]), "-" if r[5] is None else ("higher with" if r[5] > 0 else "lower with") + f" more {r[0]}",
                "<0.001" if r[3] < .001 else f"{r[3]:.3f}", r[4]] for r in rows])
    sig = [r for r in rows if r[3] < 0.05 and r[2] >= 0.01]
    if not sig:
        ctx.finding(f"None of the {len(rows)} factors tested explains a meaningful part of row-to-row differences in {t}.",
                    {"tested": len(rows), "largest_share": rows[0][2]}, "medium", stage="diagnostic")
        return
    if len(sig) > 1:
        ctx.chart("bar", f"Factors most associated with {t}", "Share of row-to-row variation each factor accounts for on its own",
                  labels=[r[0] for r in sig[:10]], values=[100 * r[2] for r in sig[:10]], unit="%")
    for c, kind, eff, q, N, r in sig[:3]:
        how = f"groups differ and it accounts for {pct(eff)} of variation" if kind == "group" else \
              f"{t} tends to be {'higher' if r > 0 else 'lower'} when {c} is higher (rank correlation {r:.2f})"
        ctx.finding(f"{c} is associated with {t}: {how}.",
                    {"factor": c, "share_of_variation": eff, "adjusted_p": q, "rows": N, "correlation": r},
                    "high" if eff >= .06 else "medium", "A standing difference between rows, not a reason for change over time. Association only.", "diagnostic")
    nums = [r for r in sig if r[1] == "number"]
    if nums and ctx.cols[t]["role"] != "binary":        # a straight line through the strongest numeric factor
        d = pd.DataFrame({"x": ctx.num(nums[0][0]), "y": y}).dropna()
        f = stats.linregress(d.x, d.y)
        s = d.sample(min(len(d), 600), random_state=0)
        ctx.out["page"] = {"line": {"x": nums[0][0], "xunit": ctx.unit(nums[0][0]), "slope": f.slope, "intercept": f.intercept, "r2": f.rvalue ** 2,
                                    "rows": len(d), "px": s.x.tolist(), "py": s.y.tolist()}}
    if ctx.depth == "deep" and nums:       # does the relation flip inside groups?
        c, r = nums[0][0], nums[0][5]
        for g in [x for x in ctx.dims if x != t][:6]:
            d = pd.DataFrame({"y": y, "x": ctx.num(c), "g": df[g].map(lab, na_action="ignore")}).dropna()
            rs = [stats.spearmanr(k.y, k.x)[0] for _, k in d.groupby("g") if len(k) >= 30 and k.x.nunique() > 2 and k.y.nunique() > 1]
            if len(rs) >= 2 and np.median(rs) * r < 0 and abs(np.median(rs)) > 0.1:
                ctx.finding(f"The link between {c} and {t} reverses inside each {g} (typical correlation {np.median(rs):.2f} against "
                            f"{r:.2f} overall), so the overall pattern is misleading.",
                            {"overall": r, "within": float(np.median(rs)), "groups": len(rs)}, stage="diagnostic")
                break
