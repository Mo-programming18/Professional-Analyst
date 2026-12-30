"""Checks the CRM module on small made-up files whose right answers are written here.  python selftest_crm.py"""
import json, math, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pacore import MISSED, period_table, with_missed  # noqa: E402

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


TESTS = [missing_tests, gap_tests]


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
