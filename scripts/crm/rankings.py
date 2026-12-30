"""Statistics and rankings: finds what these data can rank, and ranks groups, periods and single records.
Every measure is a KPI of kpis.py or a number column of the source. The dashboard ranks again after each filter, by the same rules (C.rank in crm_core.js)."""
import pandas as pd

from pacore import FREQ_NAME, MISSED, fmt, with_missed
from crm.analysis import last_end
from crm.kpis import FEW, KPIS, Stop
from crm.schema import SECTIONS
from crm.scope import ATTRS, ENOUGH, known, main_date

LOW = {"lost", "loss_rate", "overdue", "pending", "rejected", "resolution_time", "activity_time"}      # a low value is usually the better one
ONLY = {"actual_revenue": ("amount", "confirmed"), "expected_revenue": ("amount", "open")}             # sums: column and status, to tell an empty period from a missing amount
ADDS = {"quantity", "time"}                                                                           # number columns that may be added up; rates, ages and scores may not
SAME = {("sales", "amount"), ("support", "satisfaction")}                                             # columns that KPIs already sum or average
PERIODIC = {"new_leads", "new_customers", "lead_growth", "sales_growth", "customer_growth", "retention", "acquisition"}   # KPIs of one period: nothing to rank
PERSONAL = {"name", "email", "phone", "address", "notes"}
HEAD = ["actual_revenue", "win_rate", "lead_conversion", "total_sales", "acceptance_rate", "follow_up_rate"]      # measures that become findings
MOST, BACK = 50, 24                                                                                   # groups and periods in the saved results; the page has no such limit


def confirmed(M, sec):
    """Only confirmed sales count, as in the KPIs, when the status says which ones they are."""
    f = M.frames[sec]
    return "confirmed" if sec == "sales" and "status" in f and f["status"].notna().any() else None


def dimensions(M, attrs):
    """{key: {title, sections}}: shared attributes, the linked customer, and text columns whose values repeat."""
    out = {a: {"title": t, "sections": [s for s in M.frames if a in attrs[s]]} for a, (t, *_) in ATTRS.items() if any(a in x for x in attrs.values())}
    to = [s for s in M.frames if s != "customers" and M.linked(s, "customer") is not None]
    if to:
        out["customer"] = {"title": "Customer", "sections": to}
    for s, f in M.frames.items():
        for x, (kind, *_) in SECTIONS[s]["fields"].items():
            col = "status_text" if x == "status" else x
            if kind not in ("text", "status") or x in PERSONAL or col not in f:
                continue
            v, n = with_missed(f[col]), f[col].dropna()
            if 2 <= n.nunique() < len(n) and not any([[i] for i in v] == a for a in attrs[s].values()):
                out[f"{s}.{col}"] = {"title": f"{SECTIONS[s]['one'].capitalize()} {x.replace('_', ' ')}", "sections": [s]}
    return out


def fits(m, dim, d):
    """A result is not ranked by what defines it: a win rate by deal status would only say 100% and 0%."""
    if m["section"] not in d["sections"]:
        return False
    sec, _, col = dim.partition(".")
    origin = {"lead_status": "leads", "opportunity_status": "opportunities"}.get(dim) or (sec if col == "status_text" else None)
    return [origin, "status"] not in m["uses"] and not (dim == "customer" and [m["section"], "customer"] in m["uses"])


def catalogue(M, attrs, results):
    """Measures, dimensions, periods and single values that these data support. results: the KPIs of all records."""
    names, measures, values, gone = {k["id"]: k for k in KPIS}, [], [], []
    for k in results:
        if k["id"] in PERIODIC or "_by_" in k["id"]:
            continue                                  # bound to one period, or already split into groups
        if k["value"] is None:
            gone.append({"name": k["name"], "section": k["section"], "reason": k["reason"]})
            continue
        # the averages among the KPIs all say so in their name
        how = "rate" if k["unit"] == "%" else "mean" if k["name"].startswith("Average") else "sum" if k["id"] in ONLY else "count"
        field, only = ONLY.get(k["id"], (None, None))
        measures.append({"key": k["id"] + (f":{k['currency']}" if k["currency"] else ""), "id": k["id"], "section": k["section"], "name": k["name"], "formula": k["formula"], "how": how, "unit": k["unit"], "currency": k["currency"],
                         "field": field, "only": only, "low": k["id"] in LOW, "left": k["left_out"], "uses": [list(u) for u in names[k["id"]]["uses"]]})
    for s, f in M.frames.items():
        only = confirmed(M, s)
        rows = f[f["status"].eq(only)] if only else f
        for x, (kind, *_) in SECTIONS[s]["fields"].items():
            if kind not in ("amount", "number", "percent") or x not in f:
                continue
            title = x.replace("_", " ")
            for cur in sorted(rows.loc[rows[x].notna(), x + "_cur"].dropna().unique()) if kind == "amount" else [None]:
                ok = rows[x].notna() & (rows[x + "_cur"].eq(cur) if cur else True)
                if not ok.any():
                    continue
                base = {"section": s, "field": x, "kind": kind, "currency": cur, "only": only, "left": int((rows[x].isna() | (rows[x + "_cur"].isna() if cur else False)).sum()), "unit": "%" if kind == "percent" else ""}
                values.append({**base, "key": f"{s}.{x}" + (f":{cur}" if cur else ""), "name": title.capitalize()})
                if (s, x) in SAME:
                    continue
                for how in ("sum", "mean") if kind == "amount" or x in ADDS else ("mean",):
                    measures.append({**base, "key": f"{how}:{s}.{x}" + (f":{cur}" if cur else ""), "id": None, "how": how, "low": False, "uses": [[s, "status"]] if only else [],
                                     "name": f"{'Total' if how == 'sum' else 'Average'} {SECTIONS[s]['one']} {title}", "formula": f"{'Sum' if how == 'sum' else 'Average'} of the {title} of {'confirmed ' if only else 'all '}{SECTIONS[s]['title'].lower()}"})
    dims = dimensions(M, attrs)
    for m in measures:
        m["dims"] = [d for d, x in dims.items() if fits(m, d, x)]
    return {"measures": measures, "dims": [{"key": d, "title": x["title"]} for d, x in dims.items()], "values": values, "gone": gone, "periods": {s: p for s in M.frames if (p := calendar(M, s))}}


def calendar(M, sec):
    """Complete weeks, months, quarters and years of a section by its main date: {frequency: [[name, start, end]]}, the end not included."""
    f = M.frames[sec]
    c = main_date(sec, f)
    if not c:
        return {}
    out, first = {}, f[c].min()
    for q in ("W", "M", "Q", "Y") if (M.date - first).days < 120 else ("M", "Q", "Y"):
        a = first.to_period(q)
        a += int(first - a.start_time > pd.Timedelta(days=1 if q == "W" else 7))
        idx = pd.period_range(a, last_end(M, q), freq=q)
        if len(idx) >= 2:
            out[q] = [[str(p), str(p.start_time.date()), str((p + 1).start_time.date())] for p in idx]
    return out


def measure(M, m, rows):
    """(value, records it rests on) of a measure for part of a section. The value is None when it cannot be calculated."""
    if m["id"]:
        try:
            got = next(k for k in KPIS if k["id"] == m["id"])["fn"](type(M)({**M.frames, m["section"]: rows}, M.links, M.date, M.o, M.all))
        except Stop:
            return None, 0
        k = next((k for k in got if k["currency"] == m["currency"]), None) if m["currency"] else got[0]
        return (None, 0) if k is None or k["value"] is None else (k["value"], k["denominator"] if m["how"] == "rate" else len(k["records"]) if m["how"] == "mean" else len(rows))
    v = pick(rows, m)[m["field"]]
    if v.empty:
        return None, 0
    return float(v.sum() if m["how"] == "sum" else v.mean()) * (100 if m["kind"] == "percent" else 1), len(v)


def pick(f, m):
    """The rows with a usable value of a number column."""
    f = f[f["status"].eq(m["only"])] if m["only"] else f
    ok = f[m["field"]].notna()
    return f[ok & f[m["field"] + "_cur"].eq(m["currency"])] if m["currency"] else f[ok]


def empty(m, rows):
    """A sum over a period is a real 0 only when nothing in it is missing."""
    if m["how"] != "sum" or ("status" in rows and m["only"] and len(rows) and rows["status"].isna().all()):
        return False
    r = rows[rows["status"].eq(m["only"])] if m["only"] else rows
    if not m["currency"]:
        return r.empty
    cur = r[m["field"] + "_cur"]
    return bool((r[m["field"]].notna() & cur.notna() & cur.ne(m["currency"])).all())


def order(rows):
    """Highest first. Equal values share a rank."""
    rows = sorted(rows, key=lambda r: (-r["value"], r["label"]))
    for i, r in enumerate(rows):
        r["rank"] = rows[i - 1]["rank"] if i and abs(r["value"] - rows[i - 1]["value"]) <= 1e-9 * max(1, abs(r["value"])) else i + 1
    return rows


def split(M, attrs, sec, dim):
    """{group: row positions} of a section. A record linked to several groups counts in each of them."""
    f, out = M.frames[sec], {}
    shared = attrs[sec].get(dim)                      # one entry per record of the whole section, so a filtered part is looked up by its index
    own = [shared[i] for i in f.index] if shared else ([[MISSED if k is None or pd.isna(k) else k] for k in f["customer_key"]] if dim == "customer" else [[v] for v in with_missed(f[dim.partition(".")[2]])])
    for i, vs in enumerate(own):
        for v in vs:
            out.setdefault(v, []).append(i)
    return out


def rank(M, attrs, m, dim):
    """Groups by a measure. Records without a known group are never ranked as if Missed were a group."""
    f, out = M.frames[m["section"]], []
    for g, at in split(M, attrs, m["section"], dim).items():
        if g != MISSED:
            v, n = measure(M, m, f.iloc[at])
            if v is not None:
                out.append({"label": str(g), "value": float(v), "n": int(n)})
    return order(out)


def over_time(M, m, periods):
    f = M.frames[m["section"]]
    d, out = f[main_date(m["section"], f)], []
    for name, a, b in periods:
        rows = f[(d >= a) & (d < b)]
        v, n = measure(M, m, rows)
        if v is None and empty(m, rows):
            v, n = 0.0, len(rows)
        if v is not None:
            out.append({"label": name, "value": float(v), "n": int(n)})
    return order(out)


def sure(M, attrs, m, dim):
    """Rates per group mislead when the group is known for too few records."""
    return m["how"] != "rate" or dim not in attrs[m["section"]] or known(attrs, m["section"], dim) >= ENOUGH


def rankings(M, attrs, results):
    """The catalogue, and for every measure one ranking of groups and one of periods. The page checks itself against these."""
    C, base = catalogue(M, attrs, results), []
    for m in C["measures"]:
        dim = next((d for d in m["dims"] if len(split(M, attrs, m["section"], d)) <= MOST and sure(M, attrs, m, d)), None)
        if dim:
            base.append({"measure": m["key"], "by": dim, "rows": rank(M, attrs, m, dim)})
        for q, ps in list(C["periods"].get(m["section"], {}).items())[:1]:
            base.append({"measure": m["key"], "freq": q, "rows": over_time(M, m, ps[-BACK:])})
    return {**C, "base": base}


def text(m, v):
    return f"{v:.1f}%" if m["unit"] == "%" else fmt(v, m["unit"]) + (f" {m['currency']}" if m["currency"] else "")


def publish(ctx, R, sections, hide):
    """Findings for the main measures and one table of all rankings, for the report."""
    M, D, rows = {m["key"]: m for m in R["measures"] if not sections or m["section"] in sections}, {d["key"]: d["title"] for d in R["dims"]}, []
    for b in R["base"]:
        m, r = M.get(b["measure"]), b["rows"]
        if not m or len(r) < 2 or r[0]["rank"] == r[-1]["rank"]:
            continue
        by = D[b["by"]] if "by" in b else FREQ_NAME[b["freq"]].capitalize()
        ends = [" and ".join(hide(x["label"]) for x in tied[:3]) + (f" and {len(tied) - 3} more" if len(tied) > 3 else "") for tied in ([x for x in r if x["rank"] == r[0]["rank"]], [x for x in r if x["rank"] == r[-1]["rank"]])]
        few = m["how"] in ("rate", "mean") and min(r[0]["n"], r[-1]["n"]) < FEW
        left = f"{m['left']} record(s) left out, because a needed value is {MISSED}" if m["left"] else ""
        name = m["name"] + (f" ({m['currency']})" if m["currency"] else "")
        rows.append([name, by, ends[0], text(m, r[0]["value"]), ends[1], text(m, r[-1]["value"]), len(r), "; ".join(filter(None, [f"Based on few records (under {FEW})" if few else "", left])) or "-"])
        if m["id"] in HEAD and sum(x["n"] for x in r) >= FEW:
            ctx.finding(f"{name} by {by.lower()}: highest for {ends[0]} with {text(m, r[0]['value'])}, lowest for {ends[1]} with {text(m, r[-1]['value'])}, among {len(r)} ranked.",
                        {"highest": r[0]["value"], "lowest": r[-1]["value"], "ranked": len(r), "records_highest": r[0]["n"], "records_lowest": r[-1]["n"], "formula": m["formula"]},
                        "low" if few else "medium", (f"Fewer than {FEW} records stand behind one of them, so the order may be chance." if few else "The order alone does not show that the difference is more than chance, or its cause.") + (f" {left}." if left else ""), "descriptive")
    if rows:
        ctx.caveat("Rankings by period count each section by its own main date. Leads, deals and quotations of the newest periods have had less time to convert or close.")
        ctx.table("Rankings", ["Measure", "Ranked by", "Highest", "Value", "Lowest", "Value", "Ranked", "Comment"], rows)
