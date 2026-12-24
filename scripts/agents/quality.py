from pacore import *

META = {"id": "quality", "title": "Quality Control Agent", "tier": "core", "stage": "quality",
        "after": ["*", "prescriptive"], "does": "Recomputes key numbers a second way and checks that everything adds up."}


def applies(p, cfg):
    return True, "Nothing is reported unchecked"


def run(ctx):
    R, t, checks = ctx.results, ctx.target, []
    def check(name, ok, detail, warn=False):
        checks.append({"check": name, "status": "pass" if ok else "warn" if warn else "fail", "detail": detail})
    near = lambda a, b: a is not None and b is not None and abs(a - b) <= 1e-6 * max(1, abs(a), abs(b))
    c = R["cleaner"]["data"]
    with open(ctx.dir / "clean.csv", encoding="utf-8-sig", newline="") as fh:      # independent path: no pandas
        rows = list(csv.DictReader(fh))
    src = ctx.profile["source"]
    if src.get("sha256"):
        here = Path(src["path"]).exists()
        check("Original file unchanged", here and file_hash(src["path"]) == src["sha256"], "Same fingerprint (SHA-256) as when it was loaded" if here
              else "The original file has been moved or deleted since it was loaded")
    if "spss_copy" in c:
        k = c["spss_copy"]
        check("SPSS metadata kept", not k.get("error") and k["rows"] == len(rows) and not k["changed_metadata"], k.get("error") or
              (f"Differs for {', '.join(k['changed_metadata'][:5])}" if k["changed_metadata"] else f"{k['file']} has the same labels, levels and missing-value rules"), True)
    check("Rows reconcile", c["raw_rows"] - c["removed"] == c["clean_rows"] == len(rows),
          f"{c['raw_rows']:,} loaded - {c['removed']:,} removed = {len(rows):,} analysed")
    check("Few rows removed", c["removed"] <= .1 * max(c["raw_rows"], 1), f"{pct(c['removed'] / max(c['raw_rows'], 1))} of rows removed", True)
    val = {"True": 1.0, "False": 0.0}
    d = R.get("descriptive", {}).get("data", {})
    for k, v in d.get("totals", {}).items():
        x = [val.get(r[k], None) if r[k] in val else float(r[k]) for r in rows if r[k] not in ("", None)]
        again = math.fsum(x) / (1 if v["agg"] == "sum" else max(len(x), 1))
        check(f"{k} recomputed", near(again, v["value"]) and len(x) == v["rows"], f"{fmt(v['value'])} reported, {fmt(again)} recomputed from the file")
    tot = d.get("totals", {}).get(t)
    if tot:
        for dim, seg in d["segments"].items():
            whole = math.fsum(v["sum"] for v in seg.values())
            whole = whole if tot["agg"] == "sum" else whole / max(sum(v["count"] for v in seg.values()), 1)
            check(f"Parts by {dim} add up", near(whole, tot["value"]), f"{fmt(whole)} against {fmt(tot['value'])}")
        m = ctx.df[t].isna().mean()
        check("Target is complete", m <= .1, f"{pct(m)} of {t} is missing", True)
        check("Enough rows", len(rows) >= 100, f"{len(rows):,} rows", True)
        ts = R.get("timeseries", {}).get("data", {})
        if ts.get("values") and tot["agg"] == "sum":
            undated = float(ctx.num(t)[ctx.df[ctx.time].isna()].sum())
            whole = math.fsum(ts["values"]) + ts["excluded_value"] + undated
            check("Periods add up", near(whole, tot["value"]), f"{fmt(whole)} including {fmt(ts['excluded_value'])} in partial periods and {fmt(undated)} undated")
    f = R.get("forecaster", {}).get("data", {})
    if f:
        check("Forecast is well formed", all(l <= x <= h for l, x, h in zip(f["low"], f["forecast"], f["high"])), "Every value lies inside its range")
        check("Forecast beats the simplest method", f["skill_vs_last_value"] > 0, f"{pct(f['skill_vs_last_value'])} lower error than repeating the last value", True)
        hist = R.get("timeseries", {}).get("data", {}).get("values") or []
        if hist:
            lo, hi = min(hist), max(hist)
            span = hi - lo or abs(hi) or 1
            check("Forecast is plausible", all(lo - span <= x <= hi + span for x in f["forecast"]), "Compared with the historical range", True)
    dead = [a for a, r in R.items() if r.get("status") == "failed"]
    check("All agents finished", not dead, "Failed: " + ", ".join(dead) if dead else f"{len(R)} agents finished")
    fs = [x for r in R.values() for x in r.get("findings", [])]
    check("Every finding has evidence", all(x["evidence"] for x in fs), f"{len(fs)} findings")
    bad = [x["id"] for r in R.values() for x in r.get("charts", []) if x["type"] == "bar" and
           (not len(x["labels"]) or len(x["labels"]) != len(x["values"]) or any(v is None for v in x["values"]))]
    check("Charts are complete", not bad, ", ".join(bad) or "All charts have data")
    ctx.out["data"] = {"checks": checks, "failed": sum(x["status"] == "fail" for x in checks), "warnings": sum(x["status"] == "warn" for x in checks)}
