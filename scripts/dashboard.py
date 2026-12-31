"""Builds one interactive, offline dashboard page per dataset, with every result on that page.
Totals come from sums and counts stored per group, so any filter gives exact totals and exact
averages (never an average of averages). Histograms, box plots and scatter plots need single values:
for those, up to MAX_POINTS shuffled rows with rounded numbers are embedded, without ID or text
columns. Build with points=False to leave them out."""
import json, math
from pathlib import Path

import numpy as np
import pandas as pd

import dataquality
import rankings
from pacore import FREQ_NAME, MISSED, period_table, pick_freq, read_json, with_missed

MAX_CELLS, MAX_DIMS, MAX_VALUES, MAX_MEASURES, MAX_POINTS = 15000, 4, 20, 5, 4000


def codes_of(s, top, order=None):
    """Category numbers and labels, most frequent first or in the order the file defines; rare values are grouped as Other."""
    s = with_missed(s).astype(str)
    vc = s.value_counts()
    keep = list(vc.index[:top]) if len(vc) > top + 1 else list(vc.index)
    if order:
        keep = [v for v in order if v in keep] + [v for v in keep if v not in order]
    pos = {v: i for i, v in enumerate(keep)}
    labels = keep + ([f"Other ({len(vc) - len(keep)})"] if len(vc) > len(keep) else [])
    return s.map(lambda v: pos.get(v, len(keep))).to_numpy(), labels


def cube(run, ds, cfg, points=True):
    prof, df = read_json(run / ds / "profile.json"), pd.read_pickle(run / ds / "clean.pkl")
    if df.empty:
        raise ValueError("no rows are left after cleaning")
    cols, t, time, notes = prof["columns"], cfg.get("target"), cfg.get("time"), []
    skip = set(cfg.get("exclude", []))
    names = [c for c in dict.fromkeys(([t] if t else []) + prof["measures"]) if c in df and c not in skip][:MAX_MEASURES]
    agg = lambda c: cfg.get("agg", {}).get(c) or cols[c].get("agg", "sum")
    rate = lambda c: cols[c]["role"] == "binary"
    def title(c):
        t = cols[c].get("label")
        return f"{c} ({t if len(t) <= 40 else t[:39] + '…'})" if t and t != c else c
    measures = [{"name": title(c), "col": c, "agg": agg(c), "rate": rate(c), "unit": "%" if rate(c) else cols[c].get("unit", "")} for c in names]
    dims = [c for c in cfg.get("dimensions", []) if c in df and c != t][:MAX_DIMS]
    freq = (cfg.get("freq") or pick_freq(df[time])) if time in df and df[time].notna().any() else None
    top, asked = MAX_VALUES, freq
    while True:
        key = pd.DataFrame(index=df.index)
        labels = {}
        for d in dims:
            key[d], labels[d] = codes_of(df[d], top, cols[d].get("order"))
        if freq:
            per = df[time].dt.to_period(freq)
            first = per.min()
            key["\0p"] = per.map(lambda x: x.ordinal - first.ordinal, na_action="ignore").fillna(-1).astype(int)
        cells = len(key.drop_duplicates()) if len(key.columns) else 1
        if cells <= MAX_CELLS:
            break
        # keep filters as long as possible: longer periods first, then fewer values, then fewer filters
        if freq in ("D", "W"):
            freq = {"D": "W", "W": "M"}[freq]
        elif top > 8:
            top = 8
        elif dims:
            notes.append(f"No filter for {dims.pop()}, to keep the file small.")
        else:
            break
    vals = pd.DataFrame({"n": np.ones(len(df))}, index=df.index)
    for i, c in enumerate(names):
        v = df[c].astype(float)
        vals[f"s{i}"], vals[f"c{i}"] = v.fillna(0.0), v.notna().astype(float)
    g = vals.groupby([key[c] for c in key.columns]).sum() if len(key.columns) else vals.sum().to_frame().T
    lv = lambda i: [int(x) for x in g.index.get_level_values(i)]
    out = {"measures": measures, "dims": [{"name": title(d), "col": d, "ordered": bool(cols[d].get("order")), "values": labels[d]} for d in dims], "main": names[0] if t in names else None,
           "cells": {"n": [int(x) for x in g["n"]], "d": [lv(i) for i in range(len(dims))],
                     "s": [[float(f"{x:.13g}") for x in g[f"s{i}"]] for i in range(len(names))],
                     "c": [[int(x) for x in g[f"c{i}"]] for i in range(len(names))]},
           "rows": len(df), "notes": notes, "time": None}
    if freq:
        if freq != asked:
            notes.append(f"Shown by {FREQ_NAME[freq]} and not by {FREQ_NAME[asked]}, to keep the file small.")
        full = pd.period_range(first, per.max(), freq=first.freq)
        info = period_table(df.assign(**{"\0one": 1.0}), time, "\0one", "sum", freq)[1]
        undated = int(df[time].isna().sum())
        out["time"] = {"name": time, "word": FREQ_NAME[freq], "periods": [str(x).split("/")[0] for x in full],
                       "partial": [i for i, x in enumerate(full) if str(x) in info["excluded_partial"]]}
        out["cells"]["p"] = lv(len(dims))
        if undated:
            notes.append(f"{undated:,} row(s) have no date. They count until you choose a period.")
    reconcile(run, ds, out, df, names)
    if points and any(not rate(c) for c in names):
        pick = np.random.default_rng(0).permutation(len(df))[:MAX_POINTS]
        r3 = lambda x: None if pd.isna(x) else float(f"{x:.3g}")
        out["points"] = {"of": len(df), "d": [[int(x) for x in key[d].to_numpy()[pick]] for d in dims], "p": [int(x) for x in key["\0p"].to_numpy()[pick]] if freq else None,
                         "v": [None if rate(c) else [r3(x) for x in df[c].astype(float).to_numpy()[pick]] for c in names]}
    return out


def reconcile(run, ds, out, df, names):
    """The dashboard must agree with the checked analysis, or it is not built."""
    f = run / ds / "results" / "descriptive.json"
    totals = read_json(f)["data"].get("totals", {}) if f.exists() else {}
    for i, c in enumerate(names):
        s, n = math.fsum(out["cells"]["s"][i]), sum(out["cells"]["c"][i])
        for want in [totals[c]["value"]] if c in totals else []:
            got = s if totals[c]["agg"] == "sum" else s / max(n, 1)
            if totals[c]["agg"] == out["measures"][i]["agg"] and not math.isclose(got, want, rel_tol=1e-8, abs_tol=1e-6):
                raise ValueError(f"{c} is {got} in the dashboard but {want} in the analysis; run the analysis again")
    if sum(out["cells"]["n"]) != len(df):
        raise ValueError("rows were lost while grouping")


def cubes(run, plan, names, points=True):
    out = {}
    for ds in names:
        if ds in plan["datasets"] and (run / ds / "clean.pkl").exists():
            try:
                out[ds] = cube(run, ds, plan["datasets"][ds], points)
            except Exception as e:      # a dashboard problem must never cost the user the report
                print(f"{ds}: left out of the dashboard ({type(e).__name__}: {e})")
    return out


def shared(report_tpl):
    """Styles and chart code come from the report design, so both always look the same."""
    cut = lambda a, b: report_tpl.split(a, 1)[1].split(b, 1)[0]
    return cut("<style>", "</style>"), cut("/*shared:start*/", "/*shared:end*/")


def comparison(page, sets):
    """Which measures and breakdowns the compared datasets share, as positions in each dataset."""
    r = page["results"][0]
    s = page.get("shared") or {}
    use = [i for i, x in enumerate(sets) if x["name"] in s.get("datasets", [])]
    def match(kind, pairs):
        out = []
        for m in pairs:
            at = [next((k for k, x in enumerate(sets[i][kind]) if x["col"] == m[sets[i]["name"]]), -1) for i in use]
            if min(at, default=-1) >= 0:
                out.append({"name": sets[use[0]][kind][at[0]]["name"], "at": at})
        return out
    ms = [m for m in match("measures", s.get("measures", [])) if len({(sets[i]["measures"][k]["agg"], sets[i]["measures"][k]["rate"]) for i, k in zip(use, m["at"])}) == 1]
    return {"sets": use, "measures": ms, "dims": match("dims", s.get("dims", []))[:4], "findings": [f["statement"] for f in r["findings"]][:8], "caveats": r["caveats"]}


LIVE = {"descriptive": ("Numeric summary",), "explorer": ("Columns",), "prescriptive": ("Candidate actions",)}      # shown by the page in its own way


MORE = ("95% interval of the mean", "IQR", "Skewness", "Kurtosis")


def reason(cfg, raw, agent, ready, otherwise):
    """Whether a block can be shown, and if not, which of three reasons applies."""
    no = lambda kind, why: {"ok": False, "kind": kind, "why": why.rstrip(".") + "."}
    r = raw.get(agent)
    if r is None:
        why = next((x["why"] for x in cfg.get("skipped", []) if x["id"] == agent), None)
        if why is None:
            return no("impossible", "This analysis has not been run")
        return no("not_requested" if why in ("Not among the goals", "Left out of this plan") else "impossible", why)
    if r.get("status") == "failed":
        return no("failed", (r["error"].strip().splitlines() or ["unknown error"])[-1])
    if ready(r):
        return {"ok": True}
    return no("impossible", otherwise or (r["caveats"][-1] if r["caveats"] else "The data gave no result"))


def once(numeric, frequencies, results):
    """The statistics agent describes the same columns in more detail. Show each column once: its extra figures join the summary, and its fuller frequency tables replace the short ones."""
    stats = next((r["tables"] for r in results if r["agent"] == "inference"), [])
    full = next((t for t in stats if t["title"] == "Descriptive statistics"), None)
    rows, gone = {r[0]: r for r in full["rows"]} if full else {}, set()
    if rows and set(rows) <= {n["name"] for n in numeric}:
        at = [full["columns"].index(c) for c in MORE]
        numeric, gone = [{**n, "more": [rows[n["name"]][i] for i in at] if n["name"] in rows else ["-"] * len(at)} for n in numeric], {full["title"]}
    titles = {t["title"] for t in stats}
    return numeric, [f for f in frequencies if f"Frequencies: {f['name']}" not in titles], gone


def dataset(run, page, plan, cube, points, ids):
    """Everything one page shows. The page only draws and filters; it calculates no statistic of its own beyond sums and averages."""
    ds, cfg = page["name"], plan["datasets"][page["name"]]
    prof = read_json(run / ds / "profile.json")
    raw = {f.stem: read_json(f) for f in (run / ds / "results").glob("*.json")}
    data = lambda a: raw.get(a, {}).get("data") or {}
    extra = lambda a: raw.get(a, {}).get("page") or {}
    df = pd.read_pickle(run / ds / "clean.pkl")
    target, time = cfg.get("target"), cfg.get("time")
    numbers = len([m for m in prof["measures"] if m not in cfg.get("exclude", [])])
    line, test = dict(extra("diagnostic").get("line") or {}), dict(extra("modeler").get("test") or {})
    if not points:
        [line.pop(k, None) for k in ("px", "py")], [test.pop(k, None) for k in ("actual", "predicted")]
    mech = list(data("diagnostic").get("mechanical", {}))
    is_rate = bool(target) and prof["columns"][target]["role"] == "binary"
    state = {
        "trend": reason(cfg, raw, "timeseries", lambda r: r["charts"], None),
        "why": reason(cfg, raw, "diagnostic", lambda r: r["findings"], "No change over time or factor could be tested with these columns"),
        "change": reason(cfg, raw, "diagnostic", lambda r: any("before" in f["evidence"] for f in r["findings"]),
                         "There is no date column, so no change over time can be explained" if not time else "Too few complete periods, or too few rows in them, to compare two spans of time"),
        "corr": reason(cfg, raw, "explorer", lambda r: any(c["type"] == "heatmap" for c in r["charts"]),
                       f"A correlation map needs at least 3 numeric columns and 20 rows; this dataset has {numbers} and {len(df)}"),
        "line": reason(cfg, raw, "diagnostic", lambda r: line, "The main measure is a yes/no value, so a straight line does not suit it" if is_rate else
                       f"No numeric column passed the test for a link with {target}" + ("; " + ", ".join(mech) + " were not tested, because they are part of its formula" if mech else "")),
        "forecast": reason(cfg, raw, "forecaster", lambda r: r["data"].get("forecast"), None),
        "model": reason(cfg, raw, "modeler", lambda r: test, None),
        "features": reason(cfg, raw, "modeler", lambda r: r["data"].get("importance"), "The model was not useful, so the weight it gives to each column means nothing" if test else None),
        "actions": reason(cfg, raw, "prescriptive", lambda r: r["data"].get("actions"), "No finding was strong enough to base an action on"),
        "options": reason(cfg, raw, "prescriptive", lambda r: r["data"].get("options"), data("prescriptive").get("no_options"))}
    named = [m for m in cube["measures"] if not m["rate"]]
    tag = [c for c in prof["ids"] if c in df and c not in cfg.get("exclude", [])] if ids else []
    ranks = {"dims": [d["name"] for d in cube["dims"]], "ids": tag, "of": len(df),
             "records": rankings.records(df, rankings.positions(run / ds / "source_rows.pkl", len(df)), named, [d["col"] for d in cube["dims"]], tag) if points else [],
             "why": None if points and named else "Single records were left out of this file on request (--no-points)." if named else "There is no numeric column to rank records by."}
    numeric, frequencies, gone = once(data("descriptive").get("numeric", []), data("descriptive").get("frequencies", []), page["results"])
    return {"name": ds, "title": page["title"], "file": page["plan"].get("file"), "verdict": page["verdict"], "report": f"{ds}.html", "goals": cfg["goals"], "target": target,
            "insights": page["insights"], "numeric": numeric, "frequencies": frequencies, "more": list(MORE) if gone else [],
            "results": [{**r, "tables": [t for t in r["tables"] if t["title"] not in LIVE.get(r["agent"], ()) and not (r["agent"] == "inference" and t["title"] in gone) and not (r["agent"] == "descriptive" and " by " in t["title"])],
                         "charts": [] if r["agent"] == "descriptive" and cube["dims"] else r["charts"]} for r in page["results"]],
            "state": state, "line": line, "test": test, "model": {k: v for k, v in data("modeler").items() if k != "validation_loss"},
            "forecast": {k: v for k, v in data("forecaster").items()}, "past": extra("forecaster").get("past", []), "actions": data("prescriptive").get("actions", []),
            "options": data("prescriptive").get("options", []), "total": data("prescriptive").get("total"), "ranks": ranks,
            "quality": dataquality.summary(prof, cfg, page["cleaning"] or {}, page["checks"]), **cube}


def href(ds, count):
    return "dashboard.html" if count == 1 else f"{ds}-dashboard.html"


def write(f, tpl, css, js, title, payload):
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("<!--", "<\\u0021--")
    title = title.replace("&", "&amp;").replace("<", "&lt;")
    page = Path(__file__).parent.parent.joinpath("assets", "dashboard.js").read_text(encoding="utf-8")
    f.write_text(tpl.replace("__TITLE__", title).replace("/*CSS*/", css).replace("/*JS*/", js).replace("/*PAGE*/", page).replace("__DATA__", blob), encoding="utf-8")
    return f


def build(run, out, tpl, report_tpl, pages, plan, data, date, points=True, ids=False):
    """One page per dataset. With several datasets, dashboard.html links them and holds the comparison."""
    css, js = shared(report_tpl)
    pages_in = [p for p in pages if p["name"] in data]
    nav, sets, made = [{"name": p["name"], "title": p["title"], "href": href(p["name"], len(data))} for p in pages_in], {}, []
    common = {"question": plan["question"], "date": date, "nav": nav if len(nav) > 1 else []}
    for p in pages_in:
        try:
            sets[p["name"]] = dataset(run, p, plan, data[p["name"]], points, ids)
            made.append(write(out / href(p["name"], len(data)), tpl, css, js, p["title"] + " dashboard", {**common, "set": sets[p["name"]]}))
        except Exception as e:                       # a dashboard problem must never cost the user the report
            print(f"{p['name']}: its dashboard could not be built ({type(e).__name__}: {e})")
    if len(data) > 1:
        cmp = next((p for p in pages if p["name"] == "comparison"), None)
        used = [{k: s[k] for k in ("name", "title", "measures", "dims", "cells", "time", "rows", "points") if k in s} for n, s in sets.items()
                if cmp and n in (cmp.get("shared") or {}).get("datasets", [])]
        both = comparison(cmp, used) if len(used) > 1 else None
        hub = [{"title": p["title"], "href": href(p["name"], len(data)), "verdict": p["verdict"], "headline": (p["insights"] or {}).get("headline", ""), "kpis": p["kpis"][:4]} for p in pages_in if p["name"] in sets]
        made.insert(0, write(out / "dashboard.html", tpl, css, js, "Dashboards", {**common, "hub": hub, "sets": used if both else [], "cmp": both and {
            **both, "findings": [f for r in cmp["results"] for f in r["findings"]], "insights": cmp["insights"]}}))
    return made
