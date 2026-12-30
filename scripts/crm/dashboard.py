"""Packs CRM results and records into one offline HTML file. The page recalculates every KPI and compares it with the ones sent here."""
import json
from pathlib import Path

import pandas as pd

from pacore import lab, read_json
from crm import scope
from crm.kpis import KPIS
from crm.schema import SECTIONS

ASSETS = Path(__file__).resolve().parent.parent.parent / "assets"
CONTACTS = {"email", "phone", "address", "notes"}
EPOCH = pd.Timestamp("1970-01-01")


def coded(values):
    """Repeated text is stored once."""
    at, out = {}, []
    for v in values:
        out.append(None if v is None else [at.setdefault(x, len(at)) for x in v] if isinstance(v, list) else at.setdefault(v, len(at)))
    return {"d": list(at), "i": out}


def column(s, kind):
    if kind == "date":
        return {"t": [None if pd.isna(v) else int((v - EPOCH) // pd.Timedelta(milliseconds=1)) for v in s]}
    if kind in ("amount", "percent", "number"):
        return {"n": [None if pd.isna(v) else float(v) if v != int(v) else int(v) for v in s]}
    return coded([None if v is None or (not isinstance(v, str) and pd.isna(v)) else lab(v) for v in s])


def pack(run, name, page, contacts=False):
    out = run / name
    A, mapping = read_json(out / "analysis.json"), read_json(out / "mapping.json")
    frames = {s: pd.read_pickle(out / "records" / f"{s}.pkl") for s in SECTIONS if (out / "records" / f"{s}.pkl").exists()}
    attrs, sections = scope.attributes(frames), {}
    for s, f in frames.items():
        source = next((m[s]["fields"] for m in mapping["sections"].values() if s in m), {})
        fields, cols = [], {}
        for x, (kind, *_) in SECTIONS[s]["fields"].items():
            col = "status_text" if x == "status" else x
            if x == "currency" or col not in f or (x in CONTACTS and not contacts):
                continue
            fields.append({"f": col, "label": str(source.get(x, x.replace("_", " ").capitalize())), "kind": kind.split(":")[0]})
            cols[col] = column(f[col], kind.split(":")[0])
            if kind == "amount":
                cols[x + "_cur"] = column(f[x + "_cur"], "text")
        for x in [c for c in f if c == "status" or c.endswith("_key") and c != "_key"]:
            cols[x] = column(f[x], "text")
        sections[s] = {"title": SECTIONS[s]["title"], "one": SECTIONS[s]["one"], "n": len(f), "key": [str(k) for k in f["_key"]], "from": coded(list(f["_ds"])), "fields": fields, "cols": cols, "date": scope.main_date(s, f),
                       "refs": {x: k[0].split(":")[1] for x, k in SECTIONS[s]["fields"].items() if k[0].startswith("ref:")},
                       "attrs": {a: coded(v) for a, v in attrs[s].items()}, "hidden": sorted(x for x in CONTACTS if x in f and not contacts)}
    quality = read_json(out / "quality.json")
    written = page["insights"]
    return {"name": name, "title": page["title"], "made": page["date"], "question": page["question"], "date": A["date"], "files": page["plan"].get("file", ""), "verdict": page["verdict"], "options": A["options"],
            "sections": sections, "attrs": {a: t for a, (t, *_) in scope.ATTRS.items() if any(a in x["attrs"] for x in sections.values())},
            "kpis": [{**k, "records": len(k["records"])} for k in read_json(out / "kpis.json")], "meta": [{x: k[x] for x in ("id", "section", "name", "formula")} for k in KPIS],
            "series": A["series"], "forecasts": A["forecasts"], "no_forecast": A["no_forecast"], "goals": A["goals"], "insights": A["insights"], "tests": A["tests"], "rankings": A.get("rankings"), "written": written, "quality": quality,
            "links": read_json(out / "links.json"), "history": A["history"], "open": next((r["data"]["open"] for r in [read_json(out / "results" / "crm.json")]), []),
            "cleaning": next((t["rows"] for t in read_json(out / "results" / "crm.json")["tables"] if t["title"] == "Cleaning log"), []), "contacts": contacts}


def build(run, name, page, target, css, js, contacts=False):
    blob = json.dumps(pack(run, name, page, contacts), ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("</", "<\\/").replace("<!--", "<\\u0021--")
    text = lambda f: (ASSETS / f).read_text(encoding="utf-8")
    title = page["title"].replace("&", "&amp;").replace("<", "&lt;")
    html = text("crm.html").replace("/*CSS*/", css).replace("/*JS*/", js).replace("/*CORE*/", text("crm_core.js")).replace("/*UI*/", text("crm_ui.js")).replace("__TITLE__", title).replace("__DATA__", blob)
    target.write_text(html, encoding="utf-8")
    return target
