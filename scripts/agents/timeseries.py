from pacore import *
from scipy import stats

META = {"id": "timeseries", "title": "Time Series Agent", "tier": "specialized", "stage": "descriptive",
        "after": ["cleaner"], "does": "Trend, seasonality and unusual periods."}


def applies(p, cfg):
    why = unmet([(cfg.get("time"), "There is no date column"), (cfg.get("target"), "No main measure was found"), (p["rows"] >= 8, f"Only {p['rows']} rows; at least 8 are needed")])
    return not why, why or f"{cfg['target']} can be followed over {cfg['time']}"


def run(ctx):
    freq = ctx.cfg.get("freq") or pick_freq(ctx.df[ctx.time])
    if not freq:
        return ctx.caveat("All dates are the same, so there is no time trend.")
    t, a, name = ctx.target, ctx.agg(ctx.target), FREQ_NAME[freq]
    s, info = period_table(ctx.df, ctx.time, t, a, freq)
    ctx.out["data"] = {**info, "periods": [str(i) for i in s.index], "values": s.values}
    if len(s) < 4:
        return ctx.caveat(f"Only {len(s)} complete {name}(s); too few to describe a trend.")
    if info["excluded_partial"]:
        ctx.caveat(f"Incomplete {name}(s) {', '.join(info['excluded_partial'])} left out of trends, because partial data looks like a drop.")
    if info["missed"]:
        ctx.caveat(f"Every {t} is {MISSED} in {', '.join(info['missed'][:6])}. Trends use only the longest stretch without such a {name}.")
    if info["filled_gaps"]:
        ctx.caveat(f"{info['filled_gaps']} {name}(s) had no data and were {'counted as zero' if a == 'sum' else 'interpolated'}.")
    rate = ctx.cols[t]["role"] == "binary"
    sh = lambda v: pct(v) if rate else fmt(v, ctx.unit(t))
    x, v, m = np.arange(len(s)), s.values.astype(float), SEASON[freq]
    slope, icpt, *_ = stats.theilslopes(v, x)
    seasonal, strength, sp = np.zeros(len(v)), 0.0, 1.0
    if m > 1 and len(v) >= 2 * m + 2 and freq != "W":
        pos = np.array([i.month if freq == "M" else i.quarter if freq == "Q" else i.dayofweek for i in s.index])
        res = v - (icpt + slope * x)
        means = {k: res[pos == k].mean() for k in np.unique(pos)}
        seasonal = np.array([means[k] for k in pos])
        ss, rs, k = ((seasonal - res.mean()) ** 2).sum(), ((res - seasonal) ** 2).sum(), len(means)
        if rs > 0 and len(v) > k + 1:
            strength = ss / (ss + rs)
            sp = float(stats.f.sf((ss / (k - 1)) / (rs / (len(v) - k - 1)), k - 1, len(v) - k - 1))
        if sp < 0.01 and strength > 0.3:
            slope, icpt, *_ = stats.theilslopes(v - seasonal, x)
            names = {"M": ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                           "November", "December"], "Q": ["", "Q1", "Q2", "Q3", "Q4"],
                     "D": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}[freq]
            hi, lo = max(means, key=means.get), min(means, key=means.get)
            ctx.finding(f"{t} is seasonal: {names[hi]} runs highest and {names[lo]} lowest, and season explains "
                        f"{pct(strength)} of the movement around the trend.",
                        {"high": names[hi], "high_effect": means[hi], "low": names[lo], "low_effect": means[lo],
                         "strength": strength, "p": sp}, "high" if len(v) >= 3 * m else "medium", stage="descriptive")
        else:
            seasonal = np.zeros(len(v))
    tau, p = stats.kendalltau(x, v - seasonal)
    fitted = icpt + slope * x
    base = fitted[0] if abs(fitted[0]) > 1e-9 else np.mean(v)
    change = (fitted[-1] - fitted[0]) / abs(base) if base else None
    if p < 0.05 and abs(tau) > 0.15:
        ctx.finding(f"{t} trends {'up' if slope > 0 else 'down'} by about {sh(abs(slope))} per {name}, a "
                    f"{pct(abs(change)) if change is not None else '-'} move from {s.index[0]} to {s.index[-1]}.",
                    {"slope": slope, "change": change, "from": s.index[0], "to": s.index[-1], "tau": tau, "p": p,
                     "periods": len(v)}, "high" if len(v) >= 12 else "medium", stage="descriptive")
    else:
        ctx.finding(f"{t} shows no reliable upward or downward trend over all {len(v)} complete {name}s together. Recent changes can still be real; see why it happened.",
                    {"tau": tau, "p": p, "periods": len(v)}, "medium", stage="descriptive")
    resid = v - fitted - seasonal
    mad = np.median(np.abs(resid - np.median(resid))) * 1.4826
    odd = [i for i in range(len(v)) if mad > 0 and abs(resid[i] - np.median(resid)) > 3.5 * mad] if len(v) >= 10 else []
    for i in sorted(odd, key=lambda i: -abs(resid[i]))[:3]:
        exp = fitted[i] + seasonal[i]
        ctx.finding(f"{s.index[i]} was unusually {'high' if resid[i] > 0 else 'low'}: {sh(v[i])} against about {sh(exp)} expected.",
                    {"period": s.index[i], "actual": v[i], "expected": exp, "difference": v[i] - exp}, "medium",
                    "The data show that it happened, not why.", "descriptive")
    k = 100 if rate else 1
    ctx.chart("line", f"{t} by {name}", "Dashed line shows the underlying trend; dots mark unusual " + name + "s" if odd
              else "Dashed line shows the underlying trend", x=[str(i) for i in s.index], unit="%" if rate else ctx.unit(t),
              series=[{"name": t, "values": v * k}, {"name": "Trend", "values": fitted * k, "ref": True}], marks=odd)
