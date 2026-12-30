from pacore import *

META = {"id": "cleaner", "title": "Data Cleaning Agent", "tier": "core", "stage": "clean", "after": [],
        "does": "Types columns, fixes labels, handles duplicates, missing values and outliers, and logs every change."}


def applies(p, cfg):
    return True, "Every other agent works from the cleaned copy"


def run(ctx):
    opt = ctx.cfg.get("cleaning", {})
    df, infos, _ = load_typed(ctx.profile["source"], opt)
    raw_rows, log = len(df), []
    def did(action, count, detail=""):
        if count:
            log.append({"action": action, "count": int(count), "detail": detail})
    for c, i in infos.items():
        did(f"Trimmed stray spaces in {c}", i["whitespace_fixed"])
        did(f"Read placeholders in {c} as missing", i["missing_tokens"])
        did(f"Set values in {c} to missing as agreed", i.get("blanked", 0), opt.get("blank", {}).get(c, ""))
        did(f"Set unreadable values in {c} to missing", i["unparsed"], ", ".join(map(str, i["unparsed_examples"])))
        if i.get("date_order") in ("day-first", "month-first"):
            did(f"Read {c} as {i['date_order']} dates", df[c].notna().sum())
    for c, d in ctx.cols.items():
        if d["role"] == "category" and d["type"] == "text" and c in df and not d.get("order"):
            var = spelling_groups(df[c])
            hit = df[c].isin(var)
            df[c] = df[c].map(lambda v: var.get(v, v), na_action="ignore")
            did(f"Unified upper/lower case in {c}", hit.sum(), ", ".join(f"{a} -> {b}" for a, b in list(var.items())[:5]))
    for c, m in opt.get("merge", {}).items():
        if c in df:
            hit = df[c].isin(m)
            df[c] = df[c].map(lambda v: m.get(v, v), na_action="ignore")
            did(f"Merged labels in {c} as agreed", hit.sum(), ", ".join(f"{a} -> {b}" for a, b in m.items()))
    removed = 0
    dup, mode = df.duplicated(), opt.get("duplicates", "auto")
    if dup.any():
        if mode == "drop" or (mode == "auto" and ctx.profile["ids"]):
            df, removed = df[~dup], int(dup.sum())
            did("Removed exact duplicate rows", removed)
        else:
            ctx.caveat(f"{int(dup.sum())} exact duplicate rows were kept, because without an ID column identical rows may "
                       "be genuine. Set cleaning.duplicates=drop to remove them.")
    blank = df.isna().all(axis=1)
    if blank.any():
        df = df[~blank]
        removed += int(blank.sum())
        did("Removed empty rows", blank.sum())
    out_mode, flagged = opt.get("outliers", "flag"), {}
    mask = pd.Series(False, index=df.index)
    for c in ctx.profile["measures"]:
        b = outlier_bounds(df[c]) if c in df else None
        if b:
            m = (df[c] < b[0]) | (df[c] > b[1])
            if m.any():
                flagged[c] = {"count": int(m.sum()), "low": b[0], "high": b[1],
                              "share_of_total": float(df.loc[m, c].sum() / df[c].sum()) if df[c].sum() else None}
                if out_mode == "cap":
                    df[c] = df[c].clip(*b)
                    did(f"Capped extreme values in {c}", m.sum(), f"to {fmt(b[0])} .. {fmt(b[1])}")
                mask |= m
    if out_mode == "remove" and mask.any():
        df = df[~mask]
        removed += int(mask.sum())
        did("Removed rows with extreme values", mask.sum())
    miss_mode = opt.get("missing", "keep")
    if miss_mode == "drop":
        keys = [c for c in (ctx.target, ctx.time) if c]
        m = df[keys].isna().any(axis=1) if keys else pd.Series(False, index=df.index)
        df = df[~m]
        removed += int(m.sum())
        did("Removed rows missing the target or date", m.sum())
    elif miss_mode == "median":
        for c in ctx.profile["measures"]:
            k = df[c].isna().sum()
            if k and k < len(df):
                df[c] = df[c].fillna(df[c].median())
                did(f"Filled missing {c} with the median", k)
        ctx.caveat("Missing numbers were filled with medians, which affects totals and understates variation.")
    kept = df.index
    pd.Series(kept).to_pickle(ctx.dir / "source_rows.pkl")       # which source row each kept row came from
    df = df.reset_index(drop=True)
    df.to_pickle(ctx.dir / "clean.pkl")
    df.to_csv(ctx.dir / "clean.csv", index=False, encoding="utf-8-sig")
    ctx.out["data"] = {"raw_rows": raw_rows, "removed": removed, "clean_rows": len(df), "log": log, "outliers": flagged}
    if log:
        ctx.table("Cleaning log", ["Action", "Values", "Detail"], [[x["action"], x["count"], x["detail"]] for x in log])
    if "spss" in ctx.profile["source"]:
        codes, meta = spss.read(ctx.profile["source"]["path"], ctx.profile["source"].get("encoding"))
        out = ctx.dir / "clean_codes.sav"
        try:
            spss.write(out, codes.loc[kept], meta)
            back = spss.read(out)
            lost = spss.same_meta(meta, back[1])
            ctx.out["data"]["spss_copy"] = {"file": out.name, "rows": len(back[0]), "changed_metadata": lost}
        except Exception as e:
            ctx.out["data"]["spss_copy"] = {"file": out.name, "rows": 0, "changed_metadata": [], "error": f"{type(e).__name__}: {e}"}
        ctx.table("Data dictionary (from SPSS)", ["Variable", "Label", "Level", "Value labels", "Missing values", "Format"], spss.dictionary(meta))
    for x in impossible_values(df, ctx.cols):
        if not set(x["columns"]) & set(opt.get("accept", [])):
            ctx.finding(x["text"].split(". ")[0] + ". They are still included.", {"kind": x["kind"], "columns": x["columns"], "rows": x["count"], "share": x["share"]},
                        "medium", "Not confirmed as errors, so nothing was changed.", "quality")
    if out_mode == "flag":
        for c, f in flagged.items():
            s = f["share_of_total"]
            ctx.finding(f"{c} has {f['count']} extreme value(s) outside {fmt(f['low'])} to {fmt(f['high'])}"
                        + (f", carrying {pct(s)} of its total" if s is not None and ctx.agg(c) == "sum" else "")
                        + ". They were kept and flagged.", f, "medium",
                        "Check whether these are errors or genuine large cases.", "quality")
