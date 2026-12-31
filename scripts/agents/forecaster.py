from pacore import *

META = {"id": "forecaster", "title": "Forecasting Agent", "tier": "specialized", "stage": "predictive", "after": ["cleaner"],
        "does": "Projects the target forward, choosing the method that did best on held-back history."}


def applies(p, cfg):
    if "predictive" not in cfg["goals"]:
        return False, "Not among the goals"
    why = unmet([(cfg.get("time"), "There is no date column"), (cfg.get("target"), "No main measure was found"), (p["rows"] >= 8, f"Only {p['rows']} rows; at least 8 are needed")])
    return not why, why or "You want a view of the future and the data have dates"


def naive(v, h, m):
    return np.repeat(v[-1], h)


def average(v, h, m):
    return np.repeat(v[-min(len(v), max(m, 4)):].mean(), h)


def drift(v, h, m):
    return v[-1] + (v[-1] - v[0]) / max(len(v) - 1, 1) * np.arange(1, h + 1)


def seasonal_naive(v, h, m):
    return np.array([v[len(v) - m + i % m] for i in range(h)]) if 1 < m <= len(v) else None


def holt(v, h, m):
    if len(v) < 6:
        return None
    best = None
    for al in (.1, .3, .5, .8):
        for be in (.05, .2, .5):
            lv, tr, sse = v[0], v[1] - v[0], 0.0
            for x in v[1:]:
                f = lv + .95 * tr
                sse += (x - f) ** 2
                new = al * x + (1 - al) * f
                tr = be * (new - lv) + (1 - be) * .95 * tr
                lv = new
            if best is None or sse < best[0]:
                best = (sse, lv, tr)
    return best[1] + best[2] * np.cumsum(.95 ** np.arange(1, h + 1))


def seasonal_trend(v, h, m):
    if m <= 1 or m > 12 or len(v) < 2 * m:
        return None
    n = len(v)
    def X(t):
        return np.column_stack([t / n] + [(t % m == k).astype(float) for k in range(m)])
    T = np.arange(n)
    b = np.linalg.solve(X(T).T @ X(T) + 1e-3 * np.eye(m + 1), X(T).T @ v)
    return X(np.arange(n, n + h)) @ b


def seasonal_level(v, h, m):
    """Removes the typical seasonal shape, smooths what is left, and puts the shape back.
    Follows a recent change in level without forgetting, say, a yearly December peak."""
    if m <= 1 or m > 12 or len(v) < 2 * m:
        return None
    n, mult = len(v), (v > 0).all()
    cycles = [v[e - m:e] for e in range(n, m - 1, -m)]           # whole cycles, newest first
    rel = np.array([(c / c.mean() if mult else c - c.mean()) for c in cycles])
    one = 1.0 if mult else 0.0
    shape = one + (rel.mean(axis=0) - one) * len(rel) / (len(rel) + .5)      # pulled to neutral when history is short
    at = np.array([shape[(i - n) % m] for i in range(n + h)])
    flat = v / at[:n] if mult else v - at[:n]
    f = holt(flat, h, m)
    return f * at[n:] if mult else f + at[n:]


METHODS = {"last value": naive, "recent average": average, "straight-line drift": drift,
           "same period last cycle": seasonal_naive, "smoothed trend": holt, "trend plus season": seasonal_trend,
           "recent level plus season": seasonal_level}


def project(v, h, m):
    """Tries every method on held-back history and projects with the best. m is the length of a season."""
    n = len(v)
    starts = list(range(max(5, n - h - 11), n - h + 1))
    if n >= 2 * m + h + 1:           # give seasonal methods two full cycles where possible
        starts = [o for o in starts if o >= 2 * m] or starts
    err = {}
    for k, f in METHODS.items():
        es = [(o, f(v[:o], h, m)) for o in starts]
        if all(p is not None for _, p in es):
            err[k] = np.array([v[o:o + h] - p for o, p in es])
    mae = {k: float(np.abs(e).mean()) for k, e in err.items()}
    best = min(mae, key=mae.get)
    if mae[best] > 0.97 * mae["last value"]:
        best = "last value"
    f = METHODS[best](v, h, m)
    sd = np.maximum.accumulate(np.sqrt((err[best] ** 2).mean(axis=0)))
    lo, hi = f - 1.28 * sd, f + 1.28 * sd
    if (v >= 0).all():
        f, lo, hi = np.maximum(f, 0), np.maximum(lo, 0), np.maximum(hi, 0)
    level = np.abs(v[-max(h, 4):]).mean() or 1
    return {"method": best, "mae": mae, "f": f, "lo": lo, "hi": hi, "tests": len(starts), "error": mae[best] / level,
            "skill": 1 - mae[best] / mae["last value"] if mae["last value"] else 0}


def past(v, h, m, method, tests):
    """What the chosen method said one period ahead, each time knowing only the periods before it."""
    at = [n for n in range(len(v) - h - tests + 1, len(v))]
    said = [METHODS[method](v[:o], 1, m) for o in at]
    return [(o, float(p[0])) for o, p in zip(at, said) if p is not None]


def run(ctx):
    freq = ctx.cfg.get("freq") or pick_freq(ctx.df[ctx.time])
    if not freq:
        return ctx.caveat("All dates are the same, so nothing can be forecast.")
    t, a, m, name = ctx.target, ctx.agg(ctx.target), SEASON[freq], FREQ_NAME[freq]
    s, info = period_table(ctx.df, ctx.time, t, a, freq)
    v = s.values.astype(float)
    n = len(v)
    if n < 8:
        return ctx.caveat(f"No forecast: only {n} complete {name}(s), and at least 8 are needed.")
    want = int(ctx.cfg.get("horizon") or {"D": 14, "W": 8, "M": 6, "Q": 4, "Y": 2}[freq])
    h = max(1, min(want, n // 3))
    if h < want:
        ctx.caveat(f"Horizon cut from {want} to {h} {name}(s): history is too short to go further.")
    r = project(v, h, m)
    best, mae, f, lo, hi = r["method"], r["mae"], r["f"], r["lo"], r["hi"]
    rate = ctx.cols[t]["role"] == "binary"
    if rate:
        f, lo, hi = np.minimum(f, 1), np.minimum(lo, 1), np.minimum(hi, 1)
    fut = [str(s.index[-1] + i + 1) for i in range(h)]
    rel, skill, starts = r["error"], r["skill"], range(r["tests"])
    sh, k = (pct if rate else lambda x: fmt(x, ctx.unit(t))), 100 if rate else 1
    ctx.out["data"] = {"freq": freq, "method": best, "backtest_mae": mae, "relative_error": rel, "skill_vs_last_value": skill,
                       "periods": fut, "forecast": f, "low": lo, "high": hi, "backtests": len(starts)}
    ctx.out["page"] = {"past": [[str(s.index[o]), v[o] * k, p * k] for o, p in past(v, h, m, best, r["tests"])]}
    pt, base = (f.sum(), v[-h:].sum()) if a == "sum" else (f.mean(), v[-h:].mean())
    head = f"{t} is projected {'at ' + sh(pt) + ' in total' if a == 'sum' else 'to average ' + sh(pt)} over the next {h} {name}(s)"
    cav = "Assumes recent patterns continue."
    if skill <= 0:
        cav += " No method clearly beat repeating the last value, so treat this as a reference line and not a real forecast."
    ctx.finding(f"{head}, against {sh(base)} in the last {h}. The first {name} ({fut[0]}) should land between {sh(lo[0])} and {sh(hi[0])}.",
                {"forecast": pt, "previous": base, "change": (pt - base) / abs(base) if base else None, "next": f[0],
                 "next_low": lo[0], "next_high": hi[0], "horizon": h, "method": best, "typical_error": rel},
                "low" if skill <= 0 or rel >= .25 else "high" if rel < .1 and skill > .1 else "medium", cav, "predictive")
    ctx.finding(f"In {len(starts)} test(s) on past data the chosen method ('{best}') missed by {pct(rel)} on average"
                + (f", {pct(skill)} better than repeating the last value." if skill > 0 else "."),
                {"method": best, "typical_error": rel, "skill": skill, "tests": len(starts), "errors": mae}, stage="predictive")
    ctx.table("Forecast", [name.capitalize(), "Expected", "Low", "High"], [[p, sh(x), sh(l), sh(u)] for p, x, l, u in zip(fut, f, lo, hi)])
    keep = min(n, max(3 * m if m > 1 else 12, 4 * h, 24))
    hist, pad = v[-keep:] * k, [None] * (keep - 1)
    ctx.chart("line", f"{t}: history and forecast", "Shaded area is the range expected about 80% of the time, from past forecast errors",
              x=[str(i) for i in s.index[-keep:]] + fut, unit="%" if rate else ctx.unit(t),
              series=[{"name": "Actual", "values": list(hist) + [None] * h},
                      {"name": "Forecast", "values": pad + [hist[-1]] + list(f * k)}],
              band={"lo": pad + [hist[-1]] + list(lo * k), "hi": pad + [hist[-1]] + list(hi * k)})
