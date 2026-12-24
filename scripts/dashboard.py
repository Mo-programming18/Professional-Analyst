"""Builds one interactive, offline dashboard from the cleaned data of every dataset.
Only grouped totals are embedded, never single rows or ID columns. Sums and counts are stored
per group, so any filter gives exact totals and exact averages (never an average of averages)."""
import json, math
import numpy as np
import pandas as pd

from pacore import FREQ_NAME, lab, period_table, pick_freq, read_json

MAX_CELLS, MAX_DIMS, MAX_VALUES, MAX_MEASURES = 15000, 4, 20, 5
NONE = "(missing)"


def codes_of(s, top):
    """Category numbers and labels, most frequent first; rare values are grouped as Other."""
    s = s.map(lab, na_action="ignore").fillna(NONE).astype(str)
    vc = s.value_counts()
    keep = list(vc.index[:top]) if len(vc) > top + 1 else list(vc.index)
    pos = {v: i for i, v in enumerate(keep)}
    labels = keep + ([f"Other ({len(vc) - len(keep)})"] if len(vc) > len(keep) else [])
    return s.map(lambda v: pos.get(v, len(keep))).to_numpy(), labels


def cube(run, ds, cfg):
    prof, df = read_json(run / ds / "profile.json"), pd.read_pickle(run / ds / "clean.pkl")
    if df.empty:
        raise ValueError("no rows are left after cleaning")
    cols, t, time, notes = prof["columns"], cfg.get("target"), cfg.get("time"), []
    skip = set(cfg.get("exclude", []))
    names = [c for c in dict.fromkeys(([t] if t else []) + prof["measures"]) if c in df and c not in skip][:MAX_MEASURES]
    agg = lambda c: cfg.get("agg", {}).get(c) or cols[c].get("agg", "sum")
    rate = lambda c: cols[c]["role"] == "binary"
    measures = [{"name": c, "agg": agg(c), "rate": rate(c), "unit": "%" if rate(c) else cols[c].get("unit", "")} for c in names]
    dims = [c for c in cfg.get("dimensions", []) if c in df and c != t][:MAX_DIMS]
    freq = (cfg.get("freq") or pick_freq(df[time])) if time in df and df[time].notna().any() else None
    top, asked = MAX_VALUES, freq
    while True:
        key = pd.DataFrame(index=df.index)
        labels = {}
        for d in dims:
            key[d], labels[d] = codes_of(df[d], top)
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
    out = {"measures": measures, "dims": [{"name": d, "values": labels[d]} for d in dims], "main": names[0] if t in names else None,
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


def cubes(run, plan, names):
    out = {}
    for ds in names:
        if ds in plan["datasets"] and (run / ds / "clean.pkl").exists():
            try:
                out[ds] = cube(run, ds, plan["datasets"][ds])
            except Exception as e:      # a dashboard problem must never cost the user the report
                print(f"{ds}: left out of the dashboard ({type(e).__name__}: {e})")
    return out


def shared(report_tpl):
    """Styles and chart code come from the report design, so both always look the same."""
    cut = lambda a, b: report_tpl.split(a, 1)[1].split(b, 1)[0]
    return cut("<style>", "</style>"), cut("/*shared:start*/", "/*shared:end*/")


def build(out, tpl, report_tpl, pages, data, question, date):
    sets = []
    for p in pages:
        if p["name"] in data:
            i = p["insights"] or {}
            sets.append({"name": p["name"], "title": p["title"], "file": p["plan"].get("file"), "verdict": p["verdict"], "headline": i.get("headline", ""),
                         "insights": [x["title"] for x in i.get("insights") or []][:4],
                         "actions": [x["action"] for x in i.get("recommendations") or []][:3], **data[p["name"]]})
    css, js = shared(report_tpl)
    blob = json.dumps({"sets": sets, "question": question, "date": date}, ensure_ascii=False, separators=(",", ":"))
    blob = blob.replace("</", "<\\/").replace("<!--", "<\\u0021--")
    f = out / "dashboard.html"
    f.write_text(tpl.replace("/*CSS*/", css).replace("/*JS*/", js).replace("__DATA__", blob), encoding="utf-8")
    return f
