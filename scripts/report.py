"""Checks written insights against evidence, then builds HTML and Markdown reports."""
import json, re, sys, time
from pathlib import Path

import dashboard
from crm import dashboard as crm_dashboard
from pacore import read_json, write_json

ASSETS = Path(__file__).resolve().parent.parent / "assets"
NUM = re.compile(r"(?<![\w.])[-+\u2212]?[$€£]?\d[\d,]*(?:\.\d+)?\s?(%|[KMB]\b|k\b|(?:thousand|million|billion)\b)?")
MULT = {"K": 1e3, "k": 1e3, "M": 1e6, "B": 1e9, "thousand": 1e3, "million": 1e6, "billion": 1e9}


def results_of(run, ds):
    """Results without 'page', the single values kept only for drawing: the number check must not accept them as evidence."""
    return {f.stem: {k: v for k, v in read_json(f).items() if k != "page"} for f in sorted((run / ds / "results").glob("*.json"))}


def numbers_in(o, out):
    if isinstance(o, bool) or o is None:
        return out
    if isinstance(o, (int, float)):
        out.add(float(o))
    elif isinstance(o, str):
        for m in NUM.finditer(o):
            v = parse(m)
            if v is not None:
                out.add(v[0])
    elif isinstance(o, dict):
        for k, v in o.items():
            numbers_in(k, out)
            numbers_in(v, out)
    elif isinstance(o, list):
        for v in o:
            numbers_in(v, out)
    return out


def parse(m):
    s, unit = m.group(0), m.group(1) or ""
    body = re.sub(r"[^\d.]", "", s[: len(s) - len(unit)] if unit else s)
    try:
        v = float(body)
    except ValueError:
        return None
    step = 10.0 ** -(len(body.split(".")[1]) if "." in body else 0)
    k = MULT.get(unit, 1)
    return v * k, step * k, unit


def supported(v, step, unit, pool):
    """True if v matches an evidence number at the precision it was written with."""
    tol = max(step * .51, 1e-9)
    if unit not in MULT and step == 1 and v >= 1000:       # 12,300 for 12,296 is fair rounding
        z = len(str(int(v))) - len(str(int(v)).rstrip("0"))
        tol = max(tol, .5 * 10 ** min(z, len(str(int(v))) - 2))
    return any(abs(v - abs(x) * f) <= tol for x in pool for f in ((1, 100) if unit == "%" or v <= 100 else (1,)))


MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
WHEN = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{4})\b", re.I)
UP, DOWN = r"grew|rose|increased|gained|up|climbed", r"fell|dropped|declined|decreased|shrank|down|lost"
MOVE = re.compile(rf"\b(?:({UP})|({DOWN}))(?: by)?(?: about| around)? (?=[$€£]?\d)", re.I)


def signed(o, key, out):
    """Evidence numbers that describe a change, with their sign."""
    if isinstance(o, dict):
        for k, v in o.items():
            signed(v, k if not isinstance(v, (int, float)) or key not in ("changes", "contributions") else key, out)
    elif isinstance(o, (int, float)) and not isinstance(o, bool) and re.search("change|relative|gap|difference|effect|contribution", str(key)):
        out.append(float(o))
    return out


def wording(text, facts, where, blob):
    """Dates that appear nowhere in the evidence, and rises written as falls or the reverse."""
    out = []
    for m in WHEN.finditer(text or ""):
        if f"{m[2]}-{MONTHS[m[1].lower()[:3]]:02d}" not in blob:
            out.append(f"{where}: {m[0]!r} does not appear in the evidence")
    for m in MOVE.finditer(text or ""):
        n = NUM.match(text, m.end())
        p = parse(n) if n else None
        if p:
            hit = [x for x in facts if supported(p[0], p[1], p[2], [x])]
            if hit and all((x < 0) == bool(m[1]) for x in hit):
                out.append(f"{where}: {(m[0] + n[0]).strip()!r} has the opposite direction in the evidence")
    return out


def check_one(run, ds):
    """Returns (insights or None, errors, warnings)."""
    f = run / ds / "insights.json"
    if not f.exists():
        return None, [f"{ds}: insights.json is missing"], []
    try:
        ins = read_json(f)
    except ValueError as e:
        return None, [f"{ds}: insights.json is not valid JSON ({e})"], []
    R = results_of(run, ds)
    if ds == "comparison":
        plan = read_json(run / "plan.json")
        for other in plan["datasets"]:
            for a, r in results_of(run, other).items():
                R[f"{other}/{a}"] = {**r, "findings": [{**x, "id": f"{other}/{x['id']}"} for x in r["findings"]]}
    known = {x["id"]: (a, x) for a, r in R.items() for x in r["findings"]}
    errors, warns = [], []
    for k in ("headline", "summary", "insights"):
        if not ins.get(k):
            errors.append(f"{ds}: '{k}' is empty")
    every = numbers_in([[x["statement"], x["evidence"]] for _, x in known.values()] + [r["tables"] for r in R.values()] +
                       [r.get("data", {}) for r in R.values()], set())
    def scan(text, pool, where):
        for m in NUM.finditer(text or ""):
            p = parse(m)
            if not p:
                continue
            v, step, unit = p
            if unit == "" and (v <= 12 and v == int(v) or 1900 <= v <= 2100 and "," not in m.group(0)):
                continue                           # counts such as "3 regions", and years
            if not supported(v, step, unit, pool):
                warns.append(f"{where}: {m.group(0).strip()!r} is not in the evidence")
    blob = json.dumps(R, ensure_ascii=False)
    facts = signed([], "", [])
    for _, x in known.values():
        signed(x["evidence"], "", facts)
    for k in ("headline", "summary"):
        warns += wording(ins.get(k), facts, f"{ds} {k}", blob)
    for k in ("limitations", "next_questions"):
        scan(" ".join(map(str, ins.get(k) or [])), every, f"{ds} {k}")
    scan(ins.get("headline"), every, f"{ds} headline")
    scan(ins.get("summary"), every, f"{ds} summary")
    for kind in ("insights", "recommendations"):
        for i, x in enumerate(ins.get(kind) or [], 1):
            where, ids = f"{ds} {kind[:-1]} {i}", x.get("finding_ids") or []
            if not ids:
                errors.append(f"{where}: cites no finding")
            for b in [j for j in ids if j not in known]:
                errors.append(f"{where}: unknown finding {b!r}")
            pool, mine = set(), []
            for j in [j for j in ids if j in known]:
                a, fd = known[j]
                numbers_in([fd["statement"], fd["evidence"], R[a]["tables"]], pool)
                signed(fd["evidence"], "", mine)
            body = " ".join(str(x.get(k) or "") for k in ("title", "text", "so_what", "action", "why", "expected_impact", "risk", "confidence"))
            scan(body, pool, where)
            warns += wording(body, mine, where, blob)
    return ins, errors, warns


LEVELS = {"ready": "Ready to share", "caveats": "Share with caveats", "revise": "Needs revision"}
WARNINGS = {"Few rows removed": "Many rows were removed in cleaning", "Target is complete": "The main measure has gaps", "Enough rows": "There are few rows",
            "Forecast beats the simplest method": "The forecast is no better than repeating the last value", "Forecast is plausible": "The forecast leaves the historical range"}


def verdict(run, ds, plan, R, ins, errors, warns):
    """One of three levels with its reasons. Code decides from evidence; a reviewer can lower it, never raise it."""
    fix, note = [], []
    if is_crm(ds):
        fix += R["crm"]["data"]["errors"]
        note += R["crm"]["data"]["open"]
    elif ds == "comparison":
        names = [n for n in (R["comparison"]["tables"][0]["columns"][1:] if R["comparison"]["tables"] else []) if n in plan["datasets"]]
        for n in names:
            other = results_of(run, n)
            v = verdict(run, n, plan, other, *check_one(run, n)) if other else {"level": "revise"}
            if v["level"] != "ready":
                (fix if v["level"] == "revise" else note).append(f"{n} is marked '{LEVELS[v['level']]}'; see its report")
        note += R["comparison"]["caveats"]
    else:
        checks = R.get("quality", {}).get("data", {}).get("checks", [])
        if not checks:
            fix.append("The quality checks did not run")
        fix += [f"Check failed: {c['check']} ({c['detail']})" for c in checks if c["status"] == "fail"]
        note += [f"{WARNINGS.get(c['check'], c['check'])}: {c['detail']}" for c in checks if c["status"] == "warn"]
        cfg, prof = plan["datasets"].get(ds, {}), run / ds / "profile.json"
        odd = read_json(prof).get("suspicious", []) if prof.exists() else []
        main = {x["text"] for x in odd if cfg.get("target") in x["columns"]}   # a few 999999s can be most of a total
        for q in cfg.get("questions", []):
            (fix if q in main else note).append(("Answer first, it changes the main measure: " if q in main else "Still unanswered: ") + q)
        for f in R.get("diagnostic", {}).get("findings", []):
            x = f["evidence"].get("relative")
            if x is not None and f["evidence"].get("reliable", True) and abs(x) > .5:
                note.append(f"The main measure changed by {100 * x:+.0f}%. Confirm that no records are missing or doubled")
    if ins is None:
        fix.append("The written interpretation is missing")
    else:
        fix += errors + [f"Wording not supported: {w}" for w in warns]
        weak = {f["id"] for r in R.values() for f in r["findings"] if f["strength"] == "low"}
        for x in ins.get("insights") or []:
            ids = x.get("finding_ids") or []
            if ids and all(i in weak for i in ids):
                note.append(f"'{x.get('title', 'An insight')}' rests only on weak evidence")
        rv = ins.get("review") or {}
        notes = [rv["notes"]] if isinstance(rv.get("notes"), str) else rv.get("notes") or []
        if rv.get("level") in ("caveats", "revise"):
            (fix if rv["level"] == "revise" else note).extend(f"Reviewer: {x}" for x in notes or ["concerns were raised without details"])
    level = "revise" if fix else "caveats" if note else "ready"
    return {"level": level, "label": LEVELS[level], "fix": fix, "caveats": note}


def is_crm(ds):
    return ds == "crm" or ds.startswith("crm-")


def targets(run):
    names = list(read_json(run / "plan.json")["datasets"])
    names += sorted(f.name for f in run.glob("crm*") if is_crm(f.name) and (f / "results" / "crm.json").exists())
    return names + (["comparison"] if (run / "comparison" / "results").exists() else [])


def cmd_check(a):
    run, bad = Path(a.run), 0
    for ds in targets(run):
        _, e, w = check_one(run, ds)
        bad += len(e) + len(w)
        print(f"{ds}: " + ("all citations and numbers match the evidence (reasoning still needs your own read)" if not e + w else ""))
        for x in e:
            print(f"  ERROR   {x}")
        for x in w:
            print(f"  CHECK   {x}")
    if bad:
        sys.exit(2)


def cmd_report(a):
    run = Path(a.run)
    plan, names = read_json(run / "plan.json"), targets(run)
    got = {ds: check_one(run, ds) for ds in names}
    errs = [x for _, e, _ in got.values() for x in e]
    if errs and not a.draft:
        print("\n".join(errs))
        sys.exit("error: fix these first, or build a draft without written insights using --draft")
    out = run / "reports"
    out.mkdir(exist_ok=True)
    tpl = (ASSETS / "report.html").read_text(encoding="utf-8")
    links = [{"name": n, "file": f"{n}.html"} for n in names]
    index = []
    cubes = {} if a.no_dashboard else dashboard.cubes(run, plan, names, not a.no_points)
    for f in ["dashboard.html", "dashboard.pdf", "analysis.xlsx", *[f"{n}.pdf" for n in names], *[f"{n}-dashboard.{x}" for n in names for x in ("html", "pdf")]]:
        (out / f).unlink(missing_ok=True)     # never leave a file that shows older figures
    for ds in names:
        ins, e, w = got[ds]
        ins = None if e else ins
        R = results_of(run, ds)
        if not R:
            print(f"{ds}: skipped, it has no results")
            continue
        order = ["descriptive", "timeseries", "explorer", "inference", "segmentation", "customer", "text", "diagnostic", "experiment", "forecaster", "modeler", "prescriptive", "crm_compare", "crm_changes", "crm_rankings", "crm"]
        agents = sorted((x for x in R if x not in ("cleaner", "quality")), key=lambda x: order.index(x) if x in order else 99)
        v = verdict(run, ds, plan, R, ins, e if got[ds][0] else [], w)
        page = {"name": ds, "verdict": v, "title": "Comparison" if ds == "comparison" else ("CRM report" + ds[3:].replace("-", ": ", 1)) if is_crm(ds) else ds.replace("_", " "), "question": plan["question"], "date": time.strftime("%Y-%m-%d"),
                "plan": plan["datasets"].get(ds, {"file": ", ".join(R["crm"]["data"]["files"])} if is_crm(ds) else {}), "insights": ins, "unverified": w, "links": links if len(links) > 1 else [], "dash": dashboard.href(ds, len(cubes)) if ds in cubes else "dashboard.html" if len(cubes) > 1 else "", "crm": is_crm(ds) and not a.no_dashboard and (run / ds / "analysis.json").exists(),
                "kpis": R.get("crm" if is_crm(ds) else "descriptive", {}).get("data", {}).get("kpis", []),
                "results": [{"agent": x, "stage": R[x].get("stage", x if x == "comparison" else "descriptive"), **{k: R[x][k] for k in ("findings", "tables", "charts", "caveats")}} for x in agents],
                "shared": R.get("comparison", {}).get("data", {}).get("shared"), "cleaning": R.get("cleaner"), "checks": R.get("quality", {}).get("data", {}).get("checks", [])}
        blob = json.dumps(page, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\u0021--")
        title = page["title"].replace("&", "&amp;").replace("<", "&lt;")
        (out / f"{ds}.html").write_text(tpl.replace("__TITLE__", title).replace("__DATA__", blob), encoding="utf-8")
        (out / f"{ds}.md").write_text(markdown(page), encoding="utf-8")
        index.append(page)
        print(f"{out / (ds + '.html')}" + ("" if ins else "  (draft: no written insights)") + (f"  ({len(w)} wording check(s) open)" if w else ""))
        print(f"  Verdict: {v['label']}" + "".join(f"\n    - {x}" for x in v["fix"] + v["caveats"]))
    if not a.no_dashboard:
        css, js = dashboard.shared(tpl)
        for p in [p for p in index if is_crm(p["name"])]:
            if not (run / p["name"] / "analysis.json").exists():
                print(f"{p['name']}: no CRM dashboard, because its results come from an older version. Run 'crm' again")
                continue
            try:
                f = crm_dashboard.build(run, p["name"], p, out / f"{p['name']}-dashboard.html", css, js, a.contacts)
                print(f"CRM dashboard: {f}\n  It holds names and record values" + (", with emails, phones, addresses and notes." if a.contacts else ", but no emails, phones, addresses or notes.") + " Share it only with people who may see them.")
            except Exception as e:                       # a dashboard problem must never cost the user the report
                print(f"{p['name']}: the CRM dashboard could not be built ({type(e).__name__}: {e})")
    if len(index) > 1:
        blob = json.dumps({"index": [{"name": p["name"], "verdict": p["verdict"], "title": p["title"], "headline": (p["insights"] or {}).get("headline", ""),
                                      "kpis": p["kpis"][:3]} for p in index], "dash": bool(cubes), "date": time.strftime("%Y-%m-%d"), "question": plan["question"]},
                          ensure_ascii=False).replace("</", "<\\/")
        (out / "index.html").write_text(tpl.replace("__TITLE__", "Analysis overview").replace("__DATA__", blob), encoding="utf-8")
        print(out / "index.html")
    if cubes:
        made = dashboard.build(run, out, (ASSETS / "dashboard.html").read_text(encoding="utf-8"), tpl, index, plan, cubes, time.strftime("%Y-%m-%d"), not a.no_points, a.ids)
        print("\n".join(f"Dashboard: {f}" for f in made))
        if a.ids:
            print("  The rankings name records by their ID columns, because of --ids. Share it only with people who may see them.")

    write_json(run / "report.json", {"pages": index, "cubes": cubes})      # what 'export' turns into PDF and Excel


def markdown(p):
    cell = lambda v: str(v).replace("|", "\\|").replace("\n", " ")
    L, i = [f"# {p['title']}", "", p["date"] + (f" | {p['question']}" if p["question"] else ""), ""], p["insights"]
    v = p["verdict"]
    L += [f"**Verdict: {v['label']}**", ""] + [f"- {x}" for x in v["fix"] + v["caveats"]] + ([""] if v["fix"] + v["caveats"] else [])
    if i:
        L += [f"**{i['headline']}**", "", i["summary"], "", "## Key insights", ""]
        for x in i["insights"]:
            L += [f"### {x['title']}", "", x["text"], ""] + ([f"What it means: {x['so_what']}", ""] if x.get("so_what") else []) + \
                 [f"Confidence: {x.get('confidence', 'not stated')}. Evidence: {', '.join(x['finding_ids'])}", ""]
        if i.get("recommendations"):
            L += ["## Recommendations", ""]
            for n, x in enumerate(i["recommendations"], 1):
                L.append(f"{n}. **{x['action']}** {x.get('why', '')}" + (f" Expected impact: {x['expected_impact']}" if x.get("expected_impact") else "")
                         + (f" Risk: {x['risk']}" if x.get("risk") else ""))
            L.append("")
        for k, h in (("limitations", "Limitations"), ("next_questions", "Open questions")):
            if i.get(k):
                L += [f"## {h}", ""] + [f"- {x}" for x in i[k]] + [""]
    else:
        L += ["*Draft: automatic findings only.*", ""]
    L += ["## Detailed findings", ""]
    for r in p["results"]:
        L += [f"### {r['agent'].capitalize()}", ""] + [f"- [{f['id']}] {f['statement']}" + (f" *{f['caveat']}*" if f.get("caveat") else "") for f in r["findings"]]
        L += [f"- Note: {c}" for c in r["caveats"]] + [""]
        for t in r["tables"]:
            L += [f"**{t['title']}**", "", "| " + " | ".join(map(cell, t["columns"])) + " |", "|" + "---|" * len(t["columns"])]
            L += ["| " + " | ".join(map(cell, row)) + " |" for row in t["rows"]] + [""]
    if p["cleaning"]:
        L += ["## Data cleaning", ""] + ([f"- {x['action']}: {x['count']:,}" + (f" ({x['detail']})" if x["detail"] else "") for x in p["cleaning"]["data"].get("log", [])] or ["- No changes were needed."]) + [""]
    if p["checks"]:
        L += ["## Quality checks", ""] + [f"- {c['status'].upper()}: {c['check']}. {c['detail']}" for c in p["checks"]]
    return "\n".join(L)
