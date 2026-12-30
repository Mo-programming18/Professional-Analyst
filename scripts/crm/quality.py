"""Checks CRM records. It only reports; nothing is changed or merged."""
import re

import pandas as pd

from pacore import MISSED
from crm.detect import EMAIL
from crm.kpis import affected
from crm.schema import LINE_FIELDS, SECTIONS

DEPENDS = {("activities", "done"): "completed", ("support", "done"): "resolved", ("customers", "end"): "lost", ("subscriptions", "end"): "ended"}
OPTIONAL = {"notes", "offer", "reason", "satisfaction", *LINE_FIELDS}       # product rows are emptied when a document has several


def phone_ok(v):
    d = re.sub(r"[\s().\-/+]", "", v)
    return d.isdigit() and 7 <= len(d) <= 15


def check(frames, conflicts):
    """Returns (problems, completeness, possible duplicates)."""
    out, full, twins = [], [], []
    for sec, f in frames.items():
        def add(what, mask, field):
            mask = mask.fillna(False).astype(bool)
            if mask.any():
                out.append({"section": sec, "check": what, "count": int(mask.sum()), "share": float(mask.mean()), "ids": f.loc[mask, "_key"].tolist(), "affects": affected(sec, field)})
        have = expected = 0
        for x in SECTIONS[sec]["fields"]:
            if x not in f:
                continue
            due = f["status"].eq(DEPENDS[sec, x]) if (sec, x) in DEPENDS and "status" in f else pd.Series((sec, x) not in DEPENDS, index=f.index)
            col = f["status_text"] if x == "status" else f[x]
            if x not in OPTIONAL:
                have, expected = have + int((col.notna() & due).sum()), expected + int(due.sum())
                add(f"{x.replace('_', ' ').capitalize()} is {MISSED}", col.isna() & due, x)
        full.append({"section": sec, "filled": have, "expected": expected, "share": have / expected if expected else None})
        if "email" in f:
            add("Email has an invalid form", f["email"].map(lambda v: not EMAIL.match(v), na_action="ignore"), "email")
        if "phone" in f:
            add("Phone has an invalid form", f["phone"].map(lambda v: not phone_ok(v), na_action="ignore"), "phone")
        if "status" in f:
            add("Status is not understood", f["status"].isna() & f["status_text"].notna(), "status")
        if "amount" in f:
            add("Amount is negative", f["amount"] < 0, "amount")
            add(f"Currency is {MISSED}", f["amount"].notna() & f["amount_cur"].isna(), "amount")
        if "probability" in f:
            add("Probability is outside 0 to 100%", f["probability"].notna() & ~f["probability"].between(0, 1), "probability")
        if sec == "opportunities" and {"status", "amount"} <= set(f):
            add("Won without an amount", f["status"].eq("won") & f["amount"].isna(), "amount")
        for a, b, what in (("created", "close", "Closing date is before creation"), ("created", "done", "Completion is before creation"), ("created", "valid_until", "Valid-until is before the quotation date"),
                           ("start", "end", "End is before the start"), ("since", "end", "End is before the start")):
            if a in f and b in f:
                add(what, f[b] < f[a], b)
        for field in sorted({c["field"] for c in conflicts if c["section"] == sec}):
            ids = {c["id"] for c in conflicts if c["section"] == sec and c["field"] == field}
            add(f"Rows with the same ID disagree on {field}", f["_key"].isin(ids), field)
        if sec in ("leads", "customers"):
            for x in ("email", "phone", "name"):
                if x in f:
                    v = f[x].map(lambda t: re.sub(r"\D", "", t) if x == "phone" else t.strip().casefold(), na_action="ignore")
                    v = v.where(v.ne(""), None)
                    twins += [{"section": sec, "same": x, "ids": ids} for ids in f["_key"][v.notna() & v.duplicated(keep=False)].groupby(v).agg(list)]
    return out, full, twins
