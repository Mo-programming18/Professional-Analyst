"""Checks the CRM module on small made-up files whose right answers are written here.  python selftest_crm.py"""
import json, math, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crm import analysis, compare, detect, history, insights, kpis, link, quality, rankings, records, scope  # noqa: E402
from pacore import MISSED, infer_table, period_table, with_missed  # noqa: E402

PA, FAILED = Path(__file__).with_name("pa.py"), []
DAY = "2025-07-01"


def ok(name, cond, got=""):
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else f"  got: {got}"))
    if not cond:
        FAILED.append(name)


def pa(*a, code=0):
    r = subprocess.run([sys.executable, str(PA), *map(str, a)], capture_output=True, text=True, encoding="utf-8")
    ok(f"pa.py {a[0]} exits with {code}", r.returncode == code, (r.stdout + r.stderr)[-900:])
    return r.stdout + r.stderr


def table(text):
    """'A|B' lines to a table of text, as a CSV file would give it."""
    rows = [x.split("|") for x in text.strip().splitlines()]
    return pd.DataFrame(rows[1:], columns=rows[0], dtype=object).replace("", None)


def read(name, text, **settings):
    """Text table -> (proposal, {section: frame}) without touching the disk."""
    raw = table(text)
    df, profile = infer_table(raw)
    o = detect.parse(settings.get("set", {}), lambda c: c)
    p = detect.propose(name, df, profile, o, lambda: raw)
    frames = {s: records.frame(name, df, raw, s, e, o) for s, e in p["sections"].items()}
    return p, records.split_flat(frames, p["sections"]) if len(frames) > 1 else frames


def linked(tables, approved=None):
    frames, conflicts = {}, []
    for name, text in tables.items():
        for s, f in read(name, text)[1].items():
            frames[s], c, _ = records.collapse(f, s)
            conflicts += c
    return (frames, *link.connect(frames, conflicts, approved or {}))


def model(tables, approved=None, date=DAY, **options):
    frames, links, questions = linked(tables, approved)
    out, errors = kpis.calculate(kpis.Model(frames, links, date, options))
    return {(k["id"], k["group"] or k["currency"]): k for k in out}, frames, links, questions, errors


LEADS = """Lead ID|Full Name|Lead Status|Lead Source|Email|Phone|Creation Date
001|Ahmed Ali|Converted|Web|a@x.com|0791234567|2025-05-02
002|Sara N|Qualified|Web|s@x.com|+962 79 123 4568|2025-05-20
003|Ahmed Ali|Junk|Fair||0791234569|2025-06-03
004|Lina M|New||l@x|12|2025-06-10
005|Omar K|New|Web|o@x.com||2025-06-28
006|Huda S|Contacted|Fair|h@x.com|0791234570|2025-04-01"""
DEALS = """Opportunity ID|Opportunity Name|Lead ID|Opportunity Stage|Expected Amount|Currency|Probability|Expected Closing Date
D1|A|001|Closed Won|1000|JOD|100|2025-06-01
D2|B|002|Closed Won|500|JOD|100|2025-06-02
D3|C|002|Closed Lost|300|JOD|0|2025-06-03
D4|D|003|Negotiation|2000|JOD|50|2025-08-01
D5|E|006|Proposal|100|USD|25|2025-08-02
D6|F|999|Proposal||JOD|40|2025-08-03
D7|G||Closed Won||JOD|100|2025-06-05"""
CUSTOMERS = """Customer ID|Customer Name|Customer Type|Customer Since|Email|Age
C1|Ahmed Ali|Individual|2025-01-10|a@x.com|30
C2|Beta Co|Company|2025-02-01|b@x.com|
C3|Gamma Co|Company|2025-06-15|g@x.com|
C4|Delta Co|Company|2025-05-15|d@x.com|"""
TASKS = """Activity ID|Activity Type|Activity Status|Due Date|Creation Date|Completion Date|Customer ID
T1|Call|Done|2025-06-01|2025-05-30|2025-06-01|C1
T2|Call|Open|2025-06-20|2025-06-10||C1
T3|Email|Open|2025-07-20|2025-06-10||C2
T4|Task|Cancelled|2025-06-05|2025-06-01||C2
T5|Meeting|Done|2025-06-10|2025-06-06|2025-06-10|C3"""
QUOTES = """Quotation Number|Customer ID|Opportunity ID|Quotation Date|Valid Until|Product|Quantity|Rate|Grand Total|Currency|Quotation Status
Q1|C1|D1|2025-05-01|2025-05-31|Chair|2|100|1000|JOD|Accepted
Q1|C1|D1|2025-05-01|2025-05-31|Desk|4|200|1000|JOD|Accepted
Q2|C2|D3|2025-05-03|2025-05-01|Desk|1|300|300|JOD|Rejected
Q3|C2||2025-05-04|2025-06-04|Desk|1|0|0|JOD|Sent
Q4|C3||2025-05-05|2025-06-05|Lamp|1|50|50|JOD|Accepted"""
ORDERS = """Sales Order|Customer ID|Quotation Number|Order Date|Grand Total|Sales Status
S1|C1|Q1|2025-05-06|JOD 1000|Completed
S2|C3|Q4|2025-06-07|JOD 1500|Completed
S3|C2||2025-06-08|USD 200|Completed
S4|C2||2025-06-09|JOD 70|Cancelled
S5|C1||2025-06-10|80|Completed
S6|C1||2025-05-11||Completed"""
SUBS = """Subscription ID|Customer ID|Subscription Plan|Actual Subscription Price|Currency|Subscription Status|Start Date|End Date
U1|C1|Gold|100|JOD|Active|2025-01-10|
U2|C2|Basic|20|JOD|Cancelled|2025-02-01|2025-06-20
U3|C3|Gold|80|JOD|Active|2025-06-15|
U4|C4|Basic||JOD|Active|2025-05-15|"""
TICKETS = """Ticket ID|Customer ID|Request Type|Ticket Status|Opened On|Resolved On
H1|C1|Bug|Closed|2025-06-01|2025-06-03
H2|C1|Bug|Closed|2025-06-01|2025-06-05
H3|C2|Help|Open|2025-06-02|"""
FILES = {"leads": LEADS, "opportunities": DEALS, "customers": CUSTOMERS, "activities": TASKS, "quotations": QUOTES, "sales orders": ORDERS, "subscriptions": SUBS, "support tickets": TICKETS}


def missing_tests():
    s = with_missed(pd.Series(["Held", "Missed", None, 0.0], dtype=object))
    ok("A missing value and a real 'Missed' stay different", s.tolist() == ["Held", "Missed (status in data)", MISSED, "0"], s.tolist())
    d = pd.DataFrame({"t": pd.to_datetime(["2025-01-05", "2025-02-05", "2025-03-05", "2025-04-05", "2025-05-05"]), "v": [5, None, 0, 7, 8]})
    s, info = period_table(d, "t", "v", "sum", "M")
    ok("A period with only missing values is never a zero", info["missed"] == ["2025-02"] and "2025-02" not in map(str, s.index) and s.iloc[0] == 0, (s, info))
    ok("Excluded periods still add up", s.sum() + info["excluded_value"] == 20, info)


def gap_tests():
    """Opens the real dashboard, because the gap is drawn by its script."""
    import export
    exe = export.browser()
    if not exe:
        return print("SKIP  Dashboard gap: no Chrome, Edge or Chromium found")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        d = pd.date_range("2025-01-01", "2025-06-30")
        pd.DataFrame({"day": d, "shop": ["A", "B"] * 90 + ["A"], "revenue": [None if x.month == 3 else 10 + x.day for x in d]}).to_csv(tmp / "t.csv", index=False)
        pa("profile", tmp / "t.csv", "--out", tmp / "run")
        pa("plan", tmp / "run", "--goals", "descriptive", "--depth", "quick", "--set", "t.freq=M")
        pa("run", tmp / "run", "--approved")
        pa("report", tmp / "run", "--draft")
        page = subprocess.run([exe, "--headless", "--disable-gpu", f"--user-data-dir={tmp / 'browser'}", "--dump-dom", (tmp / "run" / "reports" / "dashboard.html").as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
        ok("The dashboard shows a gap, not a zero", "Gap: every value is Missed in 2025-03" in page, page[-300:])


def detect_tests():
    for name, text in FILES.items():
        want = {"sales orders": "sales", "support tickets": "support"}.get(name, name)
        p, _ = read(name, text)
        ok(f"{name} is recognised without questions", list(p["sections"]) == [want] and not [q for q in p["questions"] if "currency" not in q["text"]], (list(p["sections"]), p["questions"]))
        p, _ = read("export", text)
        ok(f"{name} is recognised without its table name", list(p["sections"]) == [want], list(p["sections"]))
    p, _ = read("people", "Name|Email\nA|a@x.com\nB|b@x.com")
    ok("Name and email alone are no section", not p["sections"], p["sections"])
    p, f = read("deals", DEALS.replace("Proposal", "Parked"))
    ok("Unknown statuses are asked about, not guessed", any("Parked" in q["text"] for q in p["questions"]) and f["opportunities"]["status"].isna().sum() == 2, p["questions"])
    p, f = read("deals", DEALS.replace("Proposal", "Parked"), set={"status.Opportunity Stage": "Parked>open"})
    ok("An answered status is used", not p["questions"] and f["opportunities"]["status"].notna().all(), p["questions"])
    p, _ = read("leads", LEADS.replace("Lead Source", "Mail").replace("|Web|", "|q@x.com|").replace("|Fair|", "|r@x.com|").replace("|Email|", "|Contact|"))
    ok("An unclear column becomes a question", any("email addresses" in q["text"] for q in p["questions"]), p["questions"])
    for bad in ({"section": "nonsense"}, {"status.X": "a>b"}, {"date": "1/2/2025"}, {"oops": "1"}):
        try:
            detect.parse(bad, lambda c: c)
            ok(f"Setting {bad} is refused", False)
        except ValueError:
            ok(f"Setting {bad} is refused", True)


def record_tests():
    p, f = read("sales", ORDERS)
    cur = f["sales"]["amount_cur"].tolist()
    ok("Currencies come from the values and are never guessed", cur == ["JOD", "JOD", "USD", "JOD", None, None] and any("currency" in q["text"] for q in p["questions"]), cur)
    _, f = read("sales", ORDERS.replace("JOD ", "$").replace("USD ", "$"))
    ok("A shared sign such as $ is not a currency", f["sales"]["amount_cur"].isna().all())
    _, f = read("sales", ORDERS.replace("Grand Total", "Grand Total (JOD)"), set={"field.Grand Total (JOD)": "amount"})
    ok("The column name can state the currency", f["sales"]["amount_cur"].tolist()[4] == "JOD" and f["sales"]["amount_cur"].tolist()[5] is None, f["sales"]["amount_cur"].tolist())
    _, f = read("leads", LEADS)
    ok("IDs and phones keep their original form", f["leads"]["id"].iloc[0] == "001" and f["leads"]["phone"].iloc[1] == "+962 79 123 4568", f["leads"][["id", "phone"]])
    ok("Excel numbers become clean IDs", records.text(1001.0) == "1001" and records.text("00123") == "00123" and records.text(None) is None)
    _, f = read("quotations", QUOTES)
    r, c, q = records.collapse(f["quotations"], "quotations")
    ok("A total repeated on product rows counts once", len(r) == 4 and r["amount"].sum() == 1350 and not c and not q, (len(r), r["amount"].sum(), c, q))
    _, f = read("quotations", QUOTES.replace("Chair|2|100|1000", "Chair|2|100|200"))
    r, c, q = records.collapse(f["quotations"], "quotations")
    ok("Different line totals are asked about", q and r.set_index("_key").loc["Q1", ["amount"]].isna().all(), (q, r["amount"].tolist()))
    r, c, q = records.collapse(f["quotations"], "quotations", "add")
    ok("Agreed line totals are added", r.set_index("_key")["amount"]["Q1"] == 1200 and not q, r["amount"].tolist())
    _, f = read("leads", LEADS + "\n001|Someone Else|Converted|Web|a@x.com|0791234567|2025-05-02")
    r, c, _ = records.collapse(f["leads"], "leads")
    ok("Rows that disagree are a conflict, not a choice", len(r) == 6 and r.set_index("_key")["name"]["001"] is None and [x["field"] for x in c] == ["name"], (c, r["name"].tolist()))
    flat = """Lead Name|Lead Status|Lead Source|Deal Name|Deal Stage|Deal Amount|Currency
A|Converted|Web|Big|Closed Won|900|JOD
B|New|Web||||
C|Qualified|Fair|Small|Proposal|100|JOD"""
    p, f = read("crm", flat)
    ok("A flat table is split into its sections", set(f) == {"leads", "opportunities"} and len(f["leads"]) == 3 and len(f["opportunities"]) == 2, {k: len(v) for k, v in f.items()})
    ok("Rows of a flat table stay linked", f["opportunities"]["lead"].tolist() == f["leads"]["_key"].iloc[[0, 2]].tolist(), f["opportunities"].to_dict("list"))


def link_tests():
    F, L, Q = linked(FILES)
    by = {(x["from"], x["ref"]): x for x in L}
    x = by["opportunities", "lead"]
    ok("Links count matched, unmatched and empty", (x["matched"], x["unmatched"], x["empty"], x["used"]) == (5, 1, 1, True), x)
    ok("One lead can have several opportunities", (F["opportunities"]["lead_key"] == "002").sum() == 2)
    F, L, Q = linked({"leads": LEADS.replace("\n00", "\n"), "opportunities": DEALS})
    ok("001 and 1 are different IDs", F["opportunities"]["lead_key"].isna().all() and any("not linked" in q["text"] for q in Q), Q)
    F, _, Q = linked({"leads": LEADS, "customers": CUSTOMERS})
    ok("A shared email is suggested, not used", F["leads"]["customer_key"].isna().all() and any("share an email" in q["text"] for q in Q), Q)
    F, _, _ = linked({"leads": LEADS, "customers": CUSTOMERS}, {("leads", "email"): ("customers", "email")})
    ok("An approved email link is used", F["leads"]["customer_key"].tolist()[0] == "C1" and F["leads"]["customer_key"].notna().sum() == 1, F["leads"]["customer_key"].tolist())
    F, L, _ = linked({"leads": LEADS, "customers": CUSTOMERS}, {("leads", "name"): ("customers", "name")})
    ok("A name shared by two people never links", F["leads"]["customer_key"].isna().all() and L[-1]["ambiguous"] == 2, L)


def kpi_tests():
    K, F, _, _, errors = model(FILES)
    ok("No calculation crashes", not errors, errors)
    want = {("total_leads", None): 6, ("new_leads", None): 3, ("lead_growth", None): 50, ("lead_conversion", None): 100 * 2 / 6, ("lead_to_opportunity", None): 100 * 4 / 6,
            ("qualification_rate", None): 100 * 2 / 6, ("total_opportunities", None): 7, ("won", None): 3, ("lost", None): 1, ("win_rate", None): 75, ("loss_rate", None): 25,
            ("expected_revenue", "JOD"): 1000, ("expected_revenue", "USD"): 25, ("average_deal", "JOD"): 750,
            ("total_customers", None): 4, ("new_customers", None): 1, ("acquisition", None): 100 / 3, ("customer_growth", None): 0, ("retention", None): 100 * 2 / 3,
            ("total_activities", None): 5, ("completed", None): 2, ("pending", None): 2, ("overdue", None): 1, ("follow_up_rate", None): 100 * 2 / 3, ("activity_time", None): 3,
            ("total_quotations", None): 4, ("accepted", None): 2, ("rejected", None): 1, ("acceptance_rate", None): 100 * 2 / 3,
            ("total_sales", None): 5, ("actual_revenue", "JOD"): 2500, ("actual_revenue", "USD"): 200, ("average_sale", "JOD"): 1250, ("sales_growth", "JOD"): 50, ("resolution_time", None): 3}
    for k, v in want.items():
        got = K.get(k, {}).get("value")
        ok(f"{k[0]}{' ' + k[1] if k[1] else ''} is {v:.4g}", got is not None and math.isclose(got, v, abs_tol=1e-9), K.get(k))
    price = {(k["group"], k["currency"]): k["value"] for (i, _), k in K.items() if i == "price_by_plan"}
    ok("Prices per plan leave missing prices out", price == {("Gold", "JOD"): 90, ("Basic", "JOD"): 20}, price)
    src = {g["label"]: g["count"] for g in K["leads_by_source", None]["groups"]}
    ok("Leads without a source are shown as Missed", src == {"Web": 3, "Fair": 2, MISSED: 1}, src)
    k = K["actual_revenue", "JOD"]
    ok("Left-out amounts are counted", k["left_out"] == 2 and k["state"] == "calculated_with_gaps", k)
    ok("Every figure names its records", set(K["win_rate", None]["records"]) == {"D1", "D2", "D3", "D7"}, K["win_rate", None]["records"])
    ok("Few records are pointed out", "few records" in K["win_rate", None]["note"], K["win_rate", None])
    ok("A currency without history does not hide the others", K["sales_growth", "USD"]["state"] == "not_calculable", K["sales_growth", "USD"])
    why = lambda k: K[k, None].get("reason", "") if K[k, None]["state"] == "not_calculable" else f"value {K[k, None]['value']}"
    ok("Idle and lost need a status or agreed days", "agreed" in why("customers_by_status"), why("customers_by_status"))
    K2, *_ = model(FILES, idle_days=20, lost_days=40)
    st = {g["label"]: g["count"] for g in K2["customers_by_status", None]["groups"]}
    ok("Agreed days give idle and lost customers", st == {"idle": 3} and K2["customers_by_status", None]["left_out"] == 1, st)
    K, *_ = model({"customers": CUSTOMERS, "leads": LEADS.replace("Lead Status", "X"), "opportunities": DEALS.replace("Probability", "P")})
    ok("Retention is not calculated from today's status", "when customers left" in why("retention"), why("retention"))
    ok("Expected revenue needs a probability", "no probability column" in why("expected_revenue"), why("expected_revenue"))
    K, *_ = model({"leads": re.sub(r"2025-0[45]", "2025-06", LEADS)})
    ok("Growth needs an earlier period", "two complete" in why("lead_growth"), why("lead_growth"))
    ok("Without opportunities there is no such rate", "not linked" in why("lead_to_opportunity"), why("lead_to_opportunity"))
    K, *_ = model({"opportunities": DEALS.replace("|50|", "|1|").replace("|25|", "|0|").replace("|40|", "|1|").replace("|100|2025", "|1|2025")})
    ok("An unclear probability scale is not guessed", why("expected_revenue"), why("expected_revenue"))
    K, *_ = model({"sales": ORDERS.replace("JOD ", "").replace("USD ", "")})
    ok("Without a currency there is no revenue figure", "currency" in why("actual_revenue"), why("actual_revenue"))


def quality_tests():
    F, _, _ = linked(FILES)
    P, full, twins = quality.check(F, [])
    got = {(x["section"], x["check"]): x["ids"] for x in P}
    for k, v in {("leads", "Email has an invalid form"): ["004"], ("leads", "Phone has an invalid form"): ["004"], ("leads", "Email is Missed"): ["003"],
                 ("opportunities", "Won without an amount"): ["D7"], ("quotations", "Valid-until is before the quotation date"): ["Q2"], ("sales", "Currency is Missed"): ["S5"]}.items():
        ok(f"Found: {k[1]} in {k[0]}", got.get(k) == v, got.get(k))
    ok("Several product rows are not a missing quantity", ("quotations", "Quantity is Missed") not in got, got.keys())
    ok("An open task needs no completion date", ("activities", "Done is Missed") not in got, got.keys())
    ok("Possible duplicates are listed", {"section": "leads", "same": "name", "ids": ["001", "003"]} in twins, twins)
    F, _, _ = linked({"customers": "Customer ID|Customer Name|Customer Since|Email\nC1|A|2025-01-01|a@x.com\nC2|B|2025-01-02|b@x.com"})
    P, full, twins = quality.check(F, [])
    ok("A clean table raises nothing", not P and not twins and full[0]["share"] == 1, (P, twins))


def write(folder, files):
    for name, text in files.items():
        table(text).to_csv(folder / f"{name}.csv", index=False)


def pipeline_tests():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src, run = tmp / "in", tmp / "run"
        src.mkdir()
        write(src, FILES)
        before = {f.name: f.read_bytes() for f in src.iterdir()}
        ok("The mapping is shown when profiling", "CRM leads: id = Lead ID" in pa("profile", src, "--out", run))
        pa("plan", run, "--goals", "descriptive", "--depth", "quick", "--set", f"*.crm.date={DAY}")
        pa("run", run, "--approved")
        out = pa("crm", run)
        K = {(k["id"], k["currency"]): k for k in json.loads((run / "crm" / "kpis.json").read_text(encoding="utf-8"))}
        ok("The whole pipeline gives the same revenue", K["actual_revenue", "JOD"]["value"] == 2500 and K["expected_revenue", "JOD"]["value"] == 1000, out[-600:])
        ok("Source files never change", before == {f.name: f.read_bytes() for f in src.iterdir()})
        R = json.loads((run / "crm" / "results" / "crm.json").read_text(encoding="utf-8"))
        ok("Totals agree with the cleaned data", not R["data"]["errors"], R["data"]["errors"])
        good = {"headline": "Win rate is 75.0%.", "summary": "Actual revenue is 2,500 JOD.", "insights": [{"title": "Win rate", "text": "Win rate is 75.0%.", "finding_ids": [next(f["id"] for f in R["findings"] if f["statement"].startswith("Win rate"))]}]}
        (run / "crm" / "insights.json").write_text(json.dumps(good), encoding="utf-8")
        ok("CRM insights are checked", "crm: all citations" in pa("check", run, code=2))
        out = pa("report", run, "--draft")
        ok("The CRM report has a verdict", re.search(r"crm\.html.*\n  Verdict: Share with caveats", out), out)
        for f in ("crm.html", "crm.md"):
            t = (run / "reports" / f).read_text(encoding="utf-8")
            ok(f"{f} holds no contact details", not re.search(r"@x\.com|0791234|123 456", t) and "Not calculable" in t)
        (src / "leads.csv").write_text("changed", encoding="utf-8")
        ok("A changed source file stops the CRM step", "moved or changed" in pa("crm", run, code=1))


def flat_tests():
    """An Excel sheet by hand: numbers as IDs, two sections in one table, a section that fails."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        run = tmp / "run"
        n = 12
        pd.DataFrame({"Lead ID": range(1001, 1001 + n), "Lead Name": [f"P{i}" for i in range(n)], "Lead Status": ["Converted", "New", "Qualified"] * 4, "Lead Source": ["Web", None] * 6,
                      "Phone": [962790000000 + i for i in range(n)], "Deal Name": [f"D{i}" if i % 3 == 0 else None for i in range(n)], "Deal Stage": ["Closed Won" if i % 3 == 0 else None for i in range(n)],
                      "Deal Amount": [100.0 if i % 3 == 0 else None for i in range(n)]}).to_excel(tmp / "book.xlsx", index=False)
        pa("profile", tmp / "book.xlsx", "--out", run)
        pa("plan", run, "--goals", "descriptive", "--depth", "quick", "--set", "book.crm.currency=JOD", "--set", f"book.crm.date={DAY}")
        pa("run", run, "--approved")
        pa("crm", run)
        K = {k["id"]: k for k in json.loads((run / "crm" / "kpis.json").read_text(encoding="utf-8"))}
        ok("Leads do not become customers without evidence", K["total_leads"]["value"] == n and K["total_customers"]["value"] == 4 and K["average_deal"]["value"] == 100, {k: v["value"] for k, v in K.items()})
        rec = pd.read_pickle(run / "crm" / "records" / "leads.pkl")
        ok("Numbers from Excel keep their digits", rec["id"].iloc[0] == "1001" and rec["phone"].iloc[0] == "962790000000", rec.iloc[0].to_dict())
        plan = json.loads((run / "plan.json").read_text(encoding="utf-8"))
        plan["datasets"]["book"]["crm"]["sections"]["opportunities"]["fields"]["amount"] = "No such column"
        (run / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        out = pa("crm", run)
        ok("One failing section leaves the others", "Opportunities from book could not be read" in out and "Total leads" in out, out[-500:])
        ok("A failed section needs revision", re.search(r"crm\.html.*\n  Verdict: Needs revision", pa("report", run, "--draft", "--no-dashboard")))


def big():
    """600 leads over 18 months. Planted: referrals win far more often, Rami finishes few follow-ups, web leads collapse in June 2025."""
    r, L, D, C, T, Q, S, U = np.random.default_rng(7), [], [], [], [], [], [], []
    months = pd.period_range("2024-01", "2025-06", freq="M")
    day = lambda m, lo=1: m.start_time + pd.Timedelta(days=int(r.integers(lo, m.days_in_month)) - 1)
    iso = lambda d: d.strftime("%Y-%m-%d")
    for m in months:
        for src, n in (("Web", 5 if str(m) == "2025-06" else 20), ("Fair", 8), ("Referral", 6)):
            for _ in range(n):
                i, d, who = len(L) + 1, day(m), ["Rami", "Dana", "Omar"][int(r.integers(3))]
                won, deal = r.random() < {"Web": .3, "Fair": .3, "Referral": .85}[src], r.random() < .6
                L.append([f"L{i:04}", f"Person {i}", "Converted" if deal and won else "Qualified" if deal else "New", src, who, iso(d), f"p{i}@example.com", f"C{i:04}" if deal and won else ""])
                if deal:
                    late, open_ = d + pd.Timedelta(days=30), d > pd.Timestamp("2025-05-20")
                    amount = int(r.integers(2, 40)) * 50
                    D.append([f"D{len(D) + 1:04}", f"Deal {i}", f"L{i:04}", "Proposal" if open_ else "Closed Won" if won else "Closed Lost", amount, "JOD", 50 if open_ else 100 if won else 0, iso(late), iso(d), who,
                              "" if open_ or won else ["Price", "Price", "Timing"][int(r.integers(3))]])
                    if won and not open_:
                        C.append([f"C{i:04}", f"Person {i}", ["Company", "Individual"][int(r.integers(2))], iso(late), int(r.integers(20, 70)), who])
                        Q.append([f"Q{len(Q) + 1:04}", f"C{i:04}", D[-1][0], iso(d), iso(late), amount, "JOD", "Accepted"])
                        S.append([f"S{len(S) + 1:04}", f"C{i:04}", Q[-1][0], ["Basic kit", "Pro kit"][int(r.integers(2))], iso(late), amount, "JOD", "Completed"])
                        U.append([f"U{len(U) + 1:04}", f"C{i:04}", ["Gold", "Basic"][int(r.integers(2))], 40, "JOD", "Active", iso(late), ""])
                    elif not open_:
                        Q.append([f"Q{len(Q) + 1:04}", "", D[-1][0], iso(d), iso(late), amount, "JOD", "Rejected"])
                ok = r.random() < (.35 if who == "Rami" else .9)
                T.append([f"T{i:04}", ["Call", "Email", "Meeting"][int(r.integers(3))], "Done" if ok else "Open", iso(d + pd.Timedelta(days=5)), iso(d), iso(d + pd.Timedelta(days=4)) if ok else "", f"L{i:04}", who])
    t = lambda head, rows: "\n".join([head, *("|".join(map(str, x)) for x in rows)])
    return {"leads": t("Lead ID|Full Name|Lead Status|Lead Source|Assigned To|Creation Date|Email|Converted Customer", L),
            "opportunities": t("Opportunity ID|Opportunity Name|Lead ID|Opportunity Stage|Expected Amount|Currency|Probability|Expected Closing Date|Creation Date|Assigned To|Lost Reason", D),
            "customers": t("Customer ID|Customer Name|Customer Type|Customer Since|Age|Assigned Employee", C), "activities": t("Activity ID|Activity Type|Activity Status|Due Date|Creation Date|Completion Date|Lead ID|Assigned To", T),
            "quotations": t("Quotation Number|Customer ID|Opportunity ID|Quotation Date|Valid Until|Grand Total|Currency|Quotation Status", Q),
            "sales orders": t("Sales Order|Customer ID|Quotation Number|Product|Order Date|Grand Total|Currency|Sales Status", S),
            "subscriptions": t("Subscription ID|Customer ID|Subscription Plan|Actual Subscription Price|Currency|Subscription Status|Start Date|End Date", U)}


ALL = ["descriptive", "diagnostic", "predictive", "prescriptive"]


def studied(files, goals=ALL, date=DAY, **options):
    F, L, _ = linked(files)
    M = kpis.Model(F, L, date, options)
    at = scope.attributes(F)
    A = analysis.analyse(M, at, goals)
    found = []
    I = insights.interpret(A, lambda *x: (found.append(x), f"f{len(found)}")[1])
    return M, at, A, I, found


def full():
    """The small CRM with the columns and tables that only some CRMs have, so that every kind of card is drawn."""
    more = lambda text, head, cells: "\n".join(f"{line}|{x}" for line, x in zip(text.splitlines(), [head, *cells]))
    return {**FILES, "leads": more(LEADS, "Lead Rating|Next Contact Date|Assigned To", ["Hot|2025-06-01|Rami", "Hot|2025-06-15|Dana", "Cold||Rami", "Warm|2025-06-20|Dana", "Warm|2025-07-20|Rami", "Cold|2025-06-30|Dana"]),
            "opportunities": more(DEALS, "Lost Reason|Assigned To", ["|Rami", "|Dana", "Price|Rami", "|Dana", "|Rami", "|Dana", "|Rami"]), "customers": more(CUSTOMERS, "Industry", ["Retail", "Retail", "Health", "Health"]),
            "activities": more(TASKS, "Assigned To", ["Rami", "Dana", "Rami", "Dana", "Rami"]), "quotations": more(QUOTES, "Assigned To", ["Rami", "Rami", "Dana", "Dana", "Rami"]),
            "sales orders": more(ORDERS, "Product", ["Chair", "Lamp", "Desk", "Desk", "Chair", "Desk"]), "subscriptions": SUBS.replace("2025-06-15|", "2025-06-15|2025-07-20"),
            "support tickets": more(TICKETS + "\nH4|C3|Help|Closed|2025-04-02|2025-04-09\nH5|C2|Bug|Closed|2025-05-03|2025-05-04", "Satisfaction", ["5", "4", "", "3", "5"]),
            "usage log": "Log ID|Feature Name|Time Spent|Used On|User Name\n1|Search|10|2025-05-02|Rami\n2|Search|5|2025-06-03|Dana\n3|Reports|20|2025-06-04|Rami\n4|Reports||2025-06-05|Dana"}


def analysis_tests():
    M, at, A, I, found = studied(big())
    S, T = {s["id"]: s for s in A["series"]}, {t["metric"]: t for t in A["trends"]}
    ok("Leads per month are counted", S["new_leads"]["values"][-2:] == [34, 19] and S["new_leads"]["periods"][-1] == "2025-06" and sum(S["new_leads"]["values"]) == len(M.frames["leads"]), S["new_leads"])
    ok("A collapse is noticed", T["new_leads"]["clear"] is True, T["new_leads"])
    ok("Normal variation is not called a change", T["activities_done"]["clear"] is not True or abs(T["activities_done"]["relative"]) > .3, T["activities_done"])
    p = next(p for p in A["parts"] if p["metric"] == "new_leads")
    web = next(x for x in p["splits"] if x["by"] == "source")
    ok("The change is traced to web leads, exactly", web["group"] == "Web" and web["part"] == -15 and p["change"] == -15 and sum(v for _, v in web["all"]) == -15, p)
    G = {(g["rate"], g["by"], g["group"]) for g in A["gaps"]}
    ok("The planted differences are found", {("win_rate", "source", "Referral"), ("follow_up_rate", "owner", "Rami")} <= G, G)
    ok("No difference is invented", not any(g[1] == "owner" and g[0] == "win_rate" or g[1] == "type" for g in G), G)
    ok("A type known only for won deals is no explanation", not any(g[1] == "customer_type" for g in G), G)
    ok("Only the group that stands out is named", sum(g[0] == "follow_up_rate" for g in G) == 1, G)
    ok("Steady counts still get a realistic range", next(x for x in A["forecasts"] if x["metric"] == "new_leads")["high"][0] - next(x for x in A["forecasts"] if x["metric"] == "new_leads")["low"][0] > 5)
    ok("Lost reasons are counted as written", A["reasons"]["top"] == "Price" and sum(n for _, n in A["reasons"]["counts"]) == A["reasons"]["total"], A["reasons"])
    f = {x["metric"]: x for x in A["forecasts"]}
    ok("A forecast has a range and its past error", all(l <= x <= h for l, x, h in zip(f["new_leads"]["low"], f["new_leads"]["forecast"], f["new_leads"]["high"])) and f["new_leads"]["periods"][0] == "2025-07" and f["new_leads"]["tests"] > 3, f["new_leads"])
    ok("Every insight shows its evidence and how sure it is", I and all(x["finding_ids"] and x["evidence"] and x["status"] in insights.STATUS and x["why"] for x in I), I[:1])
    ok("Differences between groups are never called proven", all(x["status"] == "possible" for x in I if x["kind"] in ("problem", "opportunity") and x.get("metric") in ("win_rate", "follow_up_rate")))
    top = [x for x in I if x["top"]]
    ok("The Overview gets 2 to 3 insights from different sections", 2 <= len(top) <= 3 and len({x["section"] for x in top}) == len(top), top)
    ids = {s: set(f["_key"]) for s, f in M.frames.items()}
    ok("Insights only name records that exist", all(set(x["records"]) <= ids[x["section"]] for x in I))
    late = next(x for x in A["issues"] if x["id"] == "overdue")
    t = M.frames["activities"]
    ok("Overdue activities are listed", set(late["ids"]) == set(t["_key"][t["status"].eq("pending") & (t["due"] < DAY)]) and "Rami" in late["text"], late["text"])
    _, _, A, I, found = studied(big(), ["descriptive"])
    ok("Only the chosen analyses run", not A["forecasts"] and not A["gaps"] and {x[0] for x in found} <= {"descriptive", "diagnostic"} and not any(x["kind"] == "recommendation" for x in I), {x[0] for x in found})
    _, _, A, I, _ = studied(FILES)
    ok("Little data gives no forecast and says why", not A["forecasts"] and any("at least 8" in x for x in A["no_forecast"]), A["no_forecast"])
    ok("Little data gives no group differences", not A["gaps"], A["gaps"])
    _, _, A, _, _ = studied({"sales": ORDERS.replace("JOD 1000", "").replace("2025-05-06", "2025-03-06").replace("2025-05-11", "2025-02-01")})
    s = {x["id"]: x for x in A["series"]}["revenue:JOD"]
    ok("A month whose amounts are missing is a gap, a month without sales is 0", s["values"][s["periods"].index("2025-03")] is None and s["values"][s["periods"].index("2025-04")] == 0, s)
    _, _, A, _, _ = studied(big(), date="2026-06-01")
    s = {x["id"]: x for x in A["series"]}["new_leads"]
    ok("An old export does not end in false zeros", s["periods"][-1] <= "2025-07" and s["values"][-1] > 0, s["periods"][-1])


def ranking_tests():
    """Rankings against counts made here by hand, and what must never be ranked."""
    M, at, *_ = studied(big())
    C = rankings.catalogue(M, at, kpis.calculate(M)[0])
    m, dims = {x["key"]: x for x in C["measures"]}, {d["key"] for d in C["dims"]}
    d, src = M.frames["opportunities"], M.frames["leads"].set_index("_key")["source"]
    want = {s: 100 * g["status"].eq("won").sum() / g["status"].isin(["won", "lost"]).sum() for s, g in d.groupby(d["lead_key"].map(src))}
    got = rankings.rank(M, at, m["win_rate"], "source")
    ok("Groups are ranked by the right win rate", [x["label"] for x in got] == sorted(want, key=want.get, reverse=True) and all(math.isclose(x["value"], want[x["label"]]) for x in got) and [x["rank"] for x in got] == [1, 2, 3], got)
    s = M.frames["sales"]
    by = s.groupby(s["created"].dt.strftime("%Y-%m"))["amount"].sum()
    got = rankings.over_time(M, m["actual_revenue:JOD"], C["periods"]["sales"]["M"])
    ok("Months are ranked by their revenue", all(x["value"] == by.get(x["label"], 0) for x in got) and got[0]["value"] == by[by.index < "2025-07"].max(), got[:3])
    ok("Unfinished periods are not ranked", max(p[0] for p in C["periods"]["leads"]["M"]) == "2025-06" and set(C["periods"]["leads"]) == {"M", "Q"}, C["periods"]["leads"].keys())
    ok("A rate is not ranked by its own result", "opportunity_status" not in m["win_rate"]["dims"] and "opportunity_status" in m["total_opportunities"]["dims"] and "customer" not in m["lead_conversion"]["dims"], m["win_rate"]["dims"])
    ok("Names, contact details and unique texts are no groups", not any(x.split(".")[-1] in rankings.PERSONAL for x in dims) and {"owner", "customer", "activities.type", "opportunities.reason"} <= dims, dims)
    ok("Figures of one period or already in groups are not ranked", not {"new_leads", "sales_growth", "retention", "leads_by_source"} & set(m), m.keys())
    base = rankings.rankings(M, at, kpis.calculate(M)[0])["base"]
    ok("A group known for too few records does not rank rates", all(rankings.sure(M, at, m[b["measure"]], b["by"]) for b in base if "by" in b) and not rankings.sure(M, at, m["win_rate"], "customer_type"))
    M, at, *_ = studied(FILES)
    C = rankings.catalogue(M, at, kpis.calculate(M)[0])
    m = {x["key"]: x for x in C["measures"]}
    got = rankings.rank(M, at, m["actual_revenue:JOD"], "customer")
    ok("Only confirmed sales with an amount and currency are ranked, per currency", [(x["label"], x["value"]) for x in got] == [("C3", 1500), ("C1", 1000)] and [x["value"] for x in rankings.rank(M, at, m["actual_revenue:USD"], "customer")] == [200], got)
    got = rankings.rank(M, at, m["total_leads"], "source")
    ok("Missed is not ranked as a group", MISSED in rankings.split(M, at, "leads", "source") and [(x["label"], x["value"]) for x in got] == [("Web", 3), ("Fair", 2)], got)
    ok("What cannot be calculated is listed with its reason, and only what could be ranked", "Average customer satisfaction" in {x["name"] for x in C["gone"]} and not any(" by " in x["name"] or "growth" in x["name"] for x in C["gone"]) and all(x["reason"] for x in C["gone"]) and not {x["name"] for x in C["gone"]} & {x["name"] for x in C["measures"]}, C["gone"])
    ok("Single values keep their currency and confirmed sales only", {"sales.amount:JOD", "sales.amount:USD", "customers.age"} <= {v["key"] for v in C["values"]} and next(v for v in C["values"] if v["section"] == "sales")["only"] == "confirmed", C["values"])
    ok("Equal values share a rank", [x["rank"] for x in rankings.order([{"label": k, "value": v} for k, v in (("a", 1), ("b", 3), ("c", 3), ("d", 2))])] == [1, 1, 3, 4])
    ok("What a ranking leaves out is counted", m["actual_revenue:JOD"]["left"] == 2, m["actual_revenue:JOD"])
    M, at, *_ = studied({**FILES, "sales orders": ORDERS.replace("2025-05-11", "2025-05-20")})
    p = rankings.catalogue(M, at, kpis.calculate(M)[0])["periods"]["sales"]
    got = {x["label"]: x["value"] for x in rankings.over_time(M, m["actual_revenue:JOD"], p["W"])}
    ok("A week with a missing amount is not ranked, a week without sales is 0", got.get("2025-05-12/2025-05-18") == 0 and "2025-05-19/2025-05-25" not in got, got)
    M, at, *_ = studied({"leads": "Lead ID|Full Name\n1|A\n2|B"})
    C = rankings.rankings(M, at, kpis.calculate(M)[0])
    ok("Data without groups, numbers or dates give an empty catalogue, not an error", not C["dims"] and not C["values"] and not C["periods"] and not C["base"], C)


def page_tests():
    """Every figure the skill can calculate is named on a page, also when these test data do not have it."""
    ui = (PA.parent.parent / "assets" / "crm_ui.js").read_text(encoding="utf-8")
    pages = ui[ui.index("const PAGES"):ui.index("const MISSING")]
    ok("Every KPI has a place on a page", not [k["id"] for k in kpis.KPIS if f"'{k['id']}'" not in pages], [k["id"] for k in kpis.KPIS if f"'{k['id']}'" not in pages])
    ok("Every series has a place on a page", not [m[0] for m in analysis.METRICS if f"trend('{m[0]}'" not in pages])


def compare_tests():
    M, at, *_ = studied(big())
    R = lambda text: {(r["id"], r["currency"]): r for r in compare.compare(M, at, text)["rows"]}
    x, D = R("source=Web,Referral"), M.frames["opportunities"]
    src = M.frames["leads"].set_index("_key")["source"]
    for i, name in enumerate(("Web", "Referral")):
        d = D[D["lead_key"].map(src).eq(name)]
        ok(f"Win rate of {name} matches a separate count", math.isclose(x["win_rate", None]["values"][i], 100 * d["status"].eq("won").sum() / d["status"].isin(["won", "lost"]).sum()), x["win_rate", None])
    s, cust = M.frames["sales"], M.frames["leads"].dropna(subset=["customer_key"]).set_index("customer_key")["source"]
    ok("Revenue follows the links back to the lead source", x["actual_revenue", "JOD"]["values"][0] == s.loc[s["customer_key"].map(cust).eq("Web"), "amount"].sum(), x["actual_revenue", "JOD"])
    m = R("month")
    ok("Months are compared whole", m["total_leads", None]["values"] == [34, 19] and m["total_leads", None]["difference"] == -15, m["total_leads", None])
    y = compare.compare(M, at, "year")
    ok("This year is compared with the same days last year", y["groups"] == ["2024 to 07-01", "2025 to 07-01"], y["groups"])
    ok("Plans and products have their own comparison", R("plan") and set(R("product")) and ("total_leads", None) not in R("product"), R("product").keys())
    for bad in ("moon", "source=Nobody,Web"):
        try:
            compare.compare(M, at, bad)
            ok(f"Comparing by {bad} is refused", False)
        except ValueError:
            ok(f"Comparing by {bad} is refused", True)


def history_tests():
    with tempfile.TemporaryDirectory() as tmp:
        k = lambda v: [{"id": "won", "name": "Won", "section": "opportunities", "currency": None, "group": None, "value": v, "unit": "", "period": "all", "state": "calculated", "records": ["D1"]}]
        history.save(tmp, "2025-07-01", ["a.csv"], k(1), [])
        same = history.save(tmp, "2025-07-01", ["a.csv"], k(1), [])
        two = history.save(tmp, "2025-08-01", ["a.csv"], k(2), [])
        ok("Earlier results are kept once each", len(same) == 1 and [x["kpis"][0]["value"] for x in two] == [1, 2], two)
        ok("The history holds no record IDs", "records" not in two[0]["kpis"][0])
        (Path(tmp) / "20250101-000000-1.json").write_text("{", encoding="utf-8")
        ok("A damaged file is left out", len(history.read(tmp)) == 2)


PROBE = r"""
<script>(async () => {
const out = {}, P = CRMPAGE, C = P.C, wait = ms => new Promise(r => setTimeout(r, ms)), key = k => [k.id, k.currency, k.group].join('|'), $$ = q => [...document.querySelectorAll(q)];
const at = async x => { location.hash = '#' + encodeURIComponent(JSON.stringify(x)); await wait(60); }, press = async (q, t) => { const b = $$(q).find(e => e.textContent.trim().startsWith(t)); if (!b) throw Error('no ' + t); b.click(); await wait(60); };
const files = []; URL.createObjectURL = b => { files.push(b); return 'blob:x'; }; HTMLAnchorElement.prototype.click = function () { files.at(-1).label = this.download; };
const b64 = async b => { let s = ''; for (const x of new Uint8Array(await b.arrayBuffer())) s += String.fromCharCode(x); return btoa(s); };
try {
  out.check = document.body.dataset.check;
  out.kpis = CASES.map(f => Object.fromEntries(C.kpis(C.scope(f)).map(k => [key(k), [k.value, k.state, k.left_out]])));
  const K = C.ranks, flat = r => r.map(x => [x.label, x.value, x.rank, x.n]);
  out.ranks = CASES.map(f => { const sc = C.scope(f), o = {}; for (const m of K.measures) { for (const d of m.dims) o[m.key + '|' + d] = flat(K.rank(m, d, sc).list); for (const q in K.periods[m.section] || {}) o[m.key + '@' + q] = flat(K.order(K.overTime(m, K.spans(m.section, q, f), sc).filter(x => x.value != null))); } return o; });
  out.pages = {};
  for (const p of ['overview', 'leads', 'opportunities', 'customers', 'activities', 'sales', 'rankings', 'insights', 'records', 'compare', 'builder', 'quality', 'history']) for (const f of [{}, CASES[0]]) { await at({p, f}); const t = document.getElementById('view').innerText; out.pages[p + (f.source ? '+' : '')] = [document.body.dataset.failed, /NaN|undefined|\[object/.test(t), document.documentElement.scrollWidth <= innerWidth]; }
  const EIGHT = ['overview', 'leads', 'opportunities', 'customers', 'activities', 'sales', 'rankings']; await at({p: 'overview', f: {}}); out.names = Object.values(P.PAGES).map(x => x[0]); out.cards = Object.fromEntries(EIGHT.map(p => [p, P.widgets(p).map(w => [w.id, w.g || '', w.t])]));
  out.need = [...D.kpis.filter(k => k.state !== 'not_calculable').map(k => k.id), ...D.series.map(s => 't:' + s.id), ...D.forecasts.map(f => 'f:' + f.metric)]; out.parts = {}; out.about = {};
  for (const p of EIGHT) { await at({p, f: {}}); out.parts[p] = [$$('.grp').map(h => h.textContent), $$('.jumps button').map(b => b.textContent), $$('#view .card').length]; }
  for (const p of EIGHT.slice(1, 6)) { await at({p, f: {}}); const a = $$('#view a').find(a => /AI insights? for this page/.test(a.textContent)), n = P.about(p); if (a) { a.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true})); await wait(60); } out.about[p] = [n.length, a ? parseInt(a.textContent) : 0, a ? $$('.ins').length : 0]; }
  await at({p: 'insights', f: {}}); out.about.all = [D.insights.length, D.insights.length, $$('.ins').length]; out.kinds = [...new Set(D.insights.map(x => x.kind))].every(k => D.insights.filter(x => x.kind === k).every(x => $$('.ins b').some(b => b.textContent === x.title)));
  await at({p: 'sales', f: {}}); await press('.jumps button', 'Quotations'); out.jump = [document.activeElement.textContent, Math.round(document.activeElement.getBoundingClientRect().top), document.getElementById('filters').offsetHeight, innerHeight];
  out.missed = (await at({p: 'records', f: {}, d: {s: 'opportunities'}}), document.getElementById('view').innerText);
  await at({p: 'leads', f: CASES[0]}); await press('.tile', 'Total leads'); out.drill = [document.getElementById('view').innerText.match(/(\d+) records?\. Select/)?.[1], C.scope(CASES[0]).rows.leads.length, JSON.parse(decodeURIComponent(location.hash.slice(1))).f];
  $$('tr.go')[0].click(); await wait(60); out.detail = $$('dt').length; out.bad = !!window.HACKED || $$('#view img').length > 0;
  await at({p: 'rankings', f: {}}); out.rank = {}; const V = () => document.getElementById('view').innerText, bad = [], pick = (l, v) => { const s = $$(`select[aria-label="${l}"]`)[0]; if (!s) return false; s.value = v; s.dispatchEvent(new Event('change')); return true; };
  const look = w => { if (document.body.dataset.failed || /NaN|undefined|\[object/.test(V())) bad.push([w, document.body.dataset.failed, V().match(/.*(NaN|undefined|\[object).*/)?.[0]]); };
  let seen = 0; for (const m of [...$$('select[aria-label=Measure] option')].map(o => o.value)) { pick('Measure', m); for (const d of $$('select[aria-label="Rank by"] option').map(o => o.value).slice(0, 4)) { pick('Rank by', d); seen++; look(m + ' by ' + d); } for (const q of $$('select[aria-label=Period] option').map(o => o.value)) { pick('Period', q); look(m + ' per ' + q); } }
  for (const v of $$('select[aria-label=Value] option').map(o => o.value)) { pick('Value', v); look(v); }
  out.rank.bad = bad.slice(0, 5); out.rank.seen = seen;
  pick('Measure', 'total_leads'); pick('Rank by', 'source'); pick('Show groups', 'top'); pick('How many groups', '3'); const G = () => $$('h3').find(h => h.textContent.startsWith('Full ranking')).parentNode, names = () => [...G().querySelectorAll('tbody tr')].map(r => r.children[1].textContent), H = () => $$('.part~.cards h3').map(h => h.textContent);
  out.rank.top = [H().some(h => h.startsWith('Highest') && h.includes('by lead source')), H().some(h => h.startsWith('Lowest') && h.includes('by lead source'))]; const a1 = names(); [...G().querySelectorAll('th button')][2].click(); [...G().querySelectorAll('th button')][2].click(); out.rank.sort = [a1, names()];
  pick('Fewest records per group', '100'); out.rank.least = /Under 100 records, so not ranked/.test(V()); pick('Fewest records per group', '1'); pick('Against', 'best'); out.rank.best = /against the highest group, Web/.test(V());
  const box = $$('.pick').find(d => d.textContent.startsWith('Compare groups')), one = [...box.querySelectorAll('input')]; one[0].click(); await wait(20); out.rank.groups = [one.length, $$('.pick').find(d => d.textContent.startsWith('Compare groups')).querySelectorAll('input:checked').length];
  G().querySelector('tbody a').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true})); await wait(60); out.rank.open = [V().match(/(\d+) records?\. Select/)?.[1], /Total leads for Web/.test(V())]; history.back(); await wait(80); out.rank.back = $$('select[aria-label=Measure]')[0]?.value;
  await at({p: 'rankings', f: {sec: 'leads'}}); out.rank.section = $$('select[aria-label=Measure] optgroup').map(o => o.label); await at({p: 'rankings', f: {from: '1990-01-01', to: '1990-02-01'}}); look('no records'); for (const s in C.S) { await at({p: 'rankings', f: {sec: s}}); look('section ' + s); } out.rank.none = bad.length;
  await at({p: 'leads', f: {}}); const n = $$('.tile').length, first = $$('.tile span')[0].textContent; await press('button', 'Customize'); $$('.edit button').find(b => b.textContent === 'Hide').click(); await wait(60); $$('.edit button').find(b => b.textContent === '▶').click(); await wait(60);
  window.prompt = () => 'Mine'; await press('button', 'Save as a layout'); out.layout = [n, $$('.tile').length, first, $$('.tile span')[0].textContent, Object.keys(JSON.parse(localStorage.getItem('pa-crm-dashboard') || '{}').layouts || {})];
  await press('button', 'Done'); await at({p: 'builder', f: CASES[0]}); window.prompt = () => 'Web report'; await press('button', 'Save report'); await press('button', 'New report'); const s = $$('select').find(x => [...x.options].some(o => o.value === 'Web report')); await at({p: 'builder', f: {}}); const s2 = $$('select').find(x => [...x.options].some(o => o.value === 'Web report')); s2.value = 'Web report'; s2.dispatchEvent(new Event('change')); await wait(80); out.report = [document.querySelector('#preview h3').textContent, JSON.parse(decodeURIComponent(location.hash.slice(1))).f];
  files.length = 0; $$('#preview>.tools button').find(b => b.textContent === 'Excel').click(); $$('#preview>.tools button').find(b => b.textContent === 'CSV').click(); await at({p: 'leads', f: {}}); $$('.card .tools button').find(b => b.textContent === 'SVG').click(); $$('.card .tools button').find(b => b.textContent === 'PNG').click(); for (let i = 0; i < 40 && files.length < 4; i++) await wait(50);
  out.files = await Promise.all(files.map(async b => [b.label, await b64(b)]));
} catch (e) { out.error = String(e.stack || e); }
const d = document.createElement('pre'); d.id = 'probe'; d.textContent = 'PROBE' + btoa(unescape(encodeURIComponent(JSON.stringify(out)))) + '-END'; document.body.append(d);
})();</script></body>"""
# Cards of each page before the pages were divided into parts. None may disappear or move to another page.
CARDS = {
    "Small CRM": {"overview": "k:total_leads k:total_customers k:total_opportunities k:total_sales k:actual_revenue k:expected_revenue k:lead_conversion k:win_rate top t:revenue:JOD t:revenue:USD funnel overall",
        "leads": "k:total_leads k:new_leads k:lead_growth k:lead_conversion k:qualification_rate k:lead_to_opportunity c:leads_by_source c:leads_by_status t:new_leads r:lead_conversion:source funnel",
        "opportunities": "k:total_opportunities k:won k:lost k:win_rate k:expected_revenue k:average_deal c:opportunities_by_stage wonlost m:pipe:JOD m:pipe:USD r:win_rate:source sc:JOD sc:USD l:stale",
        "customers": "k:total_customers k:new_customers k:customer_growth k:retention k:acquisition t:new_customers c:customers_by_type c:customers_by_status c:customers_by_age cact k:price_by_plan c:subscriptions_by_plan c:subscriptions_by_status l:renew k:resolution_time k:satisfaction support suptype",
        "activities": "k:total_activities k:completed k:pending k:overdue k:follow_up_rate k:activity_time astat heat l:over l:next",
        "sales": "k:total_sales k:actual_revenue k:average_sale k:sales_growth k:total_quotations k:accepted k:rejected k:acceptance_rate t:revenue:JOD t:revenue:USD t:sales qstat m:cust:JOD m:cust:USD l:exp",
        "rankings": "groups values compare time gone"},
    "Larger CRM": {"overview": "k:total_leads k:total_customers k:total_opportunities k:total_sales k:actual_revenue k:expected_revenue k:lead_conversion k:win_rate top t:revenue:JOD funnel overall",
        "leads": "k:total_leads k:new_leads k:lead_growth k:lead_conversion k:qualification_rate k:lead_to_opportunity c:leads_by_source c:leads_by_status t:new_leads r:lead_conversion:source funnel r:lead_conversion:owner f:new_leads",
        "opportunities": "k:total_opportunities k:won k:lost k:win_rate k:expected_revenue k:average_deal c:opportunities_by_stage wonlost m:pipe:JOD r:win_rate:source r:win_rate:owner reasons sc:JOD l:stale",
        "customers": "k:total_customers k:new_customers k:customer_growth k:retention k:acquisition t:new_customers c:customers_by_type c:customers_by_status c:customers_by_age k:price_by_plan c:subscriptions_by_plan c:subscriptions_by_status l:renew f:new_customers",
        "activities": "k:total_activities k:completed k:pending k:overdue k:follow_up_rate k:activity_time astat t:activities_done r:follow_up_rate:owner heat l:over l:next owners",
        "sales": "k:total_sales k:actual_revenue k:average_sale k:sales_growth k:total_quotations k:accepted k:rejected k:acceptance_rate t:revenue:JOD t:sales qstat m:prod:JOD m:cust:JOD r:acceptance_rate:owner f:sales f:revenue:JOD l:exp",
        "rankings": "groups values compare time"},
    "Complete CRM": {"overview": "k:total_leads k:total_customers k:total_opportunities k:total_sales k:actual_revenue k:expected_revenue k:lead_conversion k:win_rate top t:revenue:JOD t:revenue:USD funnel overall",
        "leads": "k:total_leads k:new_leads k:lead_growth k:lead_conversion k:qualification_rate k:lead_to_opportunity c:leads_by_source c:leads_by_status t:new_leads r:lead_conversion:source funnel rating r:lead_conversion:owner l:lf",
        "opportunities": "k:total_opportunities k:won k:lost k:win_rate k:expected_revenue k:average_deal c:opportunities_by_stage wonlost m:pipe:JOD m:pipe:USD r:win_rate:source r:win_rate:owner reasons sc:JOD sc:USD l:stale",
        "customers": "k:total_customers k:new_customers k:customer_growth k:retention k:acquisition t:new_customers c:customers_by_type c:customers_by_status c:customers_by_age c:customers_by_industry cact k:price_by_plan c:subscriptions_by_plan c:subscriptions_by_status l:renew k:resolution_time k:satisfaction support suptype",
        "activities": "k:total_activities k:completed k:pending k:overdue k:follow_up_rate k:activity_time astat r:follow_up_rate:owner heat l:over l:next owners c:usage_by_feature k:time_by_feature",
        "sales": "k:total_sales k:actual_revenue k:average_sale k:sales_growth k:total_quotations k:accepted k:rejected k:acceptance_rate t:revenue:JOD t:revenue:USD t:sales qstat m:prod:JOD m:prod:USD m:cust:JOD m:cust:USD r:acceptance_rate:owner l:exp",
        "rankings": "groups values compare time"}}
PERIODIC = {"new_leads", "new_customers", "lead_growth", "sales_growth", "retention", "customer_growth", "acquisition", "customers_by_status"}


def dashboard_run(files, tmp, *extra):
    (tmp / "in").mkdir()
    write(tmp / "in", files)
    pa("profile", tmp / "in", "--out", tmp / "run")
    pa("plan", tmp / "run", "--goals", ",".join(ALL), "--depth", "quick", "--set", "*.crm.date=" + DAY)
    pa("run", tmp / "run", "--approved")
    pa("crm", tmp / "run")
    pa("report", tmp / "run", "--draft", *extra)
    return tmp / "run" / "reports" / "crm-dashboard.html"


def dashboard_part(name, files, cases):
    """Uses the real page in a browser and compares its filtered figures with the ones Python calculates."""
    import base64, io, openpyxl
    import export
    exe = export.browser()
    if not exe:
        return print("SKIP  CRM dashboard: no Chrome, Edge or Chromium found")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        page = dashboard_run(files, tmp)
        html = page.read_text(encoding="utf-8")
        ok(f"{name}: the page holds no contact details and loads nothing from outside", not re.search(r"@example|@x\.com|\"\\+?\d*079\d{7}\"", html) and not re.search(r"<(?:script|link|img)[^>]+(?:src|href)=.?http", html))
        js = json.dumps([{k: v for k, v in (("from", c.get("start")), ("to", c.get("end")), *c.get("where", {}).items()) if v} for c in cases])
        probe = tmp / "probe.html"
        probe.write_text(html.replace("</body>", PROBE.replace("(async () => {", "const CASES = " + js + ";(async () => {", 1)), encoding="utf-8")
        dom = subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp / 'browser'}", "--window-size=1200,900", "--virtual-time-budget=20000", "--dump-dom", probe.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=100).stdout
        m = re.search(r'id="probe">PROBE(.+?)-END', dom)
        ok(f"{name}: the page answered", bool(m), dom[-300:])
        if not m:
            return
        r = json.loads(base64.b64decode(m[1]))
        ok(f"{name}: every step worked", "error" not in r, r.get("error"))
        ok(f"{name}: browser and Python agree on every figure", r["check"] == "ok", r["check"])
        if name == "Small CRM":
            pa("report", tmp / "run", "--draft", "--contacts")
            ok("Contact details are included only on request", "a@x.com" in page.read_text(encoding="utf-8"))
        frames = {f.stem: pd.read_pickle(f) for f in (tmp / "run" / "crm" / "records").glob("*.pkl")}
        A = json.loads((tmp / "run" / "crm" / "analysis.json").read_text(encoding="utf-8"))
        M, at = kpis.Model(frames, json.loads((tmp / "run" / "crm" / "links.json").read_text(encoding="utf-8")), DAY, A["options"]), scope.attributes(frames)
        for c, got in zip(cases, r["kpis"]):
            bad = []
            for k in kpis.calculate(scope.subset(M, at, **c))[0]:
                if k["id"] in PERIODIC and ("start" in c or "end" in c):
                    continue
                v, state, left = got.get("|".join(x or "" for x in (k["id"], k["currency"], k["group"])), (None, None, None))
                if state != k["state"] or left != k["left_out"] or (v is None) != (k["value"] is None) or (v is not None and not math.isclose(v, k["value"], rel_tol=1e-9, abs_tol=1e-9)):
                    bad.append((k["id"], k["value"], v, k["state"], state, k["left_out"], left))
            ok(f"{name}: filtered figures agree for {c}", not bad, bad[:4])
        R = A["rankings"]
        for c, got in zip(cases, r["ranks"]):
            every, some, wrong, pairs = scope.subset(M, at, c.get("where")), scope.subset(M, at, **c), [], 0
            same = lambda a, b: len(a) == len(b) and all(x[0] == y["label"] and x[2:] == [y["rank"], y["n"]] and math.isclose(x[1], y["value"], rel_tol=1e-9, abs_tol=1e-9) for x, y in zip(a, b))
            for m in R["measures"]:
                for d in m["dims"]:
                    pairs += 1
                    if not same(got[f"{m['key']}|{d}"], py := rankings.rank(some, at, m, d)):
                        wrong.append((m["key"], d, got[f"{m['key']}|{d}"][:2], py[:2]))
                for q, ps in R["periods"].get(m["section"], {}).items():
                    pairs += 1
                    ps = [p for p in ps if p[1] >= c.get("start", "") and p[2] <= str(pd.Timestamp(c.get("end", "2200-01-01")).date() + pd.Timedelta(days=1))]
                    if not same(got[f"{m['key']}@{q}"], py := rankings.over_time(every, m, ps)):
                        wrong.append((m["key"], q, got[f"{m['key']}@{q}"][:2], py[:2]))
            ok(f"{name}: all {pairs} rankings agree with Python for {c}", pairs > 50 and not wrong, wrong[:3])
        if "error" in r:
            return
        x = r["rank"]
        ok(f"{name}: every measure, group, period and value of the rankings page is drawn", not x["bad"] and x["none"] == 0 and x["seen"] > 20, x)
        ok(f"{name}: rankings can be limited, sorted and compared", x["top"] == [True, False] and x["sort"][1] == x["sort"][0][::-1] and x["best"] and x["groups"][1] == x["groups"][0] - 1 and x["section"] == ["Leads"], x)
        ok(f"{name}: small groups can be left out and say so", x["least"] or name != "Small CRM", x)
        ok(f"{name}: a place in a ranking opens its records and the choice stays", int(x["open"][0]) == sum("Web" in v for v in at["leads"]["source"]) and x["open"][1] and x["back"] == "total_leads", x)
        wrong = {p: v for p, v in r["pages"].items() if v != ["", False, True]}
        ok(f"{name}: every page is drawn, with and without filters", len(r["pages"]) > 12 and not wrong, wrong)
        ok(f"{name}: a KPI opens exactly its records and keeps the filters", int(r["drill"][0].replace(",", "")) == r["drill"][1] and r["drill"][2] == json.loads(js)[0], r["drill"])
        ok(f"{name}: a record opens its details and text from the data never runs", r["detail"] > 3 and not r["bad"], (r["detail"], r["bad"]))
        have = {p: [x[0] for x in v] for p, v in r["cards"].items()}
        ok(f"{name}: the main pages have their agreed names and order", r["names"][:8] == ["Overview Dashboard", "Lead Analytics", "Opportunity Analytics", "Customer Analytics", "Activities Analytics", "Sales Analytics", "Statistics & Rankings", "AI Insights"], r["names"])
        lost = {p: sorted(set(ids.split()) - set(have[p])) for p, ids in CARDS[name].items() if set(ids.split()) - set(have[p])}
        ok(f"{name}: no card was lost and none is there twice", not lost and all(len(v) == len(set(v)) for v in have.values()), lost)
        shown = {i.split(":", 1)[1] if i[:2] in ("k:", "c:") else i for p, v in have.items() if p not in ("overview", "rankings") for i in v}
        ok(f"{name}: every calculated figure, series and forecast has a card on a section page", not set(r["need"]) - shown, sorted(set(r["need"]) - shown))
        ok(f"{name}: every card belongs to a named part and every part can be jumped to", all(all(x[1] for x in v) and r["parts"][p][0] == list(dict.fromkeys(x[1] for x in v)) and r["parts"][p][0] == r["parts"][p][1] for p, v in r["cards"].items() if p != "rankings") and len(r["parts"]["rankings"][1]) >= 4, r["parts"])
        ok(f"{name}: a jump stops below the filters", r["jump"][0] == "Quotations" and r["jump"][2] <= r["jump"][1] < r["jump"][3], r["jump"])
        ok(f"{name}: the insights of a page open from it, and all insights stay on their own page", all(a == b == c for a, b, c in r["about"].values()) and r["kinds"] and sum(v[0] for p, v in r["about"].items() if p != "all") == r["about"]["all"][0] > 0, r["about"])
        a = r["layout"]
        ok(f"{name}: cards can be hidden and moved, and the layout is saved", a[1] == a[0] - 1 and a[2] != a[3] and a[4] == ["Mine"], a)
        ok(f"{name}: a saved report opens again with its filters", r["report"] == ["Web report", json.loads(js)[0]], r["report"])
        got = {Path(n).suffix: base64.b64decode(b) for n, b in r["files"]}
        ok(f"{name}: all four file kinds are made", set(got) == {".xlsx", ".csv", ".svg", ".png"}, list(got))
        book = openpyxl.load_workbook(io.BytesIO(got[".xlsx"]))
        ok(f"{name}: the Excel file opens with every record", book.sheetnames == ["KPIs", "Records"] and book["Records"].max_row == r["drill"][1] + 1, (book.sheetnames, book["Records"].max_row))
        ok(f"{name}: the CSV file has the same records", len(pd.read_csv(io.BytesIO(got[".csv"]), dtype=str)) == r["drill"][1])
        ok(f"{name}: charts are saved as real images without open colours", got[".png"][:8] == b"\x89PNG\r\n\x1a\n" and b"var(--" not in got[".svg"] and b"</svg>" in got[".svg"])
        return tmp


def dashboard_tests():
    nasty = {**FILES, "leads": FILES["leads"].replace("Ahmed Ali", "<img src=x onerror=window.HACKED=1></script>", 1)}
    dashboard_part("Small CRM", nasty, [{"where": {"source": ["Web"]}}, {"where": {"customer_type": ["Company"]}}, {"start": "2025-05-01", "end": "2025-06-15"}])


def dashboard_full_tests():
    dashboard_part("Complete CRM", full(), [{"where": {"source": ["Web"]}}, {"where": {"owner": ["Rami"]}}, {"start": "2025-05-01", "end": "2025-06-15"}])


def dashboard_big_tests():
    dashboard_part("Larger CRM", big(), [{"where": {"source": ["Referral"]}}, {"where": {"owner": ["Rami", "Dana"], "plan": ["Gold"]}}, {"where": {"source": ["Web"]}, "start": "2025-01-01", "end": "2025-06-30"}])


def fair_tests():
    ok("One record is described in the singular", analysis.one("{n} open deals are past their expected closing date.") == "{n} open deal is past its expected closing date.")
    M, at, *_ = studied(big())
    c = compare.compare(M, at, "type")
    ok("Rates are not compared by a type that only won deals have", not any(r["id"] in ("win_rate", "lead_conversion") for r in c["rows"]) and any("Win rate is not compared" in n for n in c["notes"]), c["notes"])
    v = [x[0] for x in at["quotations"]["owner"]]
    ok("A quotation belongs to the employee of its deal", MISSED not in v, v[:5])


TESTS = [missing_tests, gap_tests, detect_tests, record_tests, link_tests, kpi_tests, quality_tests, analysis_tests, ranking_tests, page_tests, compare_tests, history_tests, fair_tests, dashboard_tests, dashboard_full_tests, dashboard_big_tests, pipeline_tests, flat_tests]


def main(only=()):
    todo = [t for t in TESTS if not only or t.__name__.removesuffix("_tests") in only]
    with ThreadPoolExecutor(3) as ex:
        for t, j in [(t, ex.submit(t)) for t in todo]:
            if j.exception():
                FAILED.append(f"{t.__name__}: {type(j.exception()).__name__}: {j.exception()}")
    return FAILED


if __name__ == "__main__":
    main(sys.argv[1:])
    print("\n" + ("All CRM tests passed" if not FAILED else f"{len(FAILED)} problem(s):\n- " + "\n- ".join(FAILED)))
    sys.exit(bool(FAILED))
