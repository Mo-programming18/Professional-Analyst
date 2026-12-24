from pacore import *
from scipy import stats

META = {"id": "experiment", "title": "Experiment Agent", "tier": "specialized", "stage": "diagnostic", "after": ["cleaner"],
        "does": "Reads A/B tests: group balance, difference, uncertainty."}
WORDS = {"variant", "arm", "treatment", "experiment", "ab", "bucket", "cohort", "testgroup"}


def find(p):
    for c in p["dimensions"]:
        d = p["columns"][c]
        vals = {str(k).lower() for k, _ in d.get("top", [])}
        if 2 <= d["unique"] <= 4 and (set(tokens(c)) & WORDS or "control" in vals or vals == {"a", "b"}):
            return c


def applies(p, cfg):
    c = find(p)
    ok = bool(c and cfg.get("target") and c != cfg.get("target") and p["rows"] >= 40)
    return ok, f"{c} looks like test groups" if ok else "No column looks like test groups"


def run(ctx):
    g, t = find(ctx.profile), ctx.target
    key, y = ctx.df[g].map(lab, na_action="ignore"), ctx.num(t)
    ok = key.notna() & y.notna()
    G = {k: v.values for k, v in y[ok].groupby(key[ok]) if len(v) >= 10}
    if len(G) < 2:
        return ctx.caveat("Test groups are too small to compare.")
    ctl = next((k for k in G if k.lower() in ("control", "a", "baseline", "placebo", "no", "0")), max(G, key=lambda k: len(G[k])))
    n = np.array([len(v) for v in G.values()])
    srm = float(stats.chisquare(n).pvalue)
    if srm < .001:
        ctx.caveat(f"Group sizes ({', '.join(f'{k}: {len(v)}' for k, v in G.items())}) are too uneven for an equal split. "
                   "Unless another split was planned, assignment may be broken.")
    rate, others = ctx.cols[t]["role"] == "binary", [k for k in G if k != ctl]
    sh = pct if rate else (lambda x: fmt(x, ctx.unit(t)))
    for k in others:
        a, b = G[ctl], G[k]
        d, se = b.mean() - a.mean(), math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
        z = stats.norm.ppf(1 - .025 / len(others))
        lo, hi = d - z * se, d + z * se
        clear = lo > 0 or hi < 0
        ctx.finding(f"{k} {'beat' if clear and d > 0 else 'did worse than' if clear else 'was not clearly different from'} {ctl} on {t}: "
                    f"{sh(b.mean())} against {sh(a.mean())}. The true difference is likely between {sh(lo)} and {sh(hi)}.",
                    {"group": k, "control": ctl, "mean": b.mean(), "control_mean": a.mean(), "difference": d, "low": lo, "high": hi,
                     "relative": d / a.mean() if a.mean() else None, "rows": len(b), "control_rows": len(a), "clear": clear, "balance_p": srm},
                    "high" if clear and srm >= .001 else "medium",
                    "A causal reading holds only if groups were assigned at random.", "diagnostic")
    ctx.chart("bar", f"Average {t} by {g}", "", labels=list(G), values=[v.mean() * (100 if rate else 1) for v in G.values()],
              unit="%" if rate else ctx.unit(t))
