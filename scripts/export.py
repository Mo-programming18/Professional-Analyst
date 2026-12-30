"""Turns finished reports and the dashboard into PDF and Excel files, next to the HTML versions."""
import os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pacore import read_json

FORMATS = ("html", "pdf", "xlsx")
NUMBER = re.compile(r"-?(\d{1,3}(,\d{3})+|0|[1-9]\d*)(\.\d+)?(%?)")


def cmd_export(a):
    run = Path(a.run)
    want = [x.strip().lower().replace("excel", "xlsx") for x in a.formats.split(",") if x.strip()]
    bad = [x for x in want if x not in FORMATS]
    if bad or not want:
        sys.exit(f"error: unknown format {', '.join(bad) or '(none)'}; choose from {', '.join(FORMATS)}")
    out, data = run / "reports", run / "report.json"
    if not data.exists():
        sys.exit("error: build the reports first with 'report', then export them")
    if any(f.stat().st_mtime > data.stat().st_mtime for f in run.glob("*/results/*.json")):
        sys.exit("error: the analysis is newer than the reports. Run 'report' again, then export")
    data, failed = read_json(data), []
    pages = [out / f"{p['name']}.html" for p in data["pages"]] + [f for f in [out / "dashboard.html", *sorted(out.glob("crm*-dashboard.html"))] if f.exists()]
    if "html" in want:
        print("\n".join(map(str, pages)))
    if "xlsx" in want:
        try:
            print(workbook(out / "analysis.xlsx", data))
        except Exception as e:
            failed.append(f"Excel: {type(e).__name__}: {e}")
    if "pdf" in want:
        exe = browser()
        if not exe:
            failed.append("PDF: this needs Google Chrome, Microsoft Edge or Chromium. Install one, set PA_BROWSER to its path, or open the HTML file and choose Print, Save as PDF")
        else:
            with ThreadPoolExecutor(3) as pool:
                for f, err in pool.map(lambda f: pdf(exe, f), pages):
                    failed.append(f"PDF: {f.name}: {err}") if err else print(f)
    if failed:
        sys.exit("error: " + "\n".join(failed))

# ---------------------------------------------------------------------- pdf

def browser():
    if os.environ.get("PA_BROWSER"):
        return os.environ["PA_BROWSER"] if Path(os.environ["PA_BROWSER"]).exists() else None
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "msedge", "chrome"):
        if shutil.which(n):
            return shutil.which(n)
    win = [Path(os.environ[v]) / p for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(v)
           for p in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")]
    mac = [Path(f"/Applications/{n}.app/Contents/MacOS/{n}") for n in ("Google Chrome", "Microsoft Edge", "Chromium")]
    return next((str(p) for p in win + mac if p.exists()), None)


def pdf(exe, page):
    """Prints one page with a separate, empty browser profile, so the user's own browser is not touched."""
    page = page.resolve()
    target = page.with_suffix(".pdf")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        made = Path(tmp) / "out.pdf"
        cmd = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
               f"--user-data-dir={Path(tmp) / 'profile'}", "--window-size=1100,1400", "--no-pdf-header-footer", "--virtual-time-budget=5000", f"--print-to-pdf={made}", page.as_uri() + "#print"]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=120)
        except (subprocess.TimeoutExpired, OSError) as e:
            return target, f"the browser did not finish ({type(e).__name__})"
        if not made.exists() or made.read_bytes()[:5] != b"%PDF-":
            return target, "the browser made no PDF. " + r.stderr.decode("utf-8", "replace").strip()[-200:]
        if made.stat().st_size < 5000:
            return target, "the page came out blank, so no PDF was saved. Open the HTML file to check it"
        shutil.move(made, target)
    return target, None

# -------------------------------------------------------------------- excel

def value(v, first):
    """Text such as 1,234 or 12.5% becomes a real number; labels and codes such as 007 stay text."""
    m = None if first or not isinstance(v, str) else NUMBER.fullmatch(v)
    if not m:
        return v, None
    x = float(v.rstrip("%").replace(",", ""))
    digits = "." + "0" * (len(m[3]) - 1) if m[3] else ""
    return (x / 100, f"0{digits}%") if m[4] else (x if m[3] else int(x), f"#,##0{digits}")


class Sheet:
    def __init__(self, book, name):
        from openpyxl.styles import Font, PatternFill
        clean = re.sub(r"[\[\]:*?/\\']", " ", name).strip()[:31] or "Sheet"
        base, k = clean, 2
        while clean.casefold() in {s.casefold() for s in book.sheetnames}:
            clean, k = f"{base[:28]} {k}", k + 1
        self.ws, self.r, self.Font = book.create_sheet(clean), 1, Font
        self.fill = PatternFill("solid", fgColor="E8EEF7")
        self.ws.sheet_view.showGridLines = False
        self.widths = {}

    def put(self, c, v, fmt=None, bold=False, size=11, wrap=False):
        from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
        from openpyxl.styles import Alignment
        cell = self.ws.cell(self.r, c)
        if isinstance(v, str):
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", v)[:32000]
            cell.data_type = "s"            # text from the data can never become a formula
            cell.quotePrefix = v[:1] in ("=", "+", "-", "@")
        else:
            cell.value = v
        if fmt:
            cell.number_format = fmt
        if bold or size != 11:
            cell.font = self.Font(bold=bold, size=size)
        cell.alignment = Alignment(wrap_text=wrap, vertical="top")
        return cell

    def line(self, text, **k):
        self.put(1, text, **k)
        self.r += 1

    def table(self, title, head, rows):
        """Returns (first data row, last data row)."""
        self.line(title, bold=True)
        for i, h in enumerate(head, 1):
            self.put(i, str(h), bold=True).fill = self.fill
            self.widths[i] = max(self.widths.get(i, 10), min(len(str(h)) + 2, 40))
        self.r += 1
        a = self.r
        for row in rows:
            for i, v in enumerate(row, 1):
                x, f = value("Missed" if v is None else v, i == 1)
                self.put(i, x, f or ("#,##0.##" if isinstance(x, float) else None))
                self.widths[i] = max(self.widths.get(i, 10), min(len(str(v)) + 2, 48))
            self.r += 1
        b = self.r - 1
        self.r += 1
        return a, b

    def done(self):
        from openpyxl.utils import get_column_letter
        for i, w in self.widths.items():
            self.ws.column_dimensions[get_column_letter(i)].width = w


def figure(m, s, c):
    return None if not c else s if m["agg"] == "sum" else s / c


def grouped(cube, at):
    out = {}
    for i, g in enumerate(at):
        row = out.setdefault(g, [0] + [[0.0, 0] for _ in cube["measures"]])
        row[0] += cube["cells"]["n"][i]
        for j in range(len(cube["measures"])):
            row[j + 1][0] += cube["cells"]["s"][j][i]
            row[j + 1][1] += cube["cells"]["c"][j][i]
    return {g: [r[0]] + [figure(m, *x) for m, x in zip(cube["measures"], r[1:])] for g, r in out.items()}


def dashboard_sheet(book, title, cube):
    from openpyxl.chart import BarChart, LineChart, Reference
    S = Sheet(book, f"{title} dashboard")
    S.line(f"{title} dashboard", bold=True, size=15)
    S.r += 1
    M = cube["measures"]
    word = lambda m: "share" if m["rate"] else "total" if m["agg"] == "sum" else "average"
    head = ["Rows"] + [f"{m['name']} ({word(m)})" for m in M]
    full = grouped(cube, [0] * len(cube["cells"]["n"]))[0]
    S.table("Key figures", ["Figure", "Value"], list(zip(head, full)))
    for r in range(S.r - 1 - len(head), S.r - 1):
        k = r - (S.r - 1 - len(head))
        if k and M[k - 1]["rate"]:
            S.ws.cell(r, 2).number_format = "0.0%"
    side, at = max(len(head) + 3, 7), [S.r]
    main = 2 if M else 1
    def block(name, rows, kind):
        a, b = S.table(name, [name.removeprefix("By "), *head], rows)
        for j, m in enumerate(M):
            for r in range(a, b + 1):
                S.ws.cell(r, j + 3).number_format = "0.0%" if m["rate"] else "#,##0.##" if m["agg"] == "sum" else "#,##0.00"
        if len(rows) < 2:
            return
        c = LineChart() if kind == "line" else BarChart()
        if kind == "bar":
            c.type = "bar"
            c.y_axis.scaling.min = 0 if all((r[main] or 0) >= 0 for r in rows) else None
            c.x_axis.scaling.orientation = "maxMin"
        if any(r[main] is None for r in rows):
            return                      # Excel would draw the word Missed as a zero
        c.title, c.legend, c.height, c.width = f"{head[main - 1]} {name[0].lower() + name[1:]}", None, 7.5, 17
        c.x_axis.delete = c.y_axis.delete = False
        c.add_data(Reference(S.ws, min_col=main + 1, min_row=a, max_row=min(b, a + (400 if kind == "line" else 11))))
        c.set_categories(Reference(S.ws, min_col=1, min_row=a, max_row=min(b, a + (400 if kind == "line" else 11))))
        if kind == "line":
            c.series[0].smooth = False
        from openpyxl.utils import get_column_letter
        S.ws.add_chart(c, f"{get_column_letter(side)}{at[0]}")
        at[0] += 17
    if cube["time"]:
        t, G = cube["time"], grouped(cube, cube["cells"]["p"])
        block(f"By {t['word']}", [[t["periods"][g] + (" (incomplete)" if g in t["partial"] else ""), *G[g]] for g in sorted(G) if g >= 0], "line")
    for k, d in enumerate(cube["dims"]):
        G = grouped(cube, cube["cells"]["d"][k])
        rows = [[d["values"][g], *G[g]] for g in (sorted(G) if d["ordered"] else sorted(G, key=lambda g: -(G[g][main - 1] or 0)))]
        block(f"By {d['name']}", rows, "bar")
    for n in cube["notes"]:
        S.line(n)
    S.done()


def workbook(path, data):
    from openpyxl import Workbook
    book = Workbook()
    book.remove(book.active)
    O = Sheet(book, "Overview")
    O.ws.column_dimensions["A"].width = 110
    for p in data["pages"]:
        i, v = p["insights"] or {}, p["verdict"]
        O.line(p["title"], bold=True, size=15)
        O.line(" | ".join(x for x in (p["date"], p["plan"].get("file"), p["question"]) if x))
        O.line(f"Verdict: {v['label']}", bold=True)
        for x in v["fix"] + v["caveats"]:
            O.line(f"• {x}", wrap=True)
        for k in ("headline", "summary"):
            if i.get(k):
                O.line(i[k], bold=k == "headline", wrap=True)
        for k in p["kpis"]:
            O.line(" ".join(str(x) for x in (k.get("label"), "=" if k.get("label") else "", k.get("value"), k.get("note") or "") if x))
        for h, xs in (("Key insights", [f"{x['title']}: {x['text']}" for x in i.get("insights") or []]),
                      ("Recommendations", [f"{x['action']} {x.get('why', '')}" for x in i.get("recommendations") or []]), ("Limitations", i.get("limitations") or [])):
            if xs:
                O.line(h, bold=True)
                for x in xs:
                    O.line(f"• {x}", wrap=True)
        O.r += 1
    for p in data["pages"]:
        if p["name"] in data["cubes"]:
            dashboard_sheet(book, p["title"], data["cubes"][p["name"]])
        F = Sheet(book, f"{p['title']} findings")
        F.table("Findings", ["ID", "Stage", "Strength", "Finding", "Caveat"], [[f["id"], f["stage"], f["strength"], f["statement"], f.get("caveat") or ""] for r in p["results"] for f in r["findings"]])
        F.table("Quality checks", ["Check", "Result", "Detail"], [[c["check"], c["status"], c["detail"]] for c in p["checks"]]) if p["checks"] else None
        F.done()
        T = Sheet(book, f"{p['title']} tables")
        for t in [t for r in p["results"] for t in r["tables"]] + (p["cleaning"] or {}).get("tables", []):
            T.table(t["title"], t["columns"], t["rows"])
        T.done()
    book.save(path)
    return path
