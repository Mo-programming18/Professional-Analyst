"""Turns cleaned tables into one record per lead, opportunity, sale and so on, with original IDs, phones and currencies."""
import pandas as pd

from pacore import MISSING, lab
from crm.detect import currencies, status_word
from crm.schema import LINE_FIELDS, SECTIONS

RAW = ("id", "ref", "phone", "email")


def text(v):
    """Original value as text: 123.0 from Excel becomes 123, and 00123 stays 00123."""
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    t = lab(v).strip()
    return None if t.lower() in MISSING else t


def frame(ds, clean, raw, sec, entry, o, blank=()):
    """One row per source row. raw must have the same rows as clean, in the same order."""
    fields, f = entry["fields"], pd.DataFrame({"_ds": ds, "_row": range(len(clean))}, index=clean.index)
    for name, c in fields.items():
        kind = SECTIONS[sec]["fields"][name][0].split(":")[0]
        s = clean[c]
        if kind in RAW:
            v = raw[c].map(text).astype(object)
            f[name] = v.where(v.notna() & (s.notna() | (c not in blank)), None)
        elif kind == "date":
            f[name] = pd.to_datetime(s, errors="coerce")
        elif kind in ("amount", "percent", "number"):
            f[name] = pd.to_numeric(s, errors="coerce").astype(float)
            if kind == "amount":
                cur = currencies(raw, c, fields.get("currency"), o.get("currency"))
                f[name + "_cur"] = cur.where(f[name].notna(), None)
        elif kind == "status":
            f["status_text"] = s.map(lab, na_action="ignore").astype(object)
            f["status"] = s.map(lambda v: entry["statuses"].get(status_word(lab(v))), na_action="ignore").astype(object)
        elif kind != "currency":
            f[name] = s.map(lab, na_action="ignore").astype(object)
    if sec == "sales" and "status" not in fields and o.get("sales") == "confirmed":
        f["status"] = f["status_text"] = "confirmed"
    if "probability" in f:
        p = f["probability"]
        if o.get("probability") == "percent" or (not o.get("probability") and p.max() > 1):
            f["probability"] = p / 100
        if "probability" not in o and (p.dropna().isin([0, 1]).all() or (p.max() > 1 and p.between(0, 1, inclusive="neither").any())):
            f["probability"] = float("nan")          # scale unknown until the user answers
    row = f["_row"].map(lambda i: f"{ds} row {i + 1}")
    f["_key"] = f["id"].where(f["id"].notna(), row) if "id" in f else row
    return f


def split_flat(frames, sections):
    """One table holding several sections: keep the rows that really describe each one, and link them through their row."""
    main = next(iter(frames))
    for sec in list(frames):
        if sec == main:
            continue
        shared = set(sections[main]["fields"].values())
        own = [k for k, c in sections[sec]["fields"].items() if c not in shared and k in frames[sec]]
        frames[sec] = frames[sec][frames[sec][own].notna().any(axis=1)]
    for sec, f in frames.items():
        for name, (kind, *_) in SECTIONS[sec]["fields"].items():
            to = kind.partition(":")[2]
            if to in frames and to != sec and name not in f:
                frames[sec] = f = f.assign(**{name: frames[to]["_key"].reindex(f.index).astype(object)})
    return frames


def collapse(f, sec, totals=None):
    """One record per ID. Returns (records, conflicts, questions). Disagreeing fields are emptied, never chosen."""
    dup = f["_key"].duplicated(keep=False)
    if not dup.any():
        return f.reset_index(drop=True), [], []
    d, cols, conflicts, questions = f[dup], [c for c in f if c not in ("_ds", "_row", "_key")], [], []
    g = d.groupby("_key", sort=False)
    out, n = g.first(), g[cols].nunique()
    lines = [c for c in LINE_FIELDS if c in cols] if sec in ("quotations", "sales") else []
    several = (n[lines] > 1).any(axis=1) if lines else pd.Series(False, index=n.index)
    if "product" in lines:
        many = n["product"] > 1
        out.loc[many, "product"] = d[d["_key"].isin(many.index[many])].groupby("_key")["product"].agg(lambda s: " | ".join(dict.fromkeys(s.dropna())))
    if "amount" in cols and several.any():
        if totals == "add":
            whole = g["amount"].agg(lambda s: s.sum() if s.notna().all() else float("nan"))
            out.loc[several, "amount"] = whole[several]
            n.loc[several, "amount"] = 1
        elif totals is None and (several & (n["amount"] > 1)).any():
            questions.append({"text": f"{int((several & (n['amount'] > 1)).sum())} {SECTIONS[sec]['title'].lower()} have several product rows with different totals. "
                                      "Are these line totals that should be added up?", "fix": "crm.totals=add", "fields": [[sec, "amount"]]})
    for c in cols:
        if c == "product":
            continue
        bad = n[c] > 1
        if c in lines:
            bad = bad & several
            out.loc[bad, c] = None                    # belongs to single lines, not to the document
        elif bad.any():
            out.loc[bad, c] = None
            if c != "status_text":
                conflicts += [{"section": sec, "id": k, "field": c.removesuffix("_cur")} for k in n.index[bad]]
    single = f[~dup]
    return pd.concat([single, out.reset_index()[list(f.columns)]], ignore_index=True), conflicts, questions
