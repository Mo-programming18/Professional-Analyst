"""Runs the CRM steps across the cleaned tables of a run: records, links, KPIs, quality, results."""
import time
from pathlib import Path

import pandas as pd

from pacore import MISSED, Context, file_hash, fmt, load_tables, read_json, slug, write_json
from crm import history, link, quality, rankings, records
from crm.analysis import analyse
from crm.compare import compare
from crm.insights import hide, interpret
from crm.kpis import Model, affected, calculate
from crm.schema import SECTIONS
from crm.scope import attributes

OLD = 30        # days without new records before the report date is questioned


def load(run, ds, cfg):
    src = read_json(run / ds / "profile.json")["source"]
    if not (run / ds / "clean.pkl").exists():
        raise ValueError(f"{ds} has not been analysed yet; run the plan first")
    if not Path(src["path"]).exists() or file_hash(src["path"]) != src["sha256"]:
        raise ValueError(f"The source file of {ds} was moved or changed since it was profiled. Profile it again")
    clean, rows = pd.read_pickle(run / ds / "clean.pkl"), pd.read_pickle(run / ds / "source_rows.pkl")
    raw = load_tables(src["path"], src.get("encoding"), src.get("table"))[0][1].loc[rows].reset_index(drop=True)
    return clean, raw


def value_text(k):
    if k["state"] == "not_calculable":
        return "Not calculable"
    if k["unit"] == "%":
        return f"{k['value']:.1f}%" + (f" in {k['currency']}" if k["currency"] else "")
    return fmt(k["value"], k["unit"]) + (f" {k['currency']}" if k["currency"] else "")


safe = lambda ids: [i if "@" not in i else "(an email address)" for i in ids]


def some(ids, n=10):
    return ", ".join(safe(ids[:n])) + (f" and {len(ids) - n} more" if len(ids) > n else "")


def derive_customers(frames):
    """Without a customer table, only converted leads or the buyers in confirmed sales are customers."""
    lead, sale = frames.get("leads"), frames.get("sales")
    if lead is not None and "status" in lead and lead["status"].eq("converted").any():
        f = lead[lead["status"].eq("converted")]
        return f[[c for c in ("_ds", "_row", "_key", "id", "name", "email", "phone", "type", "industry", "company", "owner") if c in f]].reset_index(drop=True).copy(), "converted leads"
    if sale is not None and "status" in sale and "customer" in sale:
        f = sale[sale["status"].eq("confirmed") & sale["customer"].notna()].drop_duplicates("customer")
        if len(f):
            return f[["_ds", "_row"]].assign(id=f["customer"], _key=f["customer"]).reset_index(drop=True), "buyers in confirmed sales"
    return None, ""


def report_date(o, frames, questions):
    if o.get("date"):
        return o["date"]
    today = time.strftime("%Y-%m-%d")
    seen = [f[c].dropna() for f in frames.values() for c in ("created", "since", "done", "start") if c in f]
    seen = [d[d <= pd.Timestamp(today)].max() for d in seen]
    last = max((d for d in seen if pd.notna(d)), default=None)
    if last is not None and (pd.Timestamp(today) - last).days > OLD:
        questions.append({"text": f"The newest record is from {last.date()}. Is this an older export, and which report date should be used instead of {today}?",
                          "fix": f"*.crm.date={last.date()}", "fields": []})
    return today


def build(run, name, sets, sections=None, compared=(), keep=None):
    """sets: {dataset: its CRM plan}. Writes RUN/<name>/ and returns the results of all steps."""
    frames, conflicts, questions, errors, logs, seen, approved, options = {}, [], [], [], [], [], {}, {}
    for ds, cfg in sets.items():
        p, o = cfg["crm"], cfg["crm"]["options"]
        options.update({k: v for k, v in o.items() if k in ("date", "idle_days", "lost_days")})
        questions += [{**q, "fix": q["fix"] and f"{ds}.{q['fix']}"} for q in p["questions"]]
        clean, raw = load(run, ds, cfg)
        parts = {}
        for sec, entry in p["sections"].items():
            try:
                parts[sec] = records.frame(ds, clean, raw, sec, entry, o, cfg["cleaning"].get("blank", {}))
                new = sorted(set(parts[sec]["status_text"][parts[sec]["status"].isna()].dropna())) if "status_text" in parts[sec] else []
                if new and not any([sec, "status"] in q["fields"] for q in p["questions"]):
                    questions.append({"text": f"What do these {SECTIONS[sec]['one']} statuses mean: {', '.join(new[:8])}?", "fix": f"{ds}.crm.status.{entry['fields']['status']}=" + ";".join(f"{v}>?" for v in new[:8]), "fields": [[sec, "status"]]})
            except Exception as e:
                errors.append(f"{SECTIONS[sec]['title']} from {ds} could not be read: {type(e).__name__}: {e}")
        if len(parts) > 1:
            parts = records.split_flat(parts, p["sections"])
        for sec, f in parts.items():
            source = float(f["amount"].sum()) if "amount" in f else None
            r, c, q = records.collapse(f, sec, o.get("totals"))
            conflicts += c
            questions += [{**x, "fix": f"{ds}.{x['fix']}"} for x in q]
            if source is not None:                    # every amount is kept, repeated on another row, or reported as unresolved
                same = f[f["_key"].isin(r.loc[r["amount"].notna(), "_key"])]
                if o.get("totals") != "add":
                    lost = float(f["amount"].sum() - same["amount"].sum())
                    twice = float(same["amount"].sum() - same.groupby("_key")["amount"].first().sum())
                else:
                    lost, twice = source - float(r["amount"].sum()), 0.0
                if abs(source - lost - twice - r["amount"].sum()) > 1e-6 * max(1, abs(source)):
                    errors.append(f"The amounts of {SECTIONS[sec]['title'].lower()} do not add up to the cleaned data")
            if f["_key"].nunique() != len(r):
                errors.append(f"Records of {SECTIONS[sec]['title'].lower()} were lost while grouping")
            for col, target in o["links"].items():
                approved.update({(sec, x): tuple(target) for x, c0 in p["sections"][sec]["fields"].items() if c0 == col})
            frames[sec] = pd.concat([frames[sec], r], ignore_index=True) if sec in frames else r
            seen.append([SECTIONS[sec]["title"], ds, len(r), ", ".join(f"{k} = {v}" for k, v in p["sections"][sec]["fields"].items())])
        log = read_json(run / ds / "results" / "cleaner.json")["data"]["log"]
        logs += [[ds, x["action"], x["count"]] for x in log]
        for way in ("missing", "outliers"):
            if cfg["cleaning"].get(way) in ("median", "cap", "remove"):
                text = {"median": "missing numbers were filled in with medians at your request, so totals include values that are not in the source",
                               "cap": "extreme values were capped at your request", "remove": "rows with extreme values were removed at your request"}[cfg["cleaning"][way]]
                questions.append({"text": f"{ds}: {text}.", "fix": None, "fields": [], "note": True})
    if not frames:
        raise ValueError("no CRM section could be read. " + "; ".join(errors))
    derived = ""
    if "customers" not in frames:
        c, derived = derive_customers(frames)
        if c is not None:
            frames["customers"] = c
            seen.append([SECTIONS["customers"]["title"], "derived", len(c), f"Taken from {derived}, because there is no customer table"])
    links, more = link.connect(frames, conflicts, approved)
    for q in more:                                      # suggest the user's own column name, not the field name
        if q["fix"]:
            sec, x = q["fields"][0][0], q["fix"].split(".")[2].split("=")[0]
            ds, c = next((d, e["crm"]["sections"][sec]["fields"][x]) for d, e in sets.items() if x in e["crm"]["sections"].get(sec, {}).get("fields", {}))
            q["fix"] = f"{ds}.crm.link.{c}={q['fix'].split('=')[1]}"
    questions += more
    date = report_date(options, frames, questions)
    M = Model(frames, links, date, options)
    kpis, failed = calculate(M)
    attrs = attributes(frames)
    lost = [s for s in sections or [] if s not in frames]
    if lost:
        raise ValueError(f"these data have no {', '.join(lost)}; choose from {', '.join(frames)}")
    goals = [g for g in ("descriptive", "diagnostic", "predictive", "prescriptive") if any(g in c["goals"] for c in sets.values())]
    A = analyse(M, attrs, goals, sections)
    ranked = rankings.rankings(M, attrs, kpis)
    C = [compare(M, attrs, x) for x in compared]
    problems, full, twins = quality.check(frames, conflicts)
    out = run / name
    for sec, f in frames.items():
        (out / "records").mkdir(parents=True, exist_ok=True)
        f.to_pickle(out / "records" / f"{sec}.pkl")
    write_json(out / "mapping.json", {"sections": {ds: c["crm"]["sections"] for ds, c in sets.items()}, "unknown": {ds: c["crm"]["unknown"] for ds, c in sets.items()}, "questions": questions, "report_date": date})
    write_json(out / "links.json", links)
    write_json(out / "kpis.json", kpis)
    write_json(out / "quality.json", {"problems": problems, "completeness": full, "possible_duplicates": twins, "conflicts": conflicts})
    show = lambda xs: [x for x in xs if not sections or x["section"] in sections]
    for f in (out / "results").glob("crm*.json"):
        f.unlink()                                    # an analysis that no longer runs must not leave its old result
    results = [publish(run, name, date, seen, show(kpis), show(problems), show(full), show(twins), links, questions, logs, errors + failed, sets)]
    more, insights = explain(run, name, A, C, ranked, sections)
    old = history.save(keep or out / "history", date, results[0]["data"]["files"], kpis, insights)
    write_json(out / "analysis.json", {**A, "rankings": ranked, "insights": insights, "comparisons": C, "sections": sections, "options": options, "date": date, "history": old, "attributes": sorted({a for x in attrs.values() for a in x})})
    return results + more


def explain(run, name, A, C, ranked, sections=None):
    """Findings, charts and tables of the four analyses, one result file per kind."""
    ctx = {s: Context(f"crm_{a}", run, name, {}, {"columns": {}}, {}) for s, a in (("descriptive", "changes"), ("diagnostic", "causes"), ("predictive", "forecast"), ("prescriptive", "actions"))}
    insights = interpret(A, lambda stage, text, ev, strength, cav: ctx[stage].finding(hide(text), ev, strength, cav and hide(cav), stage))
    for s in A["series"]:
        if sum(v is not None for v in s["values"]) > 2:
            gone = [p for p, v in zip(s["periods"], s["values"]) if v is None]
            ctx["descriptive"].chart("line", s["name"], "Complete periods only." + (f" Gap: amounts are {MISSED} in {', '.join(gone[:6])}." if gone else ""), x=s["periods"], unit="", series=[{"name": s["name"], "values": s["values"]}])
            if s["left"]:
                ctx["descriptive"].caveat(f"{s['name']}: {s['left']} confirmed sale(s) without an amount or currency are not in this trend.")
    for p in A["parts"]:
        s = p["splits"][0]
        ctx["diagnostic"].chart("bar", f"{p['name']}: change from {p['before']} to {p['period']} by {s['title'].lower()}", "The parts add up to the whole change.", labels=[hide(str(k)) for k, _ in s["all"]], values=[v for _, v in s["all"]], unit="", signed=True)
    for f in A["forecasts"]:
        s = next(x for x in A["series"] if x["id"] == f["metric"])
        past, pad = s["values"][-24:], [None] * (len(s["values"][-24:]) - 1)
        ctx["predictive"].chart("line", f"{f['name']}: history and forecast", "The shaded area is the range expected about 80% of the time, from past forecast errors.", x=s["periods"][-24:] + f["periods"], unit="",
                                series=[{"name": "Actual", "values": past + [None] * len(f["periods"])}, {"name": "Forecast", "values": pad + [past[-1]] + f["forecast"]}],
                                band={"lo": pad + [past[-1]] + f["low"], "hi": pad + [past[-1]] + f["high"]})
    for x in A["no_forecast"]:
        ctx["predictive"].caveat(x)
    out = list(ctx.items())
    r = Context("crm_rankings", run, name, {}, {"columns": {}}, {})
    rankings.publish(r, ranked, sections, hide)
    out.append(("descriptive", r))
    if C:
        c = Context("crm_compare", run, name, {}, {"columns": {}}, {})
        for x in C:
            num = lambda v, r, few=False: "Not calculable" if v is None else (f"{v:.1f}%" if r["unit"] == "%" else fmt(v)) + (" *" if few else "")
            two = len(x["groups"]) == 2
            c.table(f"{x['title']}", ["KPI", *[hide(g) for g in x["groups"]], *(["Difference"] if two else [])],
                    [[r["name"] + (f" ({r['currency']})" if r["currency"] else ""), *[num(v, r, few) for v, few in zip(r["values"], r["few"])],
                      *([("-" if r["difference"] is None else (f"{r['difference']:+,.1f} points" if r["unit"] == "%" else ("+" if r["difference"] > 0 else "") + fmt(r["difference"])) + (f" ({r['relative']:+.0f}%)" if r["relative"] is not None else ""))] if two else [])] for r in x["rows"]])
            for r in x["rows"]:
                if r["difference"]:
                    a, b = r["values"]
                    c.finding(f"{r['name']}{' (' + r['currency'] + ')' if r['currency'] else ''}: {num(b, r)} for {hide(x['groups'][1])}, against {num(a, r)} for {hide(x['groups'][0])}.", {"values": r["values"], "difference": r["difference"], "relative": r["relative"]},
                              "medium" if any(r["few"]) else "high", "Rests on few records." if any(r["few"]) else None, "descriptive")
            for n in x["notes"]:
                c.caveat(n)
        out.append(("descriptive", c))
    done = []
    for stage, c in out:
        if c.out["findings"] or c.out["tables"] or c.out["caveats"]:
            c.out["status"], c.out["stage"] = "done", stage
            write_json(run / name / "results" / f"{c.agent}.json", c.out)
            done.append(c.out)
    return done, insights


def publish(run, name, date, seen, kpis, problems, full, twins, links, questions, logs, errors, sets):
    """Findings, tables and charts in the shape the reports already read. Holds no emails, phones or addresses."""
    ctx = Context("crm", run, name, {}, {"columns": {}}, {})
    title = lambda s: SECTIONS[s]["title"]
    for k in kpis:
        if k["state"] == "not_calculable" or k["groups"]:
            continue
        parts = f" ({k['numerator']:,} of {k['denominator']:,})" if k["unit"] == "%" and isinstance(k["numerator"], int) and "growth" not in k["id"] else ""
        ctx.finding(f"{k['name']}{' for ' + k['group'] if k['group'] else ''}: {value_text(k)}{parts}, {k['period']}.",
                    {x: k[x] for x in ("value", "numerator", "denominator", "currency", "left_out", "formula")},
                    "medium" if k["left_out"] or k["note"] else "high", " ".join(filter(None, [f"{k['left_out']} record(s) left out: {k['left_reason']}." if k["left_out"] else "", k["note"] and k["note"] + "."])) or None, "descriptive")
    for k in kpis:
        if k["groups"]:
            t = k["groups"][0]
            ctx.finding(f"{k['name']}: {t['label']} is the largest group with {t['count']:,} of {k['value']:,} records.", {"count": t["count"], "total": k["value"], "share": t["share"]}, stage="descriptive")
            if len(k["groups"]) > 1:
                ctx.chart("bar", k["name"], "Number of records", labels=[g["label"] for g in k["groups"][:12]], values=[g["count"] for g in k["groups"][:12]], unit="")
    for x in problems:
        ctx.finding(f"{title(x['section'])}: {x['check'][0].lower() + x['check'][1:] if not x['check'].startswith(MISSED) else x['check']} in {x['count']:,} record(s).",
                    {"count": x["count"], "share": x["share"]}, "high", f"Affects {', '.join(x['affects'])}." if x["affects"] else None, "diagnostic")
    ctx.table("Recognised sections", ["Section", "Dataset", "Records", "Columns used"], seen)
    ctx.table("KPIs", ["KPI", "Section", "Value (calculated)", "Period", "Formula", "Records used", "Left out", "Comment"],
              [[k["name"] + (f": {k['group']}" if k["group"] else ""), title(k["section"]), value_text(k) + (f" ({k['currency']})" if k["state"] == "not_calculable" and k["currency"] else ""), k["period"], k["formula"], len(k["records"]), k["left_out"], k.get("reason") or "; ".join(filter(None, [k["left_reason"], k["note"]])) or "-"] for k in kpis])
    for k in kpis:
        if k["groups"]:
            ctx.table(k["name"], ["Group", "Records", "Share"], [[g["label"], g["count"], f"{100 * g['share']:.1f}%"] for g in k["groups"]])
    ctx.table("Data completeness", ["Section", "Filled values", "Expected values", "Complete"], [[title(x["section"]), x["filled"], x["expected"], "-" if x["share"] is None else f"{100 * x['share']:.1f}%"] for x in full])
    if problems:
        ctx.table("Data quality problems", ["Section", "Problem", "Records", "Share", "Record IDs", "Affected KPIs"],
                  [[title(x["section"]), x["check"], x["count"], f"{100 * x['share']:.1f}%", some(x["ids"]), ", ".join(x["affects"]) or "-"] for x in problems])
        ctx.caveat("Email and phone checks look at the form only. They cannot tell whether an address or number works.")
    if twins:
        ctx.table("Possible duplicates (not merged)", ["Section", "Same", "Record IDs"], [[title(x["section"]), x["same"], some(x["ids"])] for x in twins[:200]])
    if links:
        ctx.table("Links between sections", ["From", "To", "Matched by", "Matched", "Unmatched", "Unclear", MISSED, "Used"],
                  [[title(x["from"]), title(x["to"]), x["by"], x["matched"], x["unmatched"], x["ambiguous"], x["empty"], "Yes" if x["used"] else "No"] for x in links])
    if logs:
        ctx.table("Cleaning log", ["Dataset", "Action", "Values"], logs)
    ctx.caveat(f"Report date: {date}. Overdue activities and periods are measured from it.")
    if any(k["id"] == "actual_revenue" and k["value"] is not None for k in kpis):
        ctx.caveat("Actual revenue uses the totals as given in the source, so it includes tax if they do.")
    open_points = []
    for q in questions:
        names = [n for f in q["fields"] for n in affected(*f)]
        open_points.append(("" if q.get("note") else "Still unanswered: ") + q["text"] + (f" Affects {', '.join(dict.fromkeys(names))}." if names else ""))
        ctx.caveat(open_points[-1])
    head = [k for i in ("total_leads", "total_customers", "total_opportunities", "total_sales", "actual_revenue", "expected_revenue", "lead_conversion", "win_rate") for k in kpis if k["id"] == i and k["value"] is not None]
    ctx.out["data"] = {"errors": errors, "open": open_points, "questions": questions, "kpis": [{"label": k["name"] + (f" ({k['currency']})" if k["currency"] else ""), "value": k["value"], "unit": k["unit"]} for k in head[:8]],
                       "files": list(dict.fromkeys(c["file"] for c in sets.values()))}
    ctx.out["status"], ctx.out["stage"] = "done", "descriptive"
    write_json(run / name / "results" / "crm.json", ctx.out)
    return ctx.out


def grouping(datasets):
    """{result folder: datasets}. Two tables for one section are never mixed unless the user puts them in one group."""
    have = {ds: c for ds, c in datasets.items() if c.get("crm", {}).get("sections")}
    if not have:
        raise ValueError("no CRM section was recognised. Set one with --set DATASET.crm.section=leads, then run again")
    groups = {}
    for ds, c in have.items():
        groups.setdefault(c["crm"]["options"].get("group"), {})[ds] = c
    owner = {}
    for ds, c in groups.get(None, {}).items():
        for sec in c["crm"]["sections"]:
            if sec in owner:
                raise ValueError(f"{owner[sec]} and {ds} both hold {SECTIONS[sec]['title'].lower()}. If they belong to one CRM, put every table of it in one group, for example --set *.crm.group=main. "
                                 "If not, give each CRM its own group name")
            owner[sec] = ds
    return {"crm" if g is None or len(groups) == 1 else f"crm-{slug(g)}": x for g, x in groups.items()}
