"""Keeps the KPIs and insights of earlier analyses. It never holds record details, and never invents a past that was not saved."""
import time
from pathlib import Path

from pacore import read_json, write_json


def save(folder, date, files, kpis, insights):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    now = {"saved": time.strftime("%Y-%m-%d %H:%M:%S"), "date": date, "files": files,
           "kpis": [{k: x[k] for k in ("id", "name", "section", "currency", "group", "value", "unit", "period", "state")} for x in kpis],
           "insights": [{k: x[k] for k in ("kind", "section", "title", "text", "status", "status_text")} for x in insights if x["top"] or x["kind"] == "recommendation"][:8]}
    old = read(folder)
    if old and all(old[-1][k] == now[k] for k in ("date", "files", "kpis")):
        return old                                    # the same result again is not a new point in time
    name, n = time.strftime("%Y%m%d-%H%M%S"), 1
    while (folder / f"{name}-{n}.json").exists():
        n += 1
    write_json(folder / f"{name}-{n}.json", now)
    return read(folder)


def read(folder, most=60):
    out = []
    for f in sorted(Path(folder).glob("*-*.json"))[-most:]:
        try:
            x = read_json(f)
            if {"saved", "date", "kpis", "insights"} <= set(x):
                out.append(x)
        except ValueError:                            # a damaged file must not stop the analysis
            print(f"{f.name}: left out of the history, it cannot be read")
    return sorted(out, key=lambda x: x["saved"])
