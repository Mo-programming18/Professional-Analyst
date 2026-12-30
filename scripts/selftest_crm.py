"""Checks the CRM module on small made-up files whose right answers are written here.  python selftest_crm.py"""
import json, math, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crm import detect  # noqa: E402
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
    """Text table -> proposal without touching the disk."""
    raw = table(text)
    df, profile = infer_table(raw)
    o = detect.parse(settings.get("set", {}), lambda c: c)
    p = detect.propose(name, df, profile, o, lambda: raw)
    return p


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
        p = read(name, text)
        ok(f"{name} is recognised without questions", list(p["sections"]) == [want] and not [q for q in p["questions"] if "currency" not in q["text"]], (list(p["sections"]), p["questions"]))
        p = read("export", text)
        ok(f"{name} is recognised without its table name", list(p["sections"]) == [want], list(p["sections"]))
    p = read("people", "Name|Email\nA|a@x.com\nB|b@x.com")
    ok("Name and email alone are no section", not p["sections"], p["sections"])
    p = read("deals", DEALS.replace("Proposal", "Parked"))
    ok("Unknown statuses are asked about, not guessed", any("Parked" in q["text"] for q in p["questions"]), p["questions"])
    p = read("deals", DEALS.replace("Proposal", "Parked"), set={"status.Opportunity Stage": "Parked>open"})
    ok("An answered status is used", not p["questions"], p["questions"])
    p = read("leads", LEADS.replace("Lead Source", "Mail").replace("|Web|", "|q@x.com|").replace("|Fair|", "|r@x.com|").replace("|Email|", "|Contact|"))
    ok("An unclear column becomes a question", any("email addresses" in q["text"] for q in p["questions"]), p["questions"])
    for bad in ({"section": "nonsense"}, {"status.X": "a>b"}, {"date": "1/2/2025"}, {"oops": "1"}):
        try:
            detect.parse(bad, lambda c: c)
            ok(f"Setting {bad} is refused", False)
        except ValueError:
            ok(f"Setting {bad} is refused", True)


TESTS = [missing_tests, gap_tests, detect_tests]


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
