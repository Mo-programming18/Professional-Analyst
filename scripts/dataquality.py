"""Counts problems per column and scores the file as it was received, before cleaning."""

MIN_ROWS = 20


def summary(profile, cfg, cleaner, checks):
    rows, cols = profile["rows"], profile["columns"]
    fine = set((cfg.get("cleaning") or {}).get("accept", []))
    odd = {}
    for x in profile.get("suspicious", []):
        if not set(x["columns"]) & fine:
            c = x["columns"][-1]                     # an end date before its start is counted once, on the end date
            odd[c] = odd.get(c, 0) + x["count"]
    columns = []
    for c, d in cols.items():
        bad = d.get("unparsed", 0)
        columns.append({"name": c, "type": d["type"], "role": d["role"], "unique": d["unique"], "missing": d["missing"] - bad, "unreadable": bad, "invalid": odd.get(c, 0),
                        "variants": d.get("case_variants", 0) + len(d.get("near_duplicates", [])), "outliers": d.get("outliers", 0) if d["role"] == "measure" else None})
    total = lambda k: sum(x[k] or 0 for x in columns)
    cells = rows * len(cols)
    out = {"rows": rows, "cells": cells, "duplicates": profile["duplicates"], "columns": columns, "missing": total("missing"), "unreadable": total("unreadable"),
           "invalid": total("invalid"), "variants": total("variants"), "outliers": total("outliers"), "log": cleaner.get("data", {}).get("log", []),
           "clean": {k: cleaner.get("data", {}).get(k) for k in ("raw_rows", "removed", "clean_rows")}, "findings": cleaner.get("findings", []), "notes": cleaner.get("caveats", []),
           "tables": [t for t in cleaner.get("tables", []) if t["title"] != "Cleaning log"], "issues": profile["issues"], "questions": cfg.get("questions", []), "checks": checks, "score": None}
    if rows < MIN_ROWS:
        out["why"] = f"No score: only {rows} rows, and at least {MIN_ROWS} are needed for the shares to mean much."
        return out
    filled = cells - out["missing"]
    parts = {"Completeness": filled / cells, "Uniqueness": 1 - profile["duplicates"] / rows, "Validity": 1 - (out["unreadable"] + out["invalid"]) / filled if filled else 0.0}
    out["parts"], out["score"] = parts, sum(parts.values()) / 3
    return out
