"""Runs the whole pipeline on generated data whose right answers are known.  python selftest.py [main spss dashboard crm]"""
import json, math, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import selftest_crm

PA, FAILED = Path(__file__).with_name("pa.py"), []


def pa(*a, code=0):
    r = subprocess.run([sys.executable, str(PA), *map(str, a)], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != code:
        FAILED.append(f"pa.py {a[0]} exited {r.returncode}, expected {code}: {(r.stdout + r.stderr)[-600:]}")
    return r.stdout + r.stderr


def ok(name, cond, got=""):
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else f"  got: {got}"))
    if not cond:
        FAILED.append(name)


def result(run, ds, agent):
    return json.loads((run / ds / "results" / f"{agent}.json").read_text(encoding="utf-8"))


def make(d):
    r = np.random.default_rng(5)
    days = pd.date_range("2023-01-01", "2025-12-10")
    n = 6000
    s = pd.DataFrame({"order_date": np.sort(r.choice(days, n)), "region": r.choice(["North", "South", "East"], n)})
    s = s[~((s.region == "North") & (s.order_date >= "2025-01-01") & (r.random(n) < .7))].reset_index(drop=True)
    n = len(s)
    s.insert(0, "order_id", [f"X{i}" for i in range(n)])
    s["quantity"], s["unit_price"] = r.integers(1, 6, n), r.uniform(5, 50, n).round(2)
    s["revenue"] = (s.quantity * s.unit_price).round(2)
    truth = {"rows": n, "revenue": s.revenue.sum(),
             "north25": s.revenue[(s.region == "North") & (s.order_date >= "2025-01-01")].sum()}
    m = s.assign(order_date=s.order_date.dt.strftime("%d/%m/%Y"), revenue=s.revenue.map("${:,.2f}".format))
    m.loc[:30, "region"] = m.loc[:30, "region"].str.upper()
    pd.concat([m, m.head(25)]).to_csv(d / "sales.csv", index=False)
    s.assign(revenue=s.revenue * 1.3).to_excel(d / "branch.xlsx", index=False)
    g = r.choice(["control", "new"], 3000)
    pd.DataFrame({"variant": g, "spend": r.normal(20, 6, 3000) + 1.5 * (g == "new")}).round(2).to_csv(d / "test.csv", index=False)
    k = 1200
    pd.DataFrame({"date": pd.date_range("2024-01-01", periods=k, freq="12h"), "team": r.choice(list("ABC"), k),
                  "load": r.normal(50, 9, k), "sales": r.normal(100, 15, k)}).to_csv(d / "noise.csv", index=False)
    o = pd.DataFrame({"case_id": [f"K{i}" for i in range(400)], "start_date": pd.date_range("2024-01-01", periods=400), "city": r.choice(["Amman", "Irbid"], 400),
                      "age": r.integers(18, 80, 400), "done_pct": r.integers(0, 101, 400), "quantity": r.integers(1, 9, 400), "cost": r.uniform(10, 90, 400).round(2)})
    o["end_date"] = o.start_date + pd.to_timedelta(r.integers(0, 9, 400), "D")
    truth["cost"] = o.cost[5:].sum()
    o.loc[:4, "cost"], o.loc[10:11, "age"], o.loc[20:22, "done_pct"], o.loc[30:33, "quantity"], o.loc[40, "city"] = 999999, 212, 340, -1, "TBD"
    o.loc[50:51, "end_date"] = pd.Timestamp("2023-01-01")
    o.to_csv(d / "odd.csv", index=False)
    (d / "ragged.csv").write_text("a,b\n1,2\n3,4,5,6\n7,8\n")
    return truth


def make_spss(d):
    """A survey with labels, levels and missing codes whose right answers are known."""
    import pyreadstat
    r = np.random.default_rng(11)
    n = 600
    region, sex = r.integers(1, 4, n).astype(float), r.integers(1, 3, n).astype(float)
    score = np.clip(r.integers(1, 6, n) + (region == 1) * r.integers(0, 3, n), 1, 5).astype(float)
    df = pd.DataFrame({"score": score, "region": region, "sex": sex, "income": (2000 + 300 * (sex == 1) + r.normal(0, 400, n)).round(), "before": r.normal(50, 5, n)})
    df["after"] = df["before"] + 2 + r.normal(0, 3, n)
    df.loc[:19, "score"], df.loc[20:24, "score"], df.loc[0:4, "income"] = 99, 98, -9
    kw = dict(file_label="Survey", column_labels={"score": "Overall satisfaction", "region": "المنطقة", "sex": "Gender"},
              variable_value_labels={"score": {1: "Very bad", 2: "Bad", 3: "Neutral", 4: "Good", 5: "Very good", 98: "Don't know", 99: "Refused"},
                                     "region": {1: "North", 2: "South", 3: "East"}, "sex": {1: "Male", 2: "Female"}})
    keep = dict(missing_ranges={"score": [{"lo": 98, "hi": 99}], "income": [-9]},
                variable_measure={"score": "ordinal", "region": "nominal", "sex": "nominal", "income": "scale", "before": "scale", "after": "scale"})
    pyreadstat.write_sav(df, str(d / "survey.sav"), **kw, **keep)
    pyreadstat.write_sav(df, str(d / "packed.zsav"), row_compress=True, **kw, **keep)
    pyreadstat.write_por(df.rename(columns=str.upper), str(d / "old.por"), column_labels={"SCORE": "Overall satisfaction"})
    return df


def spss_tests(tmp):
    from scipy import stats
    import spss
    src, run = tmp / "in", tmp / "run"
    src.mkdir()
    raw = make_spss(src)
    before = {f.name: f.read_bytes() for f in src.iterdir()}
    pa("profile", src, "--out", run)
    P = {x: json.loads((run / x / "profile.json").read_text(encoding="utf-8")) for x in ("survey", "packed", "old")}
    c = P["survey"]["columns"]
    ok("SPSS labels and levels are read", c["score"]["label"] == "Overall satisfaction" and c["score"]["level"] == "ordinal" and c["region"]["label"] == "المنطقة", c["score"])
    ok("SPSS missing codes are not counted as answers", c["score"]["missing"] == 25 and c["income"]["missing"] == 5 and sum(c["score"]["user_missing"].values()) == 25, c["score"])
    ok("A .zsav file reads the same as a .sav file", P["packed"]["columns"] == c)
    ok("A .por file is read", P["old"]["rows"] == 600 and "SCORE" in P["old"]["columns"], P["old"]["rows"])
    pa("plan", run, "--set", "survey.tests=income~sex; region*sex; before<>after")
    pa("run", run, "--approved")
    ok("The original files never change", before == {f.name: f.read_bytes() for f in src.iterdir()})
    codes, meta = spss.read(run / "survey" / "clean_codes.sav")
    ok("The cleaned SPSS file keeps codes and metadata", not spss.same_meta(spss.read(src / "survey.sav")[1], meta) and set(codes["score"]) >= {98.0, 99.0}, meta["variables"]["score"])
    T = {t["what"]: t for t in result(run, "survey", "inference")["data"]["tests"]}
    good = raw[raw["income"] != -9]
    a, b = good[good.sex == 1].income, good[good.sex == 2].income
    ok("The t-test matches scipy", math.isclose(T["income by sex"]["p"], stats.ttest_ind(a, b, equal_var=False).pvalue, rel_tol=1e-9), T["income by sex"])
    ok("The chi-square test matches scipy", math.isclose(T["region * sex"]["p"], stats.chi2_contingency(pd.crosstab(raw.region, raw.sex), correction=False).pvalue, rel_tol=1e-9))
    ok("The paired test matches scipy", math.isclose(T["before <> after"]["p"], stats.ttest_rel(raw.after, raw.before).pvalue, rel_tol=1e-9))
    f = next(t for t in result(run, "survey", "inference")["tables"] if t["title"].startswith("Frequencies: score"))
    want = [int((raw.score == k).sum()) for k in range(1, 6)]
    ok("Frequencies follow the SPSS order and are right", [r[1] for r in f["rows"][:5]] == want and f["rows"][0][0] == "Very bad", f["rows"])


def export_tests(run):
    """Uses the reports that main() has built."""
    import export
    import openpyxl
    exe = export.browser()
    pa("export", run, "--formats", "pdf,xlsx" if exe else "xlsx")
    book = openpyxl.load_workbook(run / "reports" / "analysis.xlsx")
    cells = [c for w in book for r in w.iter_rows() for c in r]
    ok("The Excel file holds no formulas from the data", not any(c.data_type == "f" for c in cells))
    want = result(run, "sales", "descriptive")["data"]["totals"]["revenue"]["value"]
    s = next(w for w in book if w.title.startswith("sales dashboard"))
    got = next(r[1].value for r in s.iter_rows() if str(r[0].value).startswith("revenue (total)"))
    ok("Excel shows the same total as the analysis", math.isclose(got, want, rel_tol=1e-9), (got, want))
    if exe:
        pages = [p.with_suffix(".pdf") for p in (run / "reports").glob("*.html") if p.stem != "index"]
        ok("Every report and the dashboard become a PDF", pages and all(p.exists() and p.stat().st_size > 5000 for p in pages), [p.name for p in pages if not p.exists()])
    else:
        print("SKIP  PDF export: no Chrome, Edge or Chromium found")


def spss_part():
    try:
        import pyreadstat  # noqa: F401
    except ImportError:
        return print("SKIP  SPSS files: pyreadstat is not installed")
    with tempfile.TemporaryDirectory() as tmp:
        spss_tests(Path(tmp))


def payload(f):
    return json.loads(f.read_text(encoding="utf-8").split('type="application/json">', 1)[1].split("</script>", 1)[0])


def figure_tests():
    """Small cases that can be checked by hand."""
    import dataquality, rankings
    from agents import forecaster, modeler
    from pacore import modes
    ok("The mode is the most frequent value", modes(pd.Series([1, 2, 2, None])) == {"values": [2.0], "count": 2, "tied": 1})
    ok("Without a repeated value there is no mode", modes(pd.Series([1, 2, 3]))["values"] == [])
    m = modes(pd.Series([1, 1, 2, 2, 3, 3, 4, 4]))
    ok("At most three tied modes are listed, and all are counted", m["values"] == [1, 2, 3] and m["tied"] == 4, m)
    d = pd.DataFrame({"v": [50, 50, *range(1, 24)], "g": ["a"] * 25, "id": [f"K{i}" for i in range(25)]})
    M = [{"name": "v", "col": "v", "unit": ""}]
    x = rankings.records(d, range(1, 26), M, ["g"])[0]
    ok("Equal records share a rank and the next one is skipped", [i[0] for i in x["top"]["items"][:3]] == [1, 1, 3] and x["top"]["items"][2][2] == 23, x["top"]["items"][:3])
    ok("The lowest records come lowest first", [i[2] for i in x["bottom"]["items"][:2]] == [1, 2] and x["bottom"]["items"][0][1] == 3, x["bottom"]["items"][:2])
    ok("IDs are left out unless asked for", "K0" not in str(x) and "K0" in str(rankings.records(d, range(1, 26), M, ["g"], ["id"])))
    few = rankings.records(d.head(19), range(1, 20), M, ["g"])[0]
    ok("Nineteen rows give a reason and no ranking", "Only 19 rows" in few["why"] and "top" not in few, few)
    col = {"type": "number", "role": "measure", "unique": 9}
    prof = {"rows": 50, "duplicates": 5, "issues": [], "columns": {"a": {**col, "missing": 12, "unparsed": 2, "outliers": 30}, "b": {**col, "missing": 0}}, "suspicious": [{"columns": ["b"], "count": 3}]}
    q = dataquality.summary(prof, {}, {}, [])      # 100 cells, 10 empty, 2 unreadable, 3 impossible, 5 copies in 50 rows
    ok("The quality score equals a hand calculation", math.isclose(q["score"], (.9 + .9 + (1 - 5 / 90)) / 3), q["score"])
    ok("Outliers do not lower the score", dataquality.summary({**prof, "columns": {**prof["columns"], "a": {**col, "missing": 12, "unparsed": 2}}}, {}, {}, [])["score"] == q["score"])
    ok("Values the user accepted count as valid", dataquality.summary(prof, {"cleaning": {"accept": ["b"]}}, {}, [])["invalid"] == 0)
    ok("A very small file gets no score", dataquality.summary({**prof, "rows": 19}, {}, {}, [])["score"] is None)
    v = np.random.default_rng(2).normal(100, 9, 40)
    w = v.copy()
    w[-1] = 1e6
    a, b = (forecaster.past(z, 4, 12, "recent level plus season", 8) for z in (v, w))
    ok("Past forecasts never see the period they predict or a later one", len(a) == 11 and a == b, (a[-1], b[-1]))


    r = np.random.default_rng(5)
    age, luck = r.normal(40, 10, 400), r.random(400)
    d = pd.DataFrame({"active": (luck < 1 / (1 + np.exp(-(age - 52) / 5))).astype(float), "age": age, "noise": r.random(400)})
    on = d.active == 1
    d["buys"] = np.where(on & (r.random(400) < .8), r.integers(1, 40, 400), 0)                 # buying this month means being active this month
    d["stage"] = np.where(on & (r.random(400) < .7), "Regular", np.where(r.random(400) < .5, "New", "Gone"))
    d["plan"] = r.choice(["Basic", "Plus"], 400)
    got = modeler.gives_away(d, "active", ["age", "buys", "noise"], ["stage", "plan"])
    ok("Columns that already show a yes/no answer are found", set(got) == {"buys", "stage"}, (got, d.active.mean()))
    ok("A strong but honest column is kept", abs(d.active.corr(d.age)) > .4 and "age" not in got, d.active.corr(d.age))
    back = d.assign(active=1 - d.active)
    ok("The same columns are found when the answer is turned around", set(modeler.gives_away(back, "active", ["age", "buys", "noise"], ["stage", "plan"])) == {"buys", "stage"})
    ok("A few rows prove nothing", not modeler.gives_away(d.head(12).assign(active=[1.0] * 3 + [0.0] * 9, buys=[5] * 3 + [0] * 9), "active", ["buys"], []))


PROBE = """<script>addEventListener('load', () => setTimeout(() => {
  const q = s => [...document.querySelectorAll(s)], rows = () => q('#category-ranking tbody tr').map(r => [...r.cells].map(c => c.textContent));
  const choose = (name, value) => { const s = q('#filters label').find(l => l.firstChild.textContent === name).querySelector('select'); s.value = [...s.options].find(o => o.textContent === value).value; s.dispatchEvent(new Event('change')); };
  const o = {sections: q('#view > section').map(s => s.id), details: q('details,[role=tab]').length, broken: q('.broken').map(e => e.textContent), hacked: window.HACKED ?? null,
    dead: q('a[href^="#"]').filter(a => !document.getElementById(decodeURIComponent(a.hash.slice(1)))).map(a => a.hash), empty: q('.card .chart').filter(c => !c.querySelector('svg')).map(c => c.parentNode.textContent.slice(0, 60)),
    none: q('.none[data-kind]').map(e => [e.dataset.kind, e.textContent]), bad: document.body.innerText.match(/NaN|undefined|\\[object/g) || [], wide: document.documentElement.scrollWidth - document.documentElement.clientWidth};
  if (CASE) { o.all = rows(); choose(...CASE); o.some = rows(); }
  const d = document.createElement('pre'); d.id = 'probe'; d.textContent = 'PROBE' + btoa(unescape(encodeURIComponent(JSON.stringify(o)))) + '-END'; document.body.append(d);
}, 300))</script></body>"""


def look(page, tmp, case=None, width=1300):
    """Opens a page in a real browser and reports what is on it."""
    import base64, export
    tag = f"{page.parents[2].name}-{page.stem}-{width}"
    probe = tmp / f"{tag}.html"
    probe.write_text(page.read_text(encoding="utf-8").replace("</body>", PROBE.replace("CASE", json.dumps(case))), encoding="utf-8")
    dom = subprocess.run([export.browser(), "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp / ('b-' + tag)}", f"--window-size={width},900", "--virtual-time-budget=5000", "--dump-dom", probe.as_uri()],
                         capture_output=True, text=True, encoding="utf-8", timeout=90).stdout
    m = re.search(r'id="probe">PROBE(.+?)-END', dom)
    return json.loads(base64.b64decode(m[1])) if m else {"broken": ["the page did not answer: " + dom[-300:]]}


SECTIONS = ["overview", "descriptive", "diagnostic", "predictive", "prescriptive", "ranking", "quality", "insights", "export"]


def dashboard_part():
    import export
    figure_tests()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        r, n = np.random.default_rng(3), 900
        visits, plan = r.normal(50, 12, n).round(), r.choice(["Basic", "Plus", "Pro"], n, p=[.5, .3, .2])
        d = pd.DataFrame({"member_id": [f"M{i:04}" for i in range(n)], "day": pd.date_range("2022-01-03", periods=n, freq="28h"), "plan": plan, "city": r.choice(["Amman", "Irbid", "Zarqa", "Aqaba"], n), "visits": visits,
                          "sales": (20 + 1.5 * visits - 22 * (plan == "Plus") + r.normal(0, 9, n)).round(2)})
        d.to_csv(tmp / "full.csv", index=False)
        pd.DataFrame({"name": ["a", "<img src=x onerror=window.HACKED=1></script>", "c"], "score": [1, 2, 2]}).to_csv(tmp / "tiny.csv", index=False)
        def make_run(ds, *plan, report=()):
            run = tmp / ds / "run"
            run.parent.mkdir()
            pa("profile", tmp / f"{ds.split('-')[0]}.csv", "--out", run)
            pa("plan", run, *plan)
            pa("run", run, "--approved")
            pa("report", run, "--draft", *report)
            return run
        with ThreadPoolExecutor(4) as ex:
            stats, full, tiny, only = [j.result() for j in [ex.submit(make_run, "full-stats", "--goals", "descriptive,predictive,statistics", "--set", "full.target=sales", "--drop", "full.forecaster"),
                                                     ex.submit(make_run, "full", "--set", "full.target=sales", "--set", "full.agg.sales=sum"), ex.submit(make_run, "tiny"),
                                                     ex.submit(make_run, "full-only", "--goals", "descriptive")]]
        page = lambda run: run / "reports" / "dashboard.html"
        s = payload(page(full))["set"]
        ok("All four types of analysis are tried by default", set(s["goals"]) >= {"descriptive", "diagnostic", "predictive", "prescriptive"}, s["goals"])
        x = next(x for x in s["numeric"] if x["name"] == "sales")
        ok("The statistical summary matches pandas", all(math.isclose(x[k], getattr(d.sales, f)(), rel_tol=1e-9) for k, f in (("mean", "mean"), ("median", "median"), ("std", "std"), ("min", "min"), ("max", "max"), ("total", "sum"))), x)
        f = next(f for f in s["frequencies"] if f["name"] == "plan")
        ok("Frequencies match pandas", {v: k for v, k, _ in f["values"]} == d.plan.value_counts().to_dict(), f)
        k, c = np.polyfit(d.visits, d.sales, 1)
        ok("The regression line matches numpy", math.isclose(s["line"]["slope"], k, rel_tol=1e-6) and math.isclose(s["line"]["intercept"], c, rel_tol=1e-6), s["line"]["slope"])
        ok("The model is judged on rows it never saw", s["test"]["of"] == n - int(.8 * n) and len(s["test"]["actual"]) == s["test"]["of"], s["test"]["of"])
        g = d.groupby("plan").sales.agg(["mean", "count"])
        o = next(o for o in s["options"] if o["dim"] == "plan")
        ok("The scenario gap equals a hand calculation", o["segment"] == "Plus" and math.isclose(o["gap"], (d.sales.mean() - g.loc["Plus", "mean"]) * g.loc["Plus", "count"], rel_tol=1e-9), o)
        top = next(r for r in s["ranks"]["records"] if r["measure"] == "sales")["top"]["items"][0]
        ok("The top record points to its row in the source", d.sales[top[1] - 1] == d.sales.max() == top[2], top)
        ok("The dashboard names no record", "M0" not in page(full).read_text(encoding="utf-8"))
        st = payload(page(tiny))["set"]["state"]
        ok("What the data cannot support gives its reason", all(st[k]["kind"] == "impossible" for k in ("trend", "why", "forecast", "model")) and "Only 3 rows" in st["forecast"]["why"], st)
        st = payload(page(only))["set"]["state"]
        ok("What was not asked for is told apart", all(st[k]["kind"] == "not_requested" for k in ("why", "forecast", "model", "actions")), st)
        s = payload(page(stats))["set"]
        shown = [f"Frequencies: {f['name']}" for f in s["frequencies"]] + [t["title"] for x in s["results"] for t in x["tables"]]
        ok("No column is described twice", len(shown) == len(set(shown)) and "Descriptive statistics" not in shown and {"Frequencies: plan", "Frequencies: city"} <= set(shown), shown)
        x, half = next(x for x in s["numeric"] if x["name"] == "sales"), 1.9626 * d.sales.std() / math.sqrt(n)
        low, high = (float(v.replace(",", "")) for v in x["more"][0].split(" to "))
        ok("The extra statistics join the summary", s["more"][0].startswith("95% interval") and abs(low - (d.sales.mean() - half)) < .1 and abs(high - (d.sales.mean() + half)) < .1, x)
        ok("A step left out of the plan does not blame the reader", s["state"]["forecast"] == {"ok": False, "kind": "not_requested", "why": "Left out of this plan."}, s["state"]["forecast"])
        z = json.loads((full / "full" / "results" / "modeler.json").read_text(encoding="utf-8"))
        ok("Values kept for drawing are not accepted as evidence", "page" in z and "actual" not in json.dumps(z["data"]))
        if export.browser():
            with ThreadPoolExecutor(3) as ex:
                g, a, b, c, e = [j.result() for j in [ex.submit(look, page(stats), tmp), ex.submit(look, page(full), tmp, ["city", "Amman"]), ex.submit(look, page(tiny), tmp), ex.submit(look, page(only), tmp), ex.submit(look, page(full), tmp, None, 520)]]
            for name, v in (("statistics", g), ("full", a), ("tiny", b), ("descriptive only", c), ("narrow", e)):
                ok(f"The {name} page shows every section, open and unbroken", v.get("sections") == SECTIONS and not (v["details"] or v["broken"] or v["dead"] or v["empty"] or v["bad"]) and v["wide"] <= 0, v)
            ok("Text in the data never runs", b.get("hacked", 1) is None)
            ok("Reasons are shown on the page", any(k == "impossible" and "Only 3 rows" in t for k, t in b.get("none", [])) and any(k == "not_requested" for k, _ in c.get("none", [])), b.get("none"))
            def ranked(d):
                t = d.groupby("plan").sales.agg(["sum", "count"]).sort_values("sum", ascending=False)
                return [[str(i), p, r["sum"], f"{int(r['count']):,}"] for i, (p, r) in enumerate(t.iterrows(), 1)]
            same = lambda got, want: len(got) == len(want) and all(g[:2] == w[:2] and abs(float(g[2].replace(",", "")) - w[2]) <= .51 and g[3] == w[3] for g, w in zip(got, want))
            ok("The page ranks categories like pandas", same(a.get("all", []), ranked(d)), (a.get("all"), ranked(d)))
            ok("The ranking follows the filters", same(a.get("some", []), ranked(d[d.city == "Amman"])), (a.get("some"), ranked(d[d.city == "Amman"])))
        else:
            print("SKIP  Dashboard in a browser: no Chrome, Edge or Chromium found")
        pa("report", full, "--draft", "--ids")
        s = payload(page(full))["set"]["ranks"]
        ok("IDs are shown on request", s["ids"] == ["member_id"] and s["records"][0]["top"]["items"][0][5][0].startswith("M0"), s["ids"])


def main(only=()):
    parts = {"main": main_part, "spss": spss_part, "dashboard": dashboard_part, "crm": lambda: FAILED.extend(selftest_crm.main())}
    if set(only) - set(parts):
        sys.exit(f"error: choose from {', '.join(parts)}")
    with ThreadPoolExecutor(3) as ex:
        jobs = [ex.submit(f) for k, f in parts.items() if not only or k in only]
    for j in jobs:
        if j.exception():
            FAILED.append(f"{type(j.exception()).__name__}: {j.exception()}")
    print("\n" + ("All tests passed" if not FAILED else f"{len(FAILED)} problem(s):\n- " + "\n- ".join(FAILED)))
    sys.exit(bool(FAILED))


def main_part():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        truth, run = make(tmp), tmp / "run"
        pa("profile", tmp, "--out", run)
        odd = lambda ds: {(x["kind"], x["columns"][0], x["count"]) for x in json.loads((run / ds / "profile.json").read_text(encoding="utf-8"))["suspicious"]}
        want = {("placeholder", "cost", 5), ("age", "age", 2), ("percentage", "done_pct", 3), ("placeholder", "quantity", 4), ("placeholder", "city", 1),
                ("date order", "start_date", 2)}
        ok("Every impossible value is found", odd("odd") == want, odd("odd") ^ want)
        ok("Clean data raises no suspicion", not any(odd(x) for x in ("sales", "branch", "test", "noise")))
        pa("plan", run, "--goals", "diagnostic,predictive,prescriptive", "--set", "sales.horizon=3",
           "--set", "odd.target=cost", "--set", "odd.blank.cost=999999", "--set", "odd.accept=quantity")
        ok("Unapproved plans do not run", "not approved" in pa("run", run, code=1))
        pa("run", run, "--approved")
        d = result(run, "sales", "descriptive")["data"]["totals"]["revenue"]
        ok("Cleaning recovers the true total", abs(d["value"] - truth["revenue"]) < .01 and d["rows"] == truth["rows"], d)
        e = [f["evidence"] for f in result(run, "sales", "diagnostic")["findings"]]
        ok("The planted cause is found", any(x.get("lead") == "North" and x["net_change"] < 0 for x in e), e[:2])
        ok("Its start date is found", any(x.get("start") == "2025-01" for x in e), [x.get("start") for x in e])
        ok("Formula parts are not called drivers", {"quantity", "unit_price"} <= set(result(run, "sales", "diagnostic")["data"].get("mechanical", {})))
        c = result(run, "odd", "descriptive")["data"]["totals"]["cost"]["value"]
        ok("Agreed placeholders leave the total", abs(c - truth["cost"]) < .01, c)
        q = json.loads((run / "plan.json").read_text(encoding="utf-8"))["datasets"]["odd"]["questions"]
        ok("Answered questions are dropped, open ones stay", not any(k.startswith(("cost:", "quantity:")) for k in q) and any(k.startswith("age:") for k in q), q)
        x = result(run, "test", "experiment")["findings"][0]["evidence"]
        ok("The experiment effect is found", x["clear"] and x["low"] < 1.5 < x["high"], x)
        ok("Noise gets no cause", not any("dimension" in f["evidence"] or "factor" in f["evidence"] for f in result(run, "noise", "diagnostic")["findings"]))
        a = result(run, "ragged", "descriptive")["data"]["totals"]["a"]
        ok("Ragged lines never shift columns", a["value"] == 8, a)
        for ds in ("sales", "branch", "test", "noise", "ragged", "odd"):
            q = result(run, ds, "quality")["data"]
            ok(f"Quality checks pass for {ds}", q["failed"] == 0, [c for c in q["checks"] if c["status"] == "fail"])
        good = {"headline": "Revenue fell because of North.", "summary": f"Revenue is {truth['revenue']:,.0f}.",
                "insights": [{"title": "Total", "text": f"Revenue is {truth['revenue']:,.0f}.", "finding_ids": ["descriptive.1"]}]}
        bad = {**good, "insights": [{"title": "Total", "text": "Revenue is 987,654,321 since March 1999.", "finding_ids": ["descriptive.1", "made.up"]}]}
        (run / "branch" / "insights.json").write_text(json.dumps(good))
        (run / "sales" / "insights.json").write_text(json.dumps(bad))
        out = pa("check", run, code=2)
        ok("Invented numbers and citations are caught", "'987,654,321'" in out and "made.up" in out and "March 1999" in out, out)
        drop = next(x for x in e if "relative" in x)
        flip = {**good, "insights": [{"title": "Change", "text": f"Revenue grew {abs(100 * drop['relative']):.1f}%.", "finding_ids": ["diagnostic.1"]}]}
        (run / "sales" / "insights.json").write_text(json.dumps(flip))
        out = pa("check", run, code=2)
        ok("A fall written as a rise is caught", drop["relative"] < 0 and "opposite direction" in out, out)
        (run / "sales" / "insights.json").write_text(json.dumps(good))
        out = pa("check", run, code=2)
        ok("True numbers are accepted", "sales: all citations" in out, out)
        def level(ds, **extra):
            (run / ds / "insights.json").write_text(json.dumps({**good, "summary": "See below.", "insights": [{"title": "Rows", "text": "It was analysed.", "finding_ids": ["descriptive.1"]}], **extra}))
        for ds in ("sales", "test", "noise", "odd"):
            level(ds)
        level("noise", review={"level": "revise", "notes": ["Wrong question"]})
        (run / "branch" / "insights.json").write_text(json.dumps(bad))
        out = pa("report", run, "--draft")
        got = {ds: (re.search(rf"{ds}\.html.*\n  Verdict: (.*)", out) or ["", "none"])[1] for ds in ("sales", "test", "noise", "odd", "branch", "ragged")}
        # sales is random around its planted drop, so an honest forecast cannot beat the last value: that is a caveat
        want = {"sales": "Share with caveats", "test": "Ready to share", "noise": "Needs revision", "odd": "Share with caveats", "branch": "Needs revision", "ragged": "Needs revision"}
        ok("Verdicts match what is known", got == want, out)
        ok("The verdict gives its reason", "age(s) lie below 0" in out and "Reviewer: Wrong question" in out and "no better than repeating" in out, out)
        plan = json.loads((run / "plan.json").read_text(encoding="utf-8"))
        keep = json.dumps(plan)
        plan["datasets"]["odd"]["target"] = "age"     # its question is still open
        (run / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        out = pa("report", run, "--draft")
        ok("An open question about the main measure blocks sharing", re.search(r"odd\.html.*\n  Verdict: Needs revision\n    - Answer first", out), out)
        (run / "plan.json").write_text(keep, encoding="utf-8")
        with ThreadPoolExecutor(2) as ex:
            c, r = ex.submit(pa, "compare", run, "--datasets", "sales,branch"), ex.submit(pa, "report", run, "--draft")
            ok("Comparison finds the higher branch", "revenue is higher in branch" in c.result(), c.result()[:300])
            r.result()
            ok("Comparison shows growth", " vs 2024-12 to 2025-11: " in c.result(), c.result()[:400])
        names = {"sales", "branch", "test", "noise", "ragged", "odd"}
        load = lambda ds: payload(run / "reports" / (f"{ds}-dashboard.html" if ds else "dashboard.html"))
        html = (run / "reports" / "sales-dashboard.html").read_text(encoding="utf-8")
        sets = {ds: load(ds)["set"] for ds in names if (run / "reports" / f"{ds}-dashboard.html").exists()}
        s = sets["sales"]
        i, k = [m["name"] for m in s["measures"]].index("revenue"), [d["name"] for d in s["dims"]].index("region")
        north, first, c = s["dims"][k]["values"].index("North"), s["time"]["periods"].index("2025-01"), s["cells"]
        got = sum(v for v, d, p in zip(c["s"][i], c["d"][k], c["p"]) if d == north and p >= first)
        ok("Dashboard totals are exact, also when filtered", abs(sum(c["s"][i]) - truth["revenue"]) < .01 and abs(got - truth["north25"]) < .01, (got, truth["north25"]))
        ok("Every dataset has its own dashboard page, and one page links them", set(sets) == names and {n["name"] for n in load("")["nav"]} == names, set(sets))
        ok("The dashboard is offline and holds no row IDs", "X17" not in html and "<script src" not in html and "/*CSS*/" not in html and "/*JS*/" not in html)
        ok("Reports are written", (run / "reports" / "sales.html").stat().st_size > 10_000 and (run / "reports" / "index.html").exists())
        pa("report", run, "--draft")          # now with the comparison
        x = load("")
        ok("The dashboard compares datasets on what they share", x["cmp"] and len(x["cmp"]["sets"]) == 2 and "revenue" in [m["name"] for m in x["cmp"]["measures"]], x["cmp"])
        ok("Single values can be shown but are never more than the limit", all(len(p["p"] or p["v"][0] or []) <= 4000 for q in map(load, names) for q in [q["set"]] if (p := q.get("points"))) and "points" in load("sales")["set"])
        export_tests(run)
        pa("report", run, "--draft", "--no-points")
        left = [load(ds)["set"] for ds in names]
        ok("Single values can be left out", not any("points" in q or q["ranks"]["records"] or "px" in q["line"] or "actual" in q["test"] for q in left) and "--no-points" in load("sales")["set"]["ranks"]["why"])
        ok("Old exports are removed with the old figures", not (run / "reports" / "analysis.xlsx").exists())


if __name__ == "__main__":
    main(sys.argv[1:])
