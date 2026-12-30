from pacore import *
from scipy import stats

META = {"id": "explorer", "title": "Data Exploration Agent", "tier": "core", "stage": "explore", "after": ["cleaner"],
        "does": "Maps structure, distributions, missingness and relationships between numeric columns."}


def applies(p, cfg):
    return True, "Structure and patterns come first"


def run(ctx):
    df, n = ctx.df, len(ctx.df)
    ctx.table("Columns", ["Column", "Role", "Missing", "Unique", "Typical value"],
              [[ctx.title(c), d["role"], pct(df[c].isna().mean()), int(df[c].nunique()),
                fmt(float(df[c].median()), ctx.unit(c)) if d["type"] == "number" and df[c].notna().any()
                else (MISSED if df[c].dropna().empty else str(df[c].dropna().mode().iloc[0])[:40])]
               for c, d in ctx.cols.items() if c in df])
    ms = ctx.measures[: {"quick": 6, "standard": 12}.get(ctx.depth, 20)]
    t = ctx.target if ctx.target in ctx.measures else None
    if t:
        s = ctx.num(t).dropna()
        if s.nunique() > 8:
            lo, hi = np.percentile(s, [0.5, 99.5])
            core = s[(s >= lo) & (s <= hi)]
            h, e = np.histogram(core, bins=min(30, max(8, int(np.sqrt(len(core))))))
            ctx.chart("hist", f"How {t} is distributed", "Rows per range; the most extreme 1% is not drawn",
                      edges=e, counts=h, unit=ctx.unit(t), xlabel=t)
            if s.mean() and s.median() and s.mean() / s.median() > 1.3 and s.min() >= 0:
                ctx.finding(f"{t} is skewed: the average ({fmt(s.mean())}) sits well above the typical value "
                            f"({fmt(s.median())}), so a few large rows pull the average up.",
                            {"mean": s.mean(), "median": s.median(), "ratio": s.mean() / s.median()}, stage="descriptive")
    if len(ms) >= 2 and n >= 20:
        X = df[ms].astype(float)
        r = X.corr("spearman", min_periods=20)
        mech = mechanical_columns(df, t, ctx.measures) if t else {}
        pairs = []
        for i, a in enumerate(ms):
            for b in ms[i + 1:]:
                v, k = r.loc[a, b], int(X[[a, b]].dropna().shape[0])
                if np.isfinite(v) and k > 20:
                    p = 2 * stats.t.sf(abs(v) * math.sqrt((k - 2) / max(1 - v * v, 1e-12)), k - 2)
                    pairs.append((a, b, float(v), p, k))
        adj = bh_adjust([p[3] for p in pairs])
        good = sorted([(a, b, v, q, k) for (a, b, v, _, k), q in zip(pairs, adj) if q < 0.05 and abs(v) >= 0.3],
                      key=lambda x: -abs(x[2]))
        shown = 0
        for a, b, v, q, k in good:
            known = t in (a, b) and (set((a, b)) - {t}).pop() in mech
            if known:            # price against revenue: arithmetic, not a pattern
                continue
            if shown >= 4:
                break
            shown += 1
            ctx.finding(f"{a} and {b} move {'together' if v > 0 else 'in opposite directions'} "
                        f"({'strongly' if abs(v) >= .7 else 'moderately'}, rank correlation {v:.2f}).",
                        {"correlation": v, "adjusted_p": q, "rows": k}, "high" if abs(v) >= .5 else "medium",
                        "Correlation does not show which one causes the other.", "descriptive")
        if len(ms) >= 3:
            ctx.chart("heatmap", "Which numbers move together", "Rank correlation from -1 (opposite) to 1 (together)",
                      labels=ms, matrix=r.values.round(2))
    miss = [(c, float(df[c].isna().mean())) for c in df.columns]
    for c, m in sorted(miss, key=lambda x: -x[1])[:3]:
        if m > 0.05:
            note = None
            for d in ctx.dims[:6]:           # is missingness concentrated somewhere?
                if d == c:
                    continue
                g = df[c].isna().groupby(df[d].map(lab, na_action="ignore")).agg(["mean", "size"])
                g = g[g["size"] >= 20]
                if len(g) > 1 and g["mean"].max() - g["mean"].min() > 0.2:
                    w = g["mean"].idxmax()
                    note = (f"Missing values cluster where {d} = {w} ({pct(g['mean'].max())}), so ignoring them "
                            "may bias results.")
                    break
            ctx.finding(f"{c} is missing in {pct(m)} of rows.", {"missing_share": m}, "high", note, "quality")
