from pacore import *
from itertools import combinations
from scipy import stats

META = {"id": "inference", "title": "Statistics Agent", "tier": "specialized", "stage": "descriptive", "after": ["cleaner"],
        "does": "SPSS-style statistics: descriptives, frequencies, cross-tabulations, correlations and tests with effect sizes."}
PAIR = re.compile(r"^(.+?)\s*(~|\*|<>)\s*(.+)$")


def applies(p, cfg):
    if cfg.get("tests"):
        return True, "You asked for specific tests"
    if p["rows"] < 20 or not (p["measures"] or p["dimensions"]):
        return False, "Too few rows, or nothing to test"
    if "spss" in p["source"]:
        return True, "SPSS data usually calls for frequencies, cross-tabulations and tests"
    return "statistics" in cfg["goals"] or cfg["depth"] == "deep", "Statistical tests were asked for" if "statistics" in cfg["goals"] else \
        "Deep analysis includes tests" if cfg["depth"] == "deep" else "Runs for SPSS files, deep analysis or the statistics goal"


def pv(p):
    return "< .001" if p < .001 else f"{p:.3f}"


def size_word(v, small, medium, large):
    v = abs(v)
    return "large" if v >= large else "moderate" if v >= medium else "small" if v >= small else "negligible"


def welch_anova(G):
    """Compares three or more averages without assuming equal spread."""
    n, m, w = (np.array([f(g) for g in G], float) for f in (len, np.mean, lambda g: len(g) / np.var(g, ddof=1)))
    k, W = len(G), w.sum()
    c = (w * m).sum() / W
    h = ((1 - w / W) ** 2 / (n - 1)).sum()
    F = ((w * (m - c) ** 2).sum() / (k - 1)) / (1 + 2 * (k - 2) / (k * k - 1) * h)
    d2 = (k * k - 1) / (3 * h)
    return F, k - 1, d2, float(stats.f.sf(F, k - 1, d2))


def holm(ps):
    out, top = [0.0] * len(ps), 0.0
    for r, i in enumerate(sorted(range(len(ps)), key=lambda i: ps[i])):
        top = max(top, min(1.0, ps[i] * (len(ps) - r)))
        out[i] = top
    return out


def compare_groups(y, key, ranks):
    """y by group. Averages by default; rank tests for ordered answers and for small, skewed groups."""
    ok = y.notna() & key.notna()
    G = {k: v.to_numpy(float) for k, v in y[ok].groupby(key[ok]) if len(v) >= 5}
    if len(G) < 2 or y[ok].nunique() < 2:
        return None
    names, V = list(G), list(G.values())
    N = sum(map(len, V))
    skewed = max((abs(stats.skew(v)) for v in V if np.ptp(v) > 0), default=0)
    ranks = ranks or (min(map(len, V)) < 30 and skewed > 1) or any(np.ptp(v) == 0 for v in V)
    out = {"groups": {k: {"n": len(v), "mean": v.mean(), "median": np.median(v), "sd": v.std(ddof=1)} for k, v in G.items()}, "rows": N, "ranks": ranks}
    if len(V) == 2:
        a, b = V
        u = stats.mannwhitneyu(a, b)
        out["rank_p"], rb = float(u.pvalue), 2 * float(u.statistic) / (len(a) * len(b)) - 1
        if ranks:
            return {**out, "test": "Mann-Whitney U", "stat": float(u.statistic), "p": float(u.pvalue), "effect": rb, "effect_name": "rank-biserial r", "size": size_word(rb, .1, .3, .5)}
        t = stats.ttest_ind(a, b, equal_var=False)
        se2 = [x.var(ddof=1) / len(x) for x in V]
        df, d = float(t.df), a.mean() - b.mean()
        half = stats.t.ppf(.975, df) * math.sqrt(sum(se2))
        sp = math.sqrt(((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (N - 2))
        g = d / sp * (1 - 3 / (4 * N - 9))
        return {**out, "test": "Welch t-test", "stat": float(t.statistic), "df": df, "p": float(t.pvalue), "difference": d, "low": d - half, "high": d + half,
                "effect": g, "effect_name": "Hedges g", "size": size_word(g, .2, .5, .8)}
    kw = stats.kruskal(*V)
    out["rank_p"] = float(kw.pvalue)
    pairs = list(combinations(range(len(V)), 2))
    one = lambda i, j: float((stats.mannwhitneyu(V[i], V[j]) if ranks else stats.ttest_ind(V[i], V[j], equal_var=False)).pvalue)
    if len(pairs) <= 45:
        adj = holm([one(i, j) for i, j in pairs])
        out["pairs"] = [{"a": names[i], "b": names[j], "p": q} for (i, j), q in zip(pairs, adj)]
    if ranks:
        e = max(0.0, (float(kw.statistic) - len(V) + 1) / (N - len(V)))
        return {**out, "test": "Kruskal-Wallis", "stat": float(kw.statistic), "df": len(V) - 1, "p": float(kw.pvalue), "effect": e, "effect_name": "epsilon squared", "size": size_word(e, .01, .06, .14)}
    F, d1, d2, p = welch_anova(V)
    allv = np.concatenate(V)
    eta = sum(len(v) * (v.mean() - allv.mean()) ** 2 for v in V) / ((allv - allv.mean()) ** 2).sum()
    return {**out, "test": "Welch ANOVA", "stat": F, "df": d1, "df2": d2, "p": p, "effect": eta, "effect_name": "eta squared", "size": size_word(eta, .01, .06, .14)}


def crosstab(a, b):
    t = pd.crosstab(a, b)
    t = t.loc[t.sum(axis=1) > 0, t.sum() > 0]
    if min(t.shape) < 2:
        return None
    chi, p, df, exp = stats.chi2_contingency(t, correction=False)
    n = t.to_numpy().sum()
    v = math.sqrt(chi / (n * (min(t.shape) - 1)))
    thin = float((exp < 5).mean())
    out = {"table": t, "test": "Chi-square", "stat": float(chi), "df": int(df), "p": float(p), "effect": v, "effect_name": "Cramer's V", "rows": int(n), "thin": thin,
           "size": size_word(v, .1, .3, .5)}
    if t.shape == (2, 2) and exp.min() < 5:
        out.update(test="Fisher exact", stat=None, p=float(stats.fisher_exact(t.to_numpy())[1]), thin=0.0)
    return out


class Job:
    def __init__(self, ctx):
        self.ctx, self.keys = ctx, {}

    def key(self, c):
        if c not in self.keys:
            self.keys[c] = self.ctx.df[c].map(lab, na_action="ignore")
        return self.keys[c]

    def levels(self, c):
        k = self.key(c)
        have = list(k.value_counts().index)
        o = self.ctx.order(c)
        if not o and all(re.fullmatch(r"-?\d+(\.\d+)?", str(v)) for v in have):
            o = sorted(have, key=float)
        return [v for v in o if v in have] + [v for v in have if v not in o] if o else have

    def ordinal(self, c):
        return self.ctx.cols[c].get("level") == "ordinal"

    def values(self, c):
        """Numbers to test: the measure itself, or the position of an ordered answer."""
        if self.ordinal(c):
            pos = {v: i + 1 for i, v in enumerate(self.levels(c))}
            return self.key(c).map(pos).astype(float)
        return self.ctx.num(c)

    def numeric(self, c):
        return self.ctx.cols[c]["role"] in ("measure", "binary") or self.ordinal(c)


def run(ctx):
    J, dims = Job(ctx), ctx.dims
    ms = [c for c in dict.fromkeys(([ctx.target] if ctx.target else []) + ctx.measures) if ctx.cols[c]["role"] == "measure"][:12]
    ctx.out["data"] = {"tests": []}
    asked = ctx.cfg.get("tests")
    if ms:
        rows = []
        for c in ms:
            s = ctx.num(c).dropna()
            if len(s) < 3:
                continue
            half = stats.t.ppf(.975, len(s) - 1) * s.std() / math.sqrt(len(s))
            q1, q3 = np.percentile(s, [25, 75])
            flat = s.std() == 0
            rows.append([ctx.title(c), len(s), int(ctx.df[c].isna().sum()), fmt(s.mean()), f"{fmt(s.mean() - half)} to {fmt(s.mean() + half)}", fmt(s.median()), fmt(s.std()),
                         fmt(q3 - q1), "-" if flat else f"{s.skew():.2f}", "-" if flat or len(s) < 4 else f"{s.kurt():.2f}", fmt(s.min()), fmt(s.max())])
        ctx.table("Descriptive statistics", ["Variable", "Valid", "Missing", "Mean", "95% interval of the mean", "Median", "Std dev", "IQR", "Skewness", "Kurtosis", "Min", "Max"], rows)
    limit = {"quick": 3, "standard": 8}.get(ctx.depth, 20)
    for i, d in enumerate(dims[:limit]):
        k, lv = J.key(d), J.levels(d)
        n, vc = int(k.notna().sum()), k.value_counts()
        if not n:
            continue
        rows, cum = [], 0
        for v in lv[:30]:
            cum += vc[v]
            rows.append([v, int(vc[v]), pct(vc[v] / len(k)), pct(vc[v] / n), pct(cum / n)])
        if len(lv) > 30:
            rest = n - cum
            rows.append([f"Other ({len(lv) - 30})", rest, pct(rest / len(k)), pct(rest / n), "100.0%"])
        um = ctx.cols[d].get("user_missing") or {}
        for t, c in um.items():
            rows.append([f"Missing: {t}", c, pct(c / len(k)), "", ""])
        blank = len(k) - n - sum(um.values())
        if blank > 0:
            rows.append(["Missing: blank", blank, pct(blank / len(k)), "", ""])
        ctx.table(f"Frequencies: {ctx.title(d)}", ["Value", "Count", "Percent", "Valid percent", "Cumulative percent"], rows)
        if ctx.cols[d].get("order") and i < 6 and vc.max() / n < .95:
            top = vc.index[0]
            ctx.finding(f"{ctx.title(d)}: {top} is the most common answer with {pct(vc.iloc[0] / n)} of {n:,} valid answers.", {"value": top, "rows": int(vc.iloc[0]), "share": vc.iloc[0] / n, "valid": n})
    T = asked_tests(ctx, J, asked) if asked else screen(ctx, J, ms, dims)
    T = [t for t in T if t]
    for t, q in zip(T, bh_adjust([t["p"] for t in T])):
        t["adjusted_p"] = q
    T.sort(key=lambda t: (t["adjusted_p"] >= .05, -{"large": 3, "moderate": 2, "small": 1}.get(t["size"], 0), t["p"]))
    if T:
        d = lambda t: "" if t.get("df") is None else f"{t['df']:.1f}, {t['df2']:.1f}" if "df2" in t else fmt(t["df"])
        ctx.table("Statistical tests", ["Tested", "Test", "Rows", "Statistic", "df", "p", "p adjusted", "Effect size", "Strength"],
                  [[t["what"], t["test"], t["rows"], "" if t["stat"] is None else fmt(t["stat"]), d(t), pv(t["p"]), pv(t["adjusted_p"]), f"{t['effect_name']} {t['effect']:.2f}", t["size"]] for t in T[:60]])
        report(ctx, J, T, bool(asked))
    correlations(ctx, J, ms)
    ctx.out["data"]["tests"] = [{k: v for k, v in t.items() if k not in ("table", "groups", "pairs")} for t in T]


def screen(ctx, J, ms, dims):
    """Main measure and ordered answers against each breakdown, then breakdowns against each other."""
    heads = ([ctx.target] if ctx.target in ms else ms[:1]) + ([m for m in ms if m != ctx.target][:4] if ctx.depth == "deep" else []) + [d for d in dims if J.ordinal(d)]
    groups = [d for d in dims if len(J.levels(d)) <= 12]
    out = [group_test(J, y, g) for y in heads for g in groups if y != g and not (J.ordinal(y) and J.ordinal(g) and heads.index(y) > heads.index(g) if g in heads else False)]
    done = {frozenset((t["y"], t["by"])) for t in out if t}
    pairs = [(a, b) for a, b in combinations(groups, 2) if frozenset((a, b)) not in done]
    return out + [cross_test(J, a, b) for a, b in pairs[:{"quick": 3, "standard": 15}.get(ctx.depth, 45)]]


def group_test(J, y, g):
    r = compare_groups(J.values(y), J.key(g), J.ordinal(y) and J.ctx.cols[y]["role"] != "measure")
    return r and {**r, "kind": "groups", "y": y, "by": g, "what": f"{y} by {g}"}


def cross_test(J, a, b):
    r = crosstab(J.key(a), J.key(b))
    return r and {**r, "kind": "cross", "y": a, "by": b, "what": f"{a} * {b}"}


def paired_test(J, a, b):
    x = pd.DataFrame({"a": J.values(a), "b": J.values(b)}).dropna()
    if len(x) < 5 or (d := x.b - x.a).std() == 0:
        return None
    ranks = J.ordinal(a) or (len(d) < 30 and abs(d.skew()) > 1)
    half = stats.t.ppf(.975, len(d) - 1) * d.std() / math.sqrt(len(d))
    t, dz = (stats.wilcoxon(x.b, x.a) if ranks else stats.ttest_rel(x.b, x.a)), d.mean() / d.std()
    return {"kind": "paired", "y": a, "by": b, "what": f"{a} <> {b}", "test": "Wilcoxon signed-rank" if ranks else "Paired t-test", "stat": float(t.statistic),
            "df": None if ranks else len(d) - 1, "p": float(t.pvalue), "effect": dz, "effect_name": "Cohen dz", "size": size_word(dz, .2, .5, .8), "rows": len(d),
            "mean_a": x.a.mean(), "mean_b": x.b.mean(), "difference": d.mean(), "low": d.mean() - half, "high": d.mean() + half}


def asked_tests(ctx, J, asked):
    out = []
    for a, op, b in asked:
        try:
            if op == "<>":
                r = paired_test(J, a, b) if J.numeric(a) and J.numeric(b) else None
            elif op == "*" or not J.numeric(a):
                r = cross_test(J, a, b)
            else:
                r = group_test(J, a, b)
        except ValueError:
            r = None
        if not r:
            ctx.caveat(f"The test {a} {op} {b} could not run: too few rows, only one group, or columns of the wrong kind.")
        out.append(r)
    return out


def report(ctx, J, T, asked):
    clear = [t for t in T if t["adjusted_p"] < .05 and t["size"] != "negligible"]
    if not asked:
        ctx.finding(f"{len(T)} statistical tests were run and {len(clear)} show a clear difference or link after correcting for the number of tests.",
                    {"tests": len(T), "clear": len(clear)}, "high" if clear else "medium")
    for t in (T if asked else clear)[:10]:
        sig, y, g = t["adjusted_p"] < .05, ctx.title(t["y"]), ctx.title(t["by"])
        ev = {k: v for k, v in t.items() if k not in ("table", "pairs", "ranks", "kind", "what")}
        tail = f" ({t['test']}, p {pv(t['adjusted_p'])}, {t['effect_name']} {t['effect']:.2f}, {t['size']} effect)."
        note = "This shows a difference, not its cause."
        if t["kind"] == "cross":
            if t["thin"] > .2:
                note = f"{pct(t['thin'], 0)} of the cells expect fewer than 5 rows, so the chi-square result is unreliable. Merge small groups first."
            share = t["table"].div(t["table"].sum(axis=1), axis=0)[t["table"].sum(axis=1) >= 10]
            c = (share.max() - share.min()).idxmax() if len(share) > 1 else None
            if sig and c is not None:
                hi, lo = share[c].idxmax(), share[c].idxmin()
                ev.update(answer=c, highest=hi, highest_share=share.loc[hi, c], lowest=lo, lowest_share=share.loc[lo, c])
                txt = f"{y} and {g} are linked: {c} is {pct(share.loc[hi, c])} where {t['y']} = {hi} but {pct(share.loc[lo, c])} where {t['y']} = {lo}"
            else:
                txt = f"{y} and {g} show {'a' if sig else 'no clear'} link"
            tab = t["table"].reindex(index=[v for v in J.levels(t["y"]) if v in t["table"].index], columns=[v for v in J.levels(t["by"]) if v in t["table"].columns])
            if tab.shape[0] <= 25 and tab.shape[1] <= 12:
                rowp = tab.div(tab.sum(axis=1), axis=0)
                ctx.table(f"Cross-tabulation: {t['y']} by {t['by']} (count and row %)", [t["y"], *tab.columns, "Total"],
                          [[i, *[f"{int(tab.loc[i, k])} ({pct(rowp.loc[i, k])})" for k in tab.columns], int(tab.loc[i].sum())] for i in tab.index] +
                          [["Total", *[f"{int(tab[k].sum())} ({pct(tab[k].sum() / tab.to_numpy().sum())})" for k in tab.columns], int(tab.to_numpy().sum())]])
                if sig:
                    ctx.chart("matrix", f"{ctx.title(t['by'])} within each {ctx.title(t['y'])}", "Row percentages: each row adds up to 100%", rows=list(tab.index), cols=list(tab.columns),
                              matrix=(100 * rowp).round(1).values, unit="%")
        elif t["kind"] == "paired":
            txt = f"{ctx.title(t['by'])} averages {fmt(t['mean_b'])} and {y} {fmt(t['mean_a'])}, " + \
                  (f"a clear difference of {fmt(t['difference'])} (likely between {fmt(t['low'])} and {fmt(t['high'])})" if sig else "with no clear difference")
        else:
            stat = "median" if t["ranks"] and not J.ordinal(t["y"]) else "mean"
            G = t["groups"]
            hi, lo = (f(G, key=lambda k: G[k][stat]) for f in (max, min))
            word = "average position" if J.ordinal(t["y"]) else "median" if stat == "median" else "average"
            if sig:
                txt = f"{y} differs by {g}: {word} {fmt(G[hi][stat])} for {hi} against {fmt(G[lo][stat])} for {lo}"
                if "low" in t:
                    a, b = sorted((abs(t["low"]), abs(t["high"]))) if t["low"] * t["high"] > 0 else (t["low"], t["high"])
                    ev.update(gap_low=a, gap_high=b)
                    txt += f", a gap likely between {fmt(a)} and {fmt(b)}"
            else:
                txt = f"{y} does not clearly differ by {g}"
            if J.ordinal(t["y"]):
                note = f"Answers are ranked from 1 ({J.levels(t['y'])[0]}) to {len(J.levels(t['y']))} ({J.levels(t['y'])[-1]}). " + note
            if sig and t.get("pairs"):
                ctx.table(f"Pairwise comparison: {t['y']} by {t['by']}", ["Group", "Compared with", "p (Holm)", "Clear?"], [[q["a"], q["b"], pv(q["p"]), "Yes" if q["p"] < .05 else "No"] for q in t["pairs"][:45]])
            if len(G) <= 12:
                boxplot(ctx, J, t["y"], t["by"])
        ctx.finding(txt + tail, ev, "low" if t.get("thin", 0) > .2 else "high" if sig and t["size"] in ("moderate", "large") else "medium", note, "diagnostic")


def boxplot(ctx, J, y, g):
    if sum(c["type"] == "box" for c in ctx.out["charts"]) >= 4:
        return
    v, k, boxes, names = J.values(y), J.key(g), [], []
    for name in J.levels(g):
        s = v[k == name].dropna()
        if len(s) >= 5:
            q1, m, q3 = np.percentile(s, [25, 50, 75])
            core = s[(s >= q1 - 1.5 * (q3 - q1)) & (s <= q3 + 1.5 * (q3 - q1))]
            boxes.append([core.min(), q1, m, q3, core.max(), len(s), int(len(s) - len(core))])
            names.append(name)
    if len(boxes) > 1:
        ctx.chart("box", f"{ctx.title(y)} by {ctx.title(g)}", "Box: middle half of the rows. Line: median. Whiskers leave out unusual values." +
                  (f" 1 = {J.levels(y)[0]}, {len(J.levels(y))} = {J.levels(y)[-1]}." if J.ordinal(y) else ""), labels=names, boxes=boxes, unit=ctx.unit(y))


def correlations(ctx, J, ms):
    cols = ms + [d for d in ctx.dims if J.ordinal(d)]
    if len(cols) < 2:
        return
    X, res = pd.DataFrame({c: J.values(c) for c in cols}), []
    for a, b in combinations(cols, 2):
        x = X[[a, b]].dropna()
        if len(x) >= 10 and x[a].nunique() > 1 and x[b].nunique() > 1:
            r, s = stats.pearsonr(x[a], x[b]), stats.spearmanr(x[a], x[b])
            res.append([a, b, len(x), float(r.statistic), float(r.pvalue), float(s.statistic), float(s.pvalue)])
    if not res:
        return
    adj = bh_adjust([r[6] for r in res])
    order = sorted(range(len(res)), key=lambda i: -abs(res[i][5]))
    ctx.table("Correlations", ["Variable", "With", "Rows", "Pearson r", "p", "Spearman rho", "p", "Spearman p adjusted"],
              [[ctx.title(res[i][0]), ctx.title(res[i][1]), res[i][2], f"{res[i][3]:.3f}", pv(res[i][4]), f"{res[i][5]:.3f}", pv(res[i][6]), pv(adj[i])] for i in order[:60]])
    mech = mechanical_columns(ctx.df, ctx.target, ctx.measures) if ctx.target in ms else {}
    drawn = 0
    for i in order:
        a, b, n, r, _, rho, _ = res[i]
        if drawn == 2 or adj[i] >= .05 or abs(rho) < .2:
            break
        if J.ordinal(a) or J.ordinal(b) or (ctx.target in (a, b) and (a if b == ctx.target else b) in mech):
            continue
        x = X[[b, a]].dropna()
        x = x.sample(600, random_state=0) if len(x) > 600 else x
        ctx.chart("scatter", f"{ctx.title(a)} against {ctx.title(b)}", f"Spearman {rho:.2f}, Pearson {r:.2f}" + (f". 600 of {n:,} rows drawn." if n > 600 else ""),
                  x=x[b].values, y=x[a].values, xlabel=b, ylabel=a, unit=ctx.unit(a), xunit=ctx.unit(b))
        ctx.finding(f"{ctx.title(a)} and {ctx.title(b)} {'rise together' if rho > 0 else 'move in opposite directions'} (Spearman {rho:.2f}, Pearson {r:.2f}, p {pv(adj[i])}).",
                    {"spearman": rho, "pearson": r, "adjusted_p": adj[i], "rows": n}, "high" if abs(rho) >= .5 else "medium", "Correlation does not show which one causes the other.")
        drawn += 1
