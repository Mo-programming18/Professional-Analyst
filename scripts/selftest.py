"""Runs the whole pipeline on generated data whose right answers are known.  python selftest.py"""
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


def main():
    with ThreadPoolExecutor(3) as ex:
        jobs = [ex.submit(spss_part), ex.submit(main_part), ex.submit(lambda: FAILED.extend(selftest_crm.main()))]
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
        html = (run / "reports" / "dashboard.html").read_text(encoding="utf-8")
        sets = {s["name"]: s for s in json.loads(html.split('type="application/json">', 1)[1].split("</script>", 1)[0])["sets"]}
        s = sets["sales"]
        i, k = [m["name"] for m in s["measures"]].index("revenue"), [d["name"] for d in s["dims"]].index("region")
        north, first, c = s["dims"][k]["values"].index("North"), s["time"]["periods"].index("2025-01"), s["cells"]
        got = sum(v for v, d, p in zip(c["s"][i], c["d"][k], c["p"]) if d == north and p >= first)
        ok("Dashboard totals are exact, also when filtered", abs(sum(c["s"][i]) - truth["revenue"]) < .01 and abs(got - truth["north25"]) < .01, (got, truth["north25"]))
        ok("Every dataset has a dashboard tab", set(sets) == {"sales", "branch", "test", "noise", "ragged", "odd"}, set(sets))
        ok("The dashboard is offline and holds no row IDs", "X17" not in html and "<script src" not in html and "/*CSS*/" not in html and "/*JS*/" not in html)
        ok("Reports are written", (run / "reports" / "sales.html").stat().st_size > 10_000 and (run / "reports" / "index.html").exists())
        pa("report", run, "--draft")          # now with the comparison
        load = lambda: json.loads((run / "reports" / "dashboard.html").read_text(encoding="utf-8").split('type="application/json">', 1)[1].split("</script>", 1)[0])
        x = load()
        ok("The dashboard compares datasets on what they share", x["cmp"] and len(x["cmp"]["sets"]) == 2 and "revenue" in [m["name"] for m in x["cmp"]["measures"]], x["cmp"])
        ok("Single values can be shown but are never more than the limit", all(len(p["p"] or p["v"][0] or []) <= 4000 for q in x["sets"] if (p := q.get("points"))) and any("points" in q for q in x["sets"]))
        export_tests(run)
        pa("report", run, "--draft", "--no-points")
        ok("Single values can be left out", not any("points" in q for q in load()["sets"]))
        ok("Old exports are removed with the old figures", not (run / "reports" / "analysis.xlsx").exists())


if __name__ == "__main__":
    main()
