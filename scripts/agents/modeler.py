from pacore import *
from scipy import optimize, stats

META = {"id": "modeler", "title": "Predictive Modelling Agent", "tier": "specialized", "stage": "predictive", "after": ["cleaner"],
        "does": "Predicts the target for a single row from its other columns, and tests whether that beats guessing."}


def applies(p, cfg):
    t = cfg.get("target")
    if "predictive" not in cfg["goals"]:
        return False, "Not among the goals"
    k = len([c for c in p["measures"] + p["dimensions"] if c != t])
    why = unmet([(t, "No main measure was found to predict"), (p["rows"] >= 150, f"Only {p['rows']} rows; at least 150 are needed to train and test a model"),
                 (k >= 2, f"Only {k} usable column(s) to predict from; at least 2 are needed")])
    return not why, why or "Enough rows and columns to learn from"


def design(df, nums, cats, fit):
    """Numeric + one-hot matrix; medians, scales and levels are learned on training rows only."""
    parts, owner = [], []
    for c in nums:
        x = df[c].astype(float)
        med, sd = x[fit].median(), x[fit].std()
        med = 0.0 if not np.isfinite(med) else med
        parts.append(((x.fillna(med) - med) / (sd if sd and np.isfinite(sd) else 1)).clip(-6, 6).to_numpy())
        owner.append(c)
        if x[fit].isna().mean() > .02:
            parts.append(x.isna().astype(float).to_numpy())
            owner.append(c)
    for c in cats:
        k = with_missed(df[c])
        vc = k[fit].value_counts()
        for lv in vc[vc >= 10].index[:20]:
            parts.append((k == lv).astype(float).to_numpy())
            owner.append(c)
    return np.column_stack(parts), np.array(owner)


def sig(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def linear(X, y, al, clf):
    Z = np.column_stack([np.ones(len(X)), X])
    pen = np.r_[0, np.repeat(al, X.shape[1])]
    if not clf:
        b = np.linalg.solve(Z.T @ Z + np.diag(pen + 1e-8), Z.T @ y)
        return lambda Q: b[0] + Q @ b[1:]
    def loss(b):
        z = Z @ b
        return np.logaddexp(0, z).sum() - y @ z + .5 * (pen * b * b).sum(), Z.T @ (sig(z) - y) + pen * b
    b = optimize.minimize(loss, np.zeros(Z.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 200}).x
    return lambda Q: sig(b[0] + Q @ b[1:])


def boosted(X, y, Xv, yv, clf, rounds=250, lr=.1):
    """Gradient-boosted one-split trees: catches thresholds and curves a line misses."""
    cuts = [np.unique(np.quantile(X[:, j], np.linspace(.04, .96, 24))) for j in range(X.shape[1])]
    masks = [(j, c, X[:, j] <= c) for j, cs in enumerate(cuts) for c in cs]
    masks = [(j, c, L) for j, c, L in masks if 10 <= L.sum() <= len(X) - 10]
    if not masks:
        return None
    L = np.array([m[2] for m in masks], dtype=float)
    nL, nR = L.sum(1), len(X) - L.sum(1)
    base = float(np.log(np.clip(y.mean(), .001, .999) / (1 - np.clip(y.mean(), .001, .999)))) if clf else float(y.mean())
    F, Fv, trees, best = np.full(len(X), base), np.full(len(Xv), base), [], (np.inf, 0)
    for r in range(rounds):
        g = y - (sig(F) if clf else F)
        sL = L @ g
        sR = g.sum() - sL
        i = int(np.argmax(sL ** 2 / nL + sR ** 2 / nR))
        j, c, _ = masks[i]
        scale = 4 if clf else 1
        a, b = lr * scale * sL[i] / nL[i], lr * scale * sR[i] / nR[i]
        F += np.where(X[:, j] <= c, a, b)
        Fv += np.where(Xv[:, j] <= c, a, b)
        trees.append((j, c, a, b))
        e = np.logaddexp(0, Fv).sum() - yv @ Fv if clf else ((yv - Fv) ** 2).sum()
        if e < best[0] - 1e-9:
            best = (e, r + 1)
        elif r + 1 - best[1] > 25:
            break
    keep = trees[:best[1]]
    def predict(Q):
        z = np.full(len(Q), base)
        for j, c, a, b in keep:
            z += np.where(Q[:, j] <= c, a, b)
        return sig(z) if clf else z
    return predict


def auc(y, p):
    n1 = y.sum()
    n0 = len(y) - n1
    return float((stats.rankdata(p)[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else float("nan")


def gives_away(df, t, nums, cats):
    """Columns that already hold a yes/no answer: one side of a cut, or a few labels, contains half or more of the rarer outcome and
    almost nothing else, far beyond chance. "Purchases this month" does this for "active this month". A model would only repeat it."""
    y = df[t].astype(float)
    rare = y if y.mean() <= .5 else 1 - y
    share, total, out = rare.mean(), rare.sum(), {}
    if not 0 < share < 1:
        return out
    chance = lambda n: n * np.log(share)                      # log of the chance that n rows are all of the rarer outcome
    def pure(part):
        n = int(part.sum())
        return n >= 10 and rare[part].mean() >= .98 and rare[part].sum() >= .5 * total and chance(n) < np.log(1e-6)
    for c in nums:
        x = df[c].astype(float)
        if x.nunique() > 1 and any(pure(side) for v in np.unique(np.r_[x.quantile(np.linspace(.02, .98, 49)).to_numpy(), 0]) for side in (x > v, x <= v)):
            out[c] = f"already shows {t}"
    for c in cats:
        g = rare.groupby(df[c].astype(object)).agg(["mean", "size"])
        sure = g[(g["mean"] >= .98) & (g["size"] >= 5)].index
        if len(sure) and pure(df[c].isin(sure)):
            out[c] = f"already shows {t}"
    return out


def tested(y, p, clf, k):
    """How the predictions compare with what happened, on rows the model never saw."""
    def spread(v):
        lo, hi = np.percentile(v, [.5, 99.5])
        core = v[(v >= lo) & (v <= hi)]
        n, e = np.histogram(core, bins=min(24, max(6, int(np.sqrt(len(core))))))
        return {"edges": e, "counts": n, "outside": int(len(v) - len(core))}
    if clf:
        parts = [ix for ix in np.array_split(np.argsort(p, kind="stable"), 10) if len(ix)]
        return {"kind": "yesno", "of": len(y), "tenths": [[p[ix].mean() * k, y[ix].mean() * k, len(ix)] for ix in parts], "spread": spread(p * k)}
    ix = np.random.default_rng(0).permutation(len(y))[:600]
    return {"kind": "number", "of": len(y), "actual": y[ix], "predicted": p[ix], "spread": spread(y - p), "bias": (y - p).mean()}


def run(ctx):
    t, df = ctx.target, ctx.df[ctx.df[ctx.target].notna()].reset_index(drop=True)
    clf = ctx.cols[t]["role"] == "binary"
    if len(df) > 50_000:
        df = df.sample(50_000, random_state=0).sort_index().reset_index(drop=True)
        ctx.caveat("The model was trained on a random sample of 50,000 rows.")
    mech = mechanical_columns(ctx.df, t, ctx.measures)
    if clf:
        for c in ctx.measures:
            r = df[t].astype(float).corr(df[c].astype(float))
            if np.isfinite(r) and abs(r) > .95:
                mech[c] = f"almost reveals {t}"
        known = (ctx.cfg.get("cleaning") or {}).get("accept", [])      # the user confirmed these columns
        mech.update({c: why for c, why in gives_away(df, t, [c for c in ctx.measures if c != t], [c for c in ctx.dims if c != t]).items() if c not in known})
    nums = [c for c in ctx.measures if c != t and c not in mech]
    cats = [c for c in ctx.dims if c != t and c not in mech]
    if ctx.time:
        df["(month)"] = df[ctx.time].dt.month
        df["(weekday)"] = df[ctx.time].dt.dayofweek
        cats += [c for c in ("(month)", "(weekday)") if df[c].nunique() > 1]
        df = df.sort_values(ctx.time, kind="stable").reset_index(drop=True)
        order = np.arange(len(df))
    else:
        order = np.random.default_rng(0).permutation(len(df))
    if mech:
        ctx.caveat("Not used as inputs because they give the answer away: " + ", ".join(mech) + ".")
    if not nums and not cats:
        return ctx.caveat("No usable input columns were left for a model.")
    n = len(df)
    tr, va, te = order[: int(.6 * n)], order[int(.6 * n): int(.8 * n)], order[int(.8 * n):]
    y = df[t].astype(float).to_numpy()
    if clf and min(y[ix].sum() for ix in (tr, va, te)) < 5 or clf and min((1 - y[ix]).sum() for ix in (tr, va, te)) < 5:
        return ctx.caveat(f"No model: too few examples of one {t} outcome to train and test fairly.")
    if y[tr].std() == 0 or y[te].std() == 0:
        return ctx.caveat(f"No model: {t} does not vary enough.")
    fit = np.zeros(n, bool)
    fit[tr] = True
    X, owner = design(df, nums, cats, fit)
    def loss(yy, p):
        if clf:
            p = np.clip(p, 1e-6, 1 - 1e-6)
            return float(-(yy * np.log(p) + (1 - yy) * np.log(1 - p)).mean())
        return float(((yy - p) ** 2).mean())
    cands = {f"linear ({al})": linear(X[tr], y[tr], al, clf) for al in (1, 10, 100)}
    b = boosted(X[tr], y[tr], X[va], y[va], clf)
    if b:
        cands["boosted trees"] = b
    val = {k: loss(y[va], f(X[va])) for k, f in cands.items()}
    best = min(val, key=val.get)
    f, base = cands[best], np.repeat(y[tr].mean(), len(te))
    p = f(X[te])
    gain = 1 - loss(y[te], p) / loss(y[te], base)
    how = "the most recent 20% of rows" if ctx.time else "a random 20% of rows"
    ev = {"model": best, "test_rows": len(te), "improvement": gain}
    if clf:
        ev["auc"] = auc(y[te], p)
        k = max(1, len(te) // 10)
        top = y[te][np.argsort(-p)[:k]].mean()
        ev.update(top_decile_rate=top, average_rate=y[te].mean(), lift=top / y[te].mean() if y[te].mean() else None)
        useful = ev["auc"] >= .6 and gain > .01
        text = (f"{t} can be predicted {'well' if ev['auc'] >= .8 else 'moderately'}: tested on {how}, the 10% ranked most likely had a rate of "
                f"{pct(top)} against {pct(y[te].mean())} overall (AUC {ev['auc']:.2f}, where 0.5 is guessing).") if useful else \
               f"{t} cannot be predicted usefully from these columns (AUC {ev['auc']:.2f} on {how}; 0.5 is guessing)."
    else:
        ev.update(mae=np.abs(y[te] - p).mean(), baseline_mae=np.abs(y[te] - base).mean())
        useful = gain >= .05
        text = (f"The other columns explain {pct(gain)} of the variation in {t} on {how}. The typical miss is {fmt(ev['mae'])} "
                f"against {fmt(ev['baseline_mae'])} when always guessing the average.") if useful else \
               f"{t} for a single row cannot be predicted usefully from these columns (tested on {how})."
    ctx.out["data"] = {**ev, "useful": useful, "validation_loss": val}
    ctx.out["page"] = {"test": tested(y[te], p, clf, 100 if clf else 1)}
    ctx.finding(text, ev, ("high" if gain > .3 else "medium") if useful else "medium", stage="predictive")
    if not useful:
        return
    rng, base_loss, imp = np.random.default_rng(1), loss(y[te], p), {}
    for c in dict.fromkeys(owner):
        j, ls = owner == c, []
        for _ in range(5):
            Q = X[te].copy()
            Q[:, j] = Q[rng.permutation(len(te))][:, j]
            ls.append(loss(y[te], f(Q)) - base_loss)
        imp[c] = max(0.0, float(np.mean(ls)))
    tot = sum(imp.values()) or 1
    imp = {k: v / tot for k, v in sorted(imp.items(), key=lambda x: -x[1]) if v / tot >= .01}
    if imp:
        ctx.out["data"]["importance"] = imp
        lead = list(imp.items())[:3]
        alone = lead[0][1] >= .8 and (ev.get("auc", 0) >= .9 or not clf and gain >= .8)
        ctx.finding(f"The model relies most on {', '.join(f'{k} ({pct(v, 0)})' for k, v in lead)}.",
                    {"importance": imp}, "medium", "Importance shows what helps prediction, not what causes the outcome."
                    + (f" {lead[0][0]} carries almost all of it: check that it is known before {t}, or the score means little." if alone else ""), "predictive")
        if len(imp) > 1:
            ctx.chart("bar", f"What the model uses to predict {t}", "Share of predictive power lost when each column is shuffled",
                      labels=list(imp)[:10], values=[100 * v for v in list(imp.values())[:10]], unit="%")
