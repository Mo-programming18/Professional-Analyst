"""Shared foundation for ProfessionalAnalyst: loading, typing, profiling, time
handling, and the Context object that every analysis agent receives."""
import csv, hashlib, io, json, math, re, sqlite3, difflib
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

import spss

# ---------------------------------------------------------------- utilities

def to_jsonable(o):
    if isinstance(o, dict):
        return {str(k): to_jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set, np.ndarray, pd.Index)):
        return [to_jsonable(v) for v in list(o)]
    if isinstance(o, pd.Series):
        return [to_jsonable(v) for v in o.tolist()]
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if math.isfinite(o) else None
    if o is None or o is pd.NaT or o is pd.NA:
        return None
    if isinstance(o, (pd.Timestamp, datetime, date)):
        return o.isoformat()
    return str(o)


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(to_jsonable(obj), ensure_ascii=False, indent=1), encoding="utf-8")
    for attempt in range(20):       # Windows: a reader may briefly hold the file
        try:
            tmp.replace(path)
            return
        except PermissionError:
            import time
            time.sleep(0.05)
    tmp.replace(path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def file_hash(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fmt(x, unit=""):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "-"
    a = abs(x)
    if a >= 1000:
        s = f"{x:,.0f}"
    elif a >= 100:
        s = f"{x:.1f}"
    elif a >= 1:
        s = f"{x:.2f}"
    elif a == 0:
        s = "0"
    else:
        s = f"{x:.3g}"
    if "." in s and "e" not in s:
        s = s.rstrip("0").rstrip(".")
    return s + unit


def pct(x, digits=1):
    return "-" if x is None or not math.isfinite(x) else f"{100 * x:.{digits}f}%"


def slug(s):
    s = re.sub(r"[^\w]+", "_", str(s), flags=re.UNICODE).strip("_").lower()
    return s[:48] or "dataset"


def tokens(name):
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(name))
    return [t for t in re.split(r"[\W_]+", s.lower()) if t]


def bh_adjust(ps):
    """Benjamini-Hochberg adjusted p-values (controls false discoveries)."""
    ps = np.asarray(ps, float)
    if not len(ps):
        return ps
    order = np.argsort(ps)
    ranked = ps[order] * len(ps) / np.arange(1, len(ps) + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty_like(ranked)
    out[order] = np.minimum(ranked, 1)
    return out

# ------------------------------------------------------------------ loading

SUPPORTED = {".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".xls", ".json", ".jsonl",
             ".ndjson", ".parquet", ".db", ".sqlite", ".sqlite3"} | spss.EXTS


def _decode(path, encoding=None):
    raw = Path(path).read_bytes()
    if encoding:
        return raw.decode(encoding), encoding, []
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16", []
    try:
        return raw.decode("utf-8-sig"), "utf-8", []
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace"), "cp1252", [
            "File is not UTF-8; read as cp1252. If names look garbled, re-profile with "
            "--encoding (for example cp1256 for Arabic)."]


def _delimited(path, encoding):
    text, enc, notes = _decode(path, encoding)
    sample = text[:65536]
    try:
        sep = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        head = sample.split("\n", 1)[0]
        sep = max(",;\t|", key=head.count)
    # Python's csv reader, not pandas: pandas can shift columns when a row has extra fields.
    csv.field_size_limit(10 ** 9)
    rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=sep, skipinitialspace=True) if any(c.strip() for c in r)]
    if not rows:
        return pd.DataFrame(), ["File is empty."]
    width, head, body, long, short = len(rows[0]), rows[0], [], 0, 0
    while width > 1 and not head[width - 1].strip() and all(len(r) < width or not r[width - 1].strip() for r in rows):
        width -= 1                       # a trailing delimiter on every line
    for r in rows[1:]:
        if len(r) > width and any(c.strip() for c in r[width:]):
            long += 1
            continue
        if len(r) < width:
            short += 1
            r = r + [None] * (width - len(r))
        body.append(r[:width])
    if long:
        notes.append(f"{long} line(s) had more fields than the header and were skipped, because their values cannot be placed safely.")
    if short:
        notes.append(f"{short} line(s) had fewer fields than the header; the rest was read as missing.")
    names = [c.strip() or f"column_{k + 1}" for k, c in enumerate(head[:width])]
    return pd.DataFrame(body, columns=names, dtype=object), notes


def _tidy_sheet(raw):
    """Find the header row in a sheet that may start with titles or blank rows."""
    raw = raw.dropna(how="all").dropna(axis=1, how="all")
    if raw.empty:
        return pd.DataFrame(), []
    counts = raw.notna().sum(axis=1).to_numpy()
    need = 0.8 * counts.max()
    pos = 0
    for i in range(min(15, len(raw))):
        if counts[i] >= need:
            pos = i
            break
    head = [str(v).strip() if pd.notna(v) else f"column_{j + 1}" for j, v in enumerate(raw.iloc[pos])]
    df = raw.iloc[pos + 1:].reset_index(drop=True)
    df.columns = head
    return df, ([f"Skipped {pos} title row(s) above the header."] if pos else [])


def load_tables(path, encoding=None, table=None):
    """Return [(table_name, dataframe, notes)]. Everything stays raw: no typing here."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f"Unsupported file type {ext!r}. Supported: {', '.join(sorted(SUPPORTED))}")
    out = []
    if ext in (".csv", ".tsv", ".txt"):
        df, notes = _delimited(path, encoding)
        out.append((path.stem, df, notes))
    elif ext in (".xlsx", ".xlsm", ".xls"):
        with pd.ExcelFile(path) as book:
            names = [table] if table else book.sheet_names
            for sheet in names:
                df, notes = _tidy_sheet(book.parse(sheet, header=None, dtype=object,
                                                   keep_default_na=False, na_values=[""]))
                if len(df):
                    out.append((sheet, df, notes))
    elif ext in (".json", ".jsonl", ".ndjson"):
        text, _, notes = _decode(path, encoding)
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            obj = [json.loads(line) for line in text.splitlines() if line.strip()]
        if isinstance(obj, dict):
            lists = {k: v for k, v in obj.items() if isinstance(v, list) and v and isinstance(v[0], dict)}
            tables = lists or {path.stem: [obj]}
        else:
            tables = {path.stem: obj}
        for name, rows in tables.items():
            if table is None or name == table:
                out.append((name, pd.json_normalize(rows), list(notes)))
    elif ext in spss.EXTS:
        df, meta = spss.read(path, encoding)
        df.attrs["spss"] = meta
        out.append((path.stem, df, []))
    elif ext == ".parquet":
        try:
            out.append((path.stem, pd.read_parquet(path), []))
        except ImportError:
            raise ValueError("Reading parquet needs pyarrow. Install it, or export the file to CSV.")
    else:
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            names = [r[0] for r in con.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%'")]
            for name in names:
                if table is None or name == table:
                    quoted = '"' + name.replace('"', '""') + '"'
                    out.append((name, pd.read_sql_query(f"select * from {quoted}", con), []))
        finally:
            con.close()
    for i, (name, df, notes) in enumerate(out):
        seen, cols = Counter(), []
        for c in df.columns:
            c = re.sub(r"\s+", " ", str(c)).strip() or "column"
            seen[c] += 1
            cols.append(c if seen[c] == 1 else f"{c}_{seen[c]}")
        df.columns = cols
    return out

# ------------------------------------------------------------------- typing

MISSING = {"", "na", "n/a", "#n/a", "nan", "null", "nil", "-", "--", "?", "missing", "(blank)", "nat"}
REGION_CODES = {"EU", "EMEA", "APAC", "LATAM", "MEA", "SA", "AS", "AF", "OC", "MENA", "US", "UK"}
TRUE, FALSE = {"true", "yes", "y", "t"}, {"false", "no", "n", "f"}
MONTHS = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
ISO = re.compile(r"^\d{4}[-/.]\d{1,2}([-/.]\d{1,2})?([T ]\d.*)?$")
DMY = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})([T ]\d.*)?$")
NAMED = re.compile(rf"^(\d{{1,2}}[\s\-/]*{MONTHS}[\s\-/,]*\d{{2,4}}|{MONTHS}[\s\-/]*(\d{{1,2}},?\s+)?\d{{4}}|"
                   rf"{MONTHS}-\d{{2}})([T ]\d.*)?$", re.I)
CURRENCY = re.compile(r"(?i)[$€£¥₹﷼]|\b(usd|eur|gbp|sar|aed|jod|egp|qar|kwd|ils|inr)\b")
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")


def _num(text, comma_decimal):
    s = CURRENCY.sub("", text.translate(DIGITS)).replace("\u00a0", "").replace(" ", "").replace("٬", ",")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").rstrip("%")
    if comma_decimal:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        if not re.match(r"^[+-]?\d{1,3}(,\d{2,3})*(\.\d+)?$", s):
            return None
        s = s.replace(",", "")
    if not re.match(r"^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$", s, re.I):
        return None
    v = float(s)
    return -v if neg else v


def _dates(values, dayfirst):
    """Parse unique strings to timestamps. Returns (mapping, info)."""
    iso = [v for v in values if ISO.match(v)]
    dmy = [(v, DMY.match(v)) for v in values if DMY.match(v)]
    named = [v for v in values if not ISO.match(v) and not DMY.match(v) and NAMED.match(v)]
    info = {}
    if dmy and dayfirst is None:
        first = sum(int(m[1]) > 12 for _, m in dmy)
        second = sum(int(m[2]) > 12 for _, m in dmy)
        if first and second:
            info["date_order"] = "mixed"
            dayfirst = first >= second
        elif first or second:
            dayfirst = bool(first)
            info["date_order"] = "day-first" if first else "month-first"
        else:
            dayfirst = False
            info["date_order"] = "ambiguous"
    out = {}
    def parse(vals, **kw):
        if vals:
            got = pd.to_datetime(pd.Series(vals, dtype=object), format="mixed", errors="coerce", utc=True, **kw)
            for v, t in zip(vals, got):
                if pd.notna(t):
                    out[v] = t.tz_localize(None)
    parse(iso)
    parse([v for v, _ in dmy], dayfirst=bool(dayfirst))
    parse(named)
    return out, info


def type_column(s, name="", force=None, dayfirst=None):
    """Convert one raw column. Returns (series, info). Values that do not fit the
    detected type become missing AND are counted, so nothing vanishes silently."""
    info = {"unparsed": 0, "unparsed_examples": [], "whitespace_fixed": 0, "missing_tokens": 0}
    if pd.api.types.is_bool_dtype(s):
        return s.astype("boolean"), {**info, "type": "boolean"}
    if pd.api.types.is_numeric_dtype(s) and force in (None, "number"):
        return s.astype(float), {**info, "type": "number"}
    if pd.api.types.is_datetime64_any_dtype(s):
        s = pd.to_datetime(s, utc=True).dt.tz_localize(None)
        return s, {**info, "type": "date"}
    nn = s.dropna()
    if len(nn) and force is None:
        kinds = {type(v) for v in nn}
        if kinds <= {int, float, np.int64, np.float64}:
            return pd.to_numeric(s).astype(float), {**info, "type": "number"}
        if kinds == {bool}:
            return s.astype("boolean"), {**info, "type": "boolean"}
        if all(issubclass(k, (datetime, date, pd.Timestamp)) for k in kinds):
            return pd.to_datetime(s, errors="coerce"), {**info, "type": "date"}

    def as_text(v):
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
    raw = s.map(lambda v: v if isinstance(v, str) else as_text(v), na_action="ignore").astype(object)
    uniq = pd.unique(raw.dropna())
    squash = {u: re.sub(r"\s+", " ", u).strip() for u in uniq}
    keep_na = any(v.upper() in REGION_CODES for v in squash.values())
    miss = {u for u, v in squash.items()
            if v.lower() in MISSING and not (keep_na and v.upper() == "NA")}
    counts = raw.value_counts()
    info["whitespace_fixed"] = int(sum(counts[u] for u, v in squash.items() if u != v and u not in miss))
    info["missing_tokens"] = int(sum(counts[u] for u in miss if squash[u] != ""))
    text = raw.map(lambda v: None if v in miss else squash[v], na_action="ignore").astype(object)
    text = text.where(text.notna(), None)
    vals = [squash[u] for u in uniq if u not in miss]
    vals = list(dict.fromkeys(vals))
    if not vals:
        return pd.Series([None] * len(s), index=s.index, dtype=object), {**info, "type": "empty"}
    n = {v: 0 for v in vals}
    for u, c in counts.items():
        if u not in miss:
            n[squash[u]] += int(c)
    total = sum(n.values())
    share = lambda ok: sum(n[v] for v in ok) / total

    def finish(mapping, kind, extra=None):
        lost = [v for v in vals if v not in mapping]
        info["unparsed"] = sum(n[v] for v in lost)
        info["unparsed_examples"] = lost[:5]
        return mapping, {**info, "type": kind, **(extra or {})}

    if force in (None, "boolean"):
        low = {v.lower() for v in vals}
        if low <= TRUE | FALSE and (len(low) == 2 or force):
            m, i = finish({v: v.lower() in TRUE for v in vals}, "boolean")
            return text.map(m).astype("boolean"), i
    if force in (None, "number"):
        lead_zero = any(re.match(r"^0\d+$", v) for v in vals)
        if force or not lead_zero:
            euro = sum(bool(re.match(r"^\D{0,4}\d{1,3}(\.\d{3})*,\d{1,2}\D{0,4}$", v)) for v in vals)
            plain = sum(bool(re.search(r"\.\d{1,2}\D*$", v)) for v in vals)
            euro = euro > 0 and euro > plain
            m = {v: _num(v, euro) for v in vals}
            m = {k: v for k, v in m.items() if v is not None}
            if m and (force or share(m) >= 0.9):
                unit = "%" if sum(v.endswith("%") for v in m) > len(m) / 2 else ""
                m, i = finish(m, "number", {"unit": unit, **({"decimal_comma": True} if euro else {})})
                return text.map(m).astype(float), i
    if force in (None, "date"):
        m, extra = _dates(vals, dayfirst)
        if m and (force or share(m) >= 0.9):
            m, i = finish(m, "date", extra)
            return pd.to_datetime(text.map(m)), i
    return text, {**info, "type": "text"}

# -------------------------------------------------------------------- roles

MEAN_WORDS = {"rate", "ratio", "pct", "percent", "percentage", "price", "avg", "average", "mean", "median",
              "score", "rating", "age", "temperature", "temp", "share", "index", "satisfaction", "nps", "csat",
              "margin%", "salary", "wage", "balance", "stock", "inventory", "headcount", "capacity", "level",
              "height", "weight", "bmi", "pressure", "speed", "humidity", "latitude", "longitude", "lat", "lon",
              "tenure", "discount", "grade", "gpa", "density", "utilization", "days", "duration", "experience"}
ID_WORDS = {"id", "uuid", "guid", "key", "sku", "ssn", "phone", "mobile", "email", "invoice", "ref", "reference"}
CODE_WORDS = {"code", "zip", "postal", "postcode", "type", "class", "category", "segment", "group", "cluster",
              "level", "grade", "tier", "status", "month", "quarter", "week", "weekday", "day", "hour"}
TARGET_WORDS = ["revenue", "sales", "amount", "turnover", "total", "profit", "churn", "churned", "attrition", "converted",
                "conversion", "spend", "cost", "value", "income", "orders", "score", "price", "quantity", "units"]


def role_of(name, s, info, n):
    tk, nn = set(tokens(name)), s.dropna()
    u = int(nn.nunique())
    if info["type"] == "empty" or u == 0:
        return "empty"
    if u == 1:
        return "constant"
    if info["type"] == "date":
        return "time"
    if info["type"] == "boolean":
        return "binary"
    ratio = u / max(len(nn), 1)
    if info["type"] == "number":
        whole = bool((nn == nn.round()).all())
        if tk & ID_WORDS and whole:
            return "id"
        if whole and ratio > 0.99 and len(nn) > 20 and (nn.is_monotonic_increasing and
                (nn.diff().dropna() == 1).mean() > 0.95):
            return "id"
        if "year" in tk and whole and nn.between(1900, 2100).all():
            return "category"
        if set(nn.unique()) <= {0.0, 1.0}:
            return "binary"
        if whole and u <= 31 and tk & CODE_WORDS and "days" not in tk:
            return "category"
        return "measure"
    words = nn.head(2000).map(lambda v: len(str(v).split())).mean()
    if words >= 4 and u > 20 and ratio > 0.2:
        return "text"
    if tk & ID_WORDS or (ratio > 0.95 and len(nn) > 20):
        return "id"
    return "category"


def agg_of(name, role, info):
    if role == "binary" or info.get("unit") == "%" or set(tokens(name)) & MEAN_WORDS:
        return "mean"
    return "sum"


def outlier_bounds(s):
    """Tukey 3xIQR fences, on a log scale when the data are positive and skewed."""
    s = s.dropna()
    if len(s) < 20 or s.nunique() < 5:
        return None
    use_log = s.min() > 0 and s.skew() > 1
    v = np.log(s) if use_log else s
    q1, q3 = np.percentile(v, [25, 75])
    if q3 == q1:
        return None
    lo, hi = q1 - 3 * (q3 - q1), q3 + 3 * (q3 - q1)
    return (float(np.exp(lo)), float(np.exp(hi))) if use_log else (float(lo), float(hi))


def spelling_groups(s):
    """Case-only variants of the same category, as {variant: most common form}."""
    counts, groups, out = s.dropna().value_counts(), {}, {}
    for v in counts.index:
        groups.setdefault(str(v).casefold(), []).append(v)
    for vs in groups.values():
        for v in vs[1:]:
            out[v] = vs[0]
    return out


def near_duplicates(s, limit=80):
    counts = s.dropna().value_counts()
    vals = [str(v) for v in counts.index]
    if len(vals) > limit:
        return []
    found = []
    for i, a in enumerate(vals):
        for b in vals[i + 1:]:
            if min(len(a), len(b)) < 4 or re.sub(r"\D", "", a) != re.sub(r"\D", "", b):
                continue
            if counts.iloc[vals.index(b)] < 0.2 * counts.iloc[i] and \
               difflib.SequenceMatcher(None, a.casefold(), b.casefold()).ratio() >= 0.8 and a.casefold() != b.casefold():
                found.append({"likely_typo": b, "of": a, "rows": int(counts.iloc[vals.index(b)])})
    return found[:10]


SENTINELS = {float(s + "9" * k) for s in ("", "-") for k in range(3, 10)} | {-1.0, -9.0, -99.0}
FILLERS = {"test", "testing", "tbd", "tba", "xxx", "xxxx", "asdf", "dummy", "placeholder", "to be determined"}
START = {"start", "begin", "opened", "created", "order", "ordered", "hire", "hired", "birth", "born", "dob", "admission", "admitted",
         "checkin", "signup", "joined", "from", "issued"}
END = {"end", "ended", "finish", "finished", "closed", "delivered", "delivery", "shipped", "ship", "shipping", "termination", "terminated",
       "discharge", "discharged", "checkout", "resolved", "completed", "cancelled", "death", "expiry", "expired"}


def impossible_values(df, cols):
    """Values that cannot be right, or that look like a code for 'unknown'. Nothing is changed:
    each one becomes a question, because only the user knows (a -1 may be a return, 999 a real price)."""
    out, n = [], len(df)
    def add(kind, where, count, text, fix=""):
        out.append({"kind": kind, "columns": where, "count": int(count), "share": count / max(n, 1), "text": text, "fix": fix})
    for c, d in cols.items():
        if c not in df:
            continue
        s, tk = df[c].dropna(), set(tokens(c))
        if s.empty:
            continue
        if d["type"] == "number":
            v, codes = np.sort(s.unique()), set()
            for code in sorted(SENTINELS & {float(v[0]), float(v[-1])}):
                rest = v[v != code]
                k = int((s == code).sum())
                if len(rest) < 3 or k > .5 * len(s):
                    continue
                # a code stands far away from every real value; running numbers and real prices do not
                alone = rest.min() >= 0 if code < 0 else code > 3 * max(rest.max(), 1)
                if alone:
                    codes.add(code)
                    add("placeholder", [c], k, f"{c}: {k} row(s) hold {lab(code)}, far from every other value. Is that a code for unknown?", f"blank.{c}={lab(code)}")
            r = s[~s.isin(codes)]
            is_pct = d.get("unit") == "%" or tk & {"pct", "percent", "percentage"}
            open_ended = tk & {"growth", "change", "delta", "increase", "markup", "roi", "return", "variance", "margin", "vs", "target"}
            if is_pct and not open_ended:
                bad = int(((r > 100) | (r < 0)).sum())
                if 0 < bad < .2 * len(r):
                    add("percentage", [c], bad, f"{c}: {bad} percentage(s) lie outside 0 to 100. Are they errors?", f"blank.{c}=<0;>100")
            elif "age" in tk and not tk & {"days", "months", "hours", "account", "group"}:
                bad = int(((r > 120) | (r < 0)).sum())
                if 0 < bad < .2 * len(r):
                    add("age", [c], bad, f"{c}: {bad} age(s) lie below 0 or above 120. Are they errors?", f"blank.{c}=<0;>120")
            elif tk & {"quantity", "qty", "units", "duration", "height", "weight", "count", "headcount", "tenure", "price"} and not tk & {"change", "delta", "diff", "net"}:
                bad = int((r < 0).sum())
                if 0 < bad < .2 * len(r):
                    add("negative", [c], bad, f"{c}: {bad} value(s) are below zero. Are they returns or errors?", f"blank.{c}=<0")
        elif d["type"] == "date":
            u = np.sort(s.dt.normalize().unique())
            for day in ("1899-12-30", "1899-12-31", "1900-01-01", "1970-01-01", "9999-12-31"):
                t = pd.Timestamp(day)
                k = int((s.dt.normalize() == t).sum())
                rest = pd.DatetimeIndex(u[u != np.datetime64(t)])
                if k and len(rest) >= 3 and k <= .5 * len(s) and min(abs((x - t).days) for x in (rest[0], rest[-1])) > 730:
                    add("placeholder", [c], k, f"{c}: {k} row(s) are dated {day}, a common filler date. Should they count as unknown?", f"blank.{c}={day}")
        elif d["type"] == "text" and d["role"] != "text":
            hit = s[s.map(lambda x: str(x).casefold() in FILLERS)]
            if 0 < len(hit) < .1 * len(s):
                eg = sorted(set(map(str, hit)))
                add("placeholder", [c], len(hit), f"{c}: {len(hit)} row(s) say {', '.join(map(repr, eg[:3]))}. Is that filler or test data?", f"blank.{c}={';'.join(eg)}")
    dates = [c for c, d in cols.items() if d["type"] == "date" and c in df]
    ends = [c for c in dates if set(tokens(c)) & END]
    for a in [c for c in dates if set(tokens(c)) & START and c not in ends]:
        for b in ends:
            both = df[[a, b]].dropna()
            bad = int((both[b].dt.normalize() < both[a].dt.normalize()).sum())
            if 0 < bad < .2 * len(both):       # more than that means the pair was guessed wrongly
                add("date order", [a, b], bad, f"{b}: {bad} date(s) come before {a} in the same row. Are they errors?")
    return out


def blank_values(s, rules):
    """Sets values the user called wrong to missing. Rules: exact values, <0 or >100, joined by ';'."""
    mask = pd.Series(False, index=s.index)
    for r in [x.strip() for x in rules.split(";") if x.strip()]:
        if pd.api.types.is_datetime64_any_dtype(s):
            mask |= s.dt.normalize() == pd.Timestamp(r.lstrip("<>"))if r[0] not in "<>" else (s < pd.Timestamp(r[1:]) if r[0] == "<" else s > pd.Timestamp(r[1:]))
        elif pd.api.types.is_numeric_dtype(s):
            x = float(r.lstrip("<>"))
            mask |= s < x if r[0] == "<" else s > x if r[0] == ">" else s == x
        else:
            mask |= s.eq(r).fillna(False).astype(bool)
    mask = mask.fillna(False).astype(bool)
    return s.where(~mask), int(mask.sum())


def load_typed(src, cleaning=None):
    """Load one table from its source description and apply typing + user overrides."""
    cleaning = cleaning or {}
    tables = load_tables(src["path"], src.get("encoding"), src.get("table"))
    df, notes = tables[0][1], tables[0][2]
    types, meta = cleaning.get("types", {}), df.attrs.pop("spss", None)
    cols, infos = {}, {}
    for c in df.columns:
        if meta:
            v = meta["variables"][c]
            level = "scale" if types.get(c) == "number" else cleaning.get("levels", {}).get(c, v["level"])
            col, kind, extra = spss.readable(df[c], v, level)
            cols[c], infos[c] = type_column(col, c, types.get(c) or kind, cleaning.get("dayfirst"))
            infos[c].update(extra)
        else:
            cols[c], infos[c] = type_column(df[c], c, types.get(c), cleaning.get("dayfirst"))
        if c in cleaning.get("blank", {}):
            cols[c], infos[c]["blanked"] = blank_values(cols[c], cleaning["blank"][c])
    if meta:
        src["spss"] = meta
        w = [c for c, v in meta["variables"].items() if set(tokens(c)) & {"wt", "wgt", "weighting", "weightvar"} or
             re.search(r"weighting|(sampl\w*|survey|design|post.?strat\w*) weight", v["label"], re.I)]
        if w:
            notes = notes + [f"{w[0]} looks like a survey weight. All results here are unweighted."]
    return pd.DataFrame(cols, index=df.index), infos, notes


def infer_table(raw):
    """Types and profiles a table that is already in memory. Returns (typed table, profile)."""
    typed = {c: type_column(raw[c], c) for c in raw.columns}
    df, infos = pd.DataFrame({c: x[0] for c, x in typed.items()}, index=raw.index), {c: x[1] for c, x in typed.items()}
    return df, profile_table(df, infos, [], {})


def profile_table(df, infos, notes, src):
    n, cols, issues, questions = len(df), {}, [], []
    for c in df.columns:
        s, info = df[c], infos[c]
        role, hint = role_of(c, s, info, n), info.get("role")
        if hint and role not in ("empty", "constant") and not (hint == "measure" and role in ("id", "binary")):
            role = hint             # the SPSS measurement level, unless the column is clearly an ID or 0/1
        d = {"type": info["type"], "role": role, "missing": int(s.isna().sum()),
             "unique": int(s.nunique()), "unit": info.get("unit", "")}
        if role in ("measure", "binary"):
            d["agg"] = "mean" if "level" in info else agg_of(c, role, info)      # SPSS rows are usually cases, not amounts to add up
        for k in ("label", "level", "order", "user_missing"):
            if info.get(k):
                d[k] = info[k]
        if info.get("user_missing"):
            issues.append(f"{c}: {sum(info['user_missing'].values())} value(s) count as missing, as defined in SPSS: "
                          + ", ".join(f"{k}: {v}" for k, v in list(info["user_missing"].items())[:4]) + ".")
        if info.get("unlabelled"):
            questions.append(f"{c}: code(s) {', '.join(info['unlabelled'])} have no label in SPSS. Are they valid answers?")
        if info["type"] == "number":
            q = s.dropna()
            if len(q):
                d.update(min=q.min(), max=q.max(), mean=q.mean(), median=q.median())
            if role == "measure":
                b = outlier_bounds(q)
                if b:
                    k = int(((q < b[0]) | (q > b[1])).sum())
                    if k:
                        d["outliers"] = k
                        issues.append(f"{c}: {k} extreme outlier(s) outside {fmt(b[0])} to {fmt(b[1])}.")
                neg = int((q < 0).sum())
                if 0 < neg < 0.05 * len(q):
                    issues.append(f"{c}: {neg} negative value(s) in a mostly positive column.")
        elif info["type"] == "date":
            d.update(min=s.min(), max=s.max())
            future = int((s > pd.Timestamp.now() + pd.Timedelta(days=1)).sum())
            if 0 < future < 0.05 * n:
                issues.append(f"{c}: {future} date(s) lie in the future.")
            if info.get("date_order") == "ambiguous":
                questions.append(f"{c}: every date could be day/month or month/day; read as month/day. Is that right?")
            if info.get("date_order") == "mixed":
                issues.append(f"{c}: day-first and month-first dates are mixed; some may be misread.")
        else:
            d["top"] = [[str(k), int(v)] for k, v in s.value_counts().head(5).items()]
        if role == "category" and info["type"] == "text" and not info.get("labelled"):
            var = spelling_groups(s)
            if var:
                d["case_variants"] = len(var)
                issues.append(f"{c}: {len(var)} upper/lower-case variant(s), e.g. "
                              + ", ".join(f"{a!r} = {b!r}" for a, b in list(var.items())[:3]) + ".")
            near = near_duplicates(s)
            if near:
                d["near_duplicates"] = near
                questions.append(f"{c}: possible typos, not merged unless you agree: "
                                 + ", ".join(f"{x['likely_typo']!r} -> {x['of']!r}" for x in near[:4]) + ".")
        for key, label in (("unparsed", "value(s) did not fit the column type and count as missing"),
                           ("whitespace_fixed", "value(s) had stray spaces"),
                           ("missing_tokens", "placeholder(s) such as N/A count as missing")):
            if info.get(key):
                d[key] = info[key]
                eg = f" (e.g. {', '.join(map(repr, info['unparsed_examples'][:3]))})" if key == "unparsed" else ""
                issues.append(f"{c}: {info[key]} {label}{eg}.")
        if d["missing"] > 0.05 * n:
            issues.append(f"{c}: {pct(d['missing'] / n)} missing.")
        cols[c] = d
    dup = int(df.duplicated().sum()) if n else 0
    if dup:
        issues.append(f"{dup} exact duplicate row(s).")
    ids = [c for c, d in cols.items() if d["role"] == "id"]
    for c in ids:
        extra = int(df[c].dropna().duplicated().sum())
        if 0 < extra - dup and extra < 0.05 * n:
            issues.append(f"{c}: looks like a unique key, but {extra - dup} value(s) repeat with different data.")
    for c in ids:
        vc = df[c].value_counts()
        if n >= 100 and len(vc) > 20 and vc.iloc[0] > .2 * n:
            questions.append(f"{c}: {lab(vc.index[0])} alone holds {pct(vc.iloc[0] / n)} of rows. Is it a real one, or a placeholder such as walk-in or unknown?")
    odd = impossible_values(df, cols)
    questions += [x["text"] for x in odd]
    roles = lambda *r: [c for c, d in cols.items() if d["role"] in r]
    p = {"source": src, "rows": n, "columns": cols, "duplicates": dup, "notes": notes, "issues": issues,
         "questions": questions, "suspicious": odd, "ids": ids, "times": roles("time"), "measures": roles("measure"),
         "binaries": roles("binary"), "texts": roles("text"),
         "dimensions": [c for c in roles("category", "binary") if 2 <= cols[c]["unique"] <= 50],
         "entities": [c for c in roles("category", "id") if cols[c]["unique"] > 20
                      and n / max(cols[c]["unique"], 1) >= 1.3]}
    p["target"] = guess_target(p)
    p["time"] = min(p["times"], key=lambda c: cols[c]["missing"]) if p["times"] else None
    p["complexity"] = complexity(p)
    return p


def guess_target(p):
    cands = p["measures"] + p["binaries"]
    for w in TARGET_WORDS:
        hit = [c for c in cands if w in tokens(c)]
        if hit:
            return min(hit, key=lambda c: len(tokens(c)))
    return p["measures"][0] if p["measures"] else (p["binaries"][0] if p["binaries"] else None)


def complexity(p):
    score = (p["rows"] > 10_000) + (p["rows"] > 200_000) + (len(p["columns"]) > 15) + (len(p["columns"]) > 40) \
        + (len(p["issues"]) > 5) + bool(p["texts"]) + (len(p["times"]) > 1)
    return "high" if score >= 4 else "medium" if score >= 2 else "low"

# --------------------------------------------------------------------- time

SEASON = {"D": 7, "W": 52, "M": 12, "Q": 4, "Y": 1}
FREQ_NAME = {"D": "day", "W": "week", "M": "month", "Q": "quarter", "Y": "year"}


def native_gap(t):
    d = np.sort(t.dropna().dt.normalize().unique())
    return float(np.median(np.diff(d) / np.timedelta64(1, "D"))) if len(d) > 1 else 0.0


def pick_freq(t):
    """Coarsest period that still gives at least 12 mostly filled points."""
    t, gap = t.dropna(), native_gap(t)
    if not gap:
        return None
    opts = ["Y"] if gap >= 300 else ["Q"] if gap >= 80 else ["M"] if gap >= 27 else ["M", "W"] if gap >= 6 else ["M", "W", "D"]
    best = None
    for f in opts:
        p = t.dt.to_period(f)
        span = p.max().ordinal - p.min().ordinal + 1
        filled = p.nunique() / span
        if filled >= 0.8:
            if span >= 12:
                return f
            if best is None or span > best[1]:
                best = (f, span)
    return best[0] if best else opts[0]


def period_table(df, time, value, agg, freq):
    """Aggregate by period, leaving out partially covered first/last periods.
    Returns (series, info); info reports what was excluded so totals reconcile."""
    d = df[[time, value]].dropna(subset=[time])
    t, gap = d[time], native_gap(d[time])
    per = t.dt.to_period(freq)
    v = d[value].astype(float)
    g = v.groupby(per)
    s = g.sum(min_count=1) if agg == "sum" else g.mean()
    info = {"freq": freq, "excluded_partial": [], "filled_gaps": 0, "excluded_value": 0.0}
    if len(s) == 0:
        return s, info
    full = pd.period_range(s.index.min(), s.index.max(), freq=s.index.freq)
    s = s.reindex(full)
    empty = s.isna() & g.size().reindex(full).notna()          # there are rows, but every value is missing
    info["missed"] = [str(x) for x in full[empty]]
    if empty.any():                                            # zero or a guess would be wrong: keep the longest run without such a period
        run = empty.cumsum()[~empty]
        best = run.value_counts().loc[lambda c: c == c.max()].index.max() if len(run) else None
        keep = run.index[run == best]
        info["excluded_value"] = float(s.drop(keep).sum())
        s, full = s[keep], keep
        if len(s) == 0:
            return s, info
    info["filled_gaps"] = int(s.isna().sum())
    s = s.fillna(0.0) if agg == "sum" else s.interpolate().ffill().bfill()
    width = {"D": 1, "W": 7, "M": 30, "Q": 91, "Y": 365}[freq]
    if gap < 0.5 * width and len(s) > 3:
        slack = pd.Timedelta(days=max(1.0, 1.5 * gap))
        drop = []
        if t.min().normalize() - s.index[0].start_time > slack:
            drop.append(s.index[0])
        if s.index[-1].end_time.normalize() - t.max().normalize() > slack:
            drop.append(s.index[-1])
        info["excluded_partial"] = [str(x) for x in drop]
        info["excluded_value"] += float(s[drop].sum()) if drop else 0.0
        s = s.drop(drop)
    return s, info

# ------------------------------------------------------- relations to target

def mechanical_columns(df, target, measures, sample=5000):
    """Columns that are arithmetic parts of the target (price x quantity = revenue).
    They 'explain' the target by definition, so treating them as drivers is misleading."""
    out = {}
    cols = [c for c in measures if c != target]
    d = df[[target] + cols].astype(float)
    if len(d) > sample:
        d = d.sample(sample, random_state=0)
    for c in cols:
        x = d[[target, c]].dropna()
        if len(x) > 10 and x[c].std() > 0 and x[target].std() > 0 and abs(x[target].corr(x[c])) > 0.985:
            out[c] = f"moves almost one-for-one with {target}"
    def close(a, b):
        ok = a.notna() & b.notna()
        if ok.sum() < 10:
            return False
        scale = b[ok].abs().median() or 1
        return bool((((a[ok] - b[ok]).abs() <= 0.005 * scale + 0.005 * b[ok].abs()).mean()) > 0.95)
    limited = cols[:15]
    for i, a in enumerate(limited):
        for b in limited[i + 1:]:
            for label, val in ((f"{a} x {b}", d[a] * d[b]), (f"{a} + {b}", d[a] + d[b]),
                               (f"{a} - {b}", d[a] - d[b]), (f"{b} - {a}", d[b] - d[a])):
                if close(val, d[target]):
                    out.setdefault(a, f"part of the formula {target} = {label}")
                    out.setdefault(b, f"part of the formula {target} = {label}")
            for c1, c2 in ((a, b), (b, a)):      # three-way: a * b * (1 - discount)
                for r in limited:
                    if r in (a, b) or c1 > c2 or d[r].max() > 100 or d[r].min() < 0:
                        continue
                    k = d[r] / 100 if d[r].max() > 1 else d[r]
                    if close(d[c1] * d[c2] * (1 - k), d[target]):
                        for c in (a, b, r):
                            out.setdefault(c, f"part of the formula {target} = {a} x {b} x (1 - {r})")
    return out

# ------------------------------------------------------------------ context

class Context:
    """What an agent's run(ctx) receives. Agents only add findings, tables, charts and
    caveats; they never write files or change the data (the cleaner is the exception)."""

    def __init__(self, agent, run_dir, ds, cfg, profile, results):
        self.agent, self.run_dir, self.ds = agent, Path(run_dir), ds
        self.cfg, self.profile, self.results = cfg, profile, results
        self.dir = self.run_dir / ds
        self.depth = cfg.get("depth", "standard")
        self.target, self.time = cfg.get("target"), cfg.get("time")
        self.out = {"agent": agent, "findings": [], "tables": [], "charts": [], "caveats": [], "data": {}}
        self._df = None

    @property
    def df(self):
        if self._df is None:
            self._df = pd.read_pickle(self.dir / "clean.pkl")
        return self._df

    @property
    def cols(self):
        return self.profile["columns"]

    @property
    def dims(self):
        return [c for c in self.cfg.get("dimensions", []) if c in self.df.columns]

    @property
    def measures(self):
        ex = set(self.cfg.get("exclude", []))
        return [c for c in self.profile["measures"] if c in self.df.columns and c not in ex]

    def agg(self, col):
        return self.cfg.get("agg", {}).get(col) or self.cols.get(col, {}).get("agg", "sum")

    def unit(self, col):
        return self.cols.get(col, {}).get("unit", "")

    def title(self, col):
        """Column name with its SPSS label, for tables and chart titles."""
        t = self.cols.get(col, {}).get("label")
        return f"{col} ({t if len(t) <= 60 else t[:59] + '…'})" if t and t != col else col

    def order(self, col):
        """Answer order defined in the file (SPSS codes), or None."""
        return self.cols.get(col, {}).get("order")

    def num(self, col):
        return self.df[col].astype(float)

    def finding(self, statement, evidence, strength="high", caveat=None, stage=None):
        fid = f"{self.agent}.{len(self.out['findings']) + 1}"
        self.out["findings"].append({"id": fid, "statement": statement, "evidence": evidence,
                                     "strength": strength, "caveat": caveat, "stage": stage})
        return fid

    def table(self, title, columns, rows):
        self.out["tables"].append({"title": title, "columns": columns, "rows": rows})

    def chart(self, type, title, subtitle="", **data):
        cid = f"{self.agent}-c{len(self.out['charts']) + 1}"
        self.out["charts"].append({"id": cid, "type": type, "title": title, "subtitle": subtitle, **data})
        return cid

    def caveat(self, text):
        if text not in self.out["caveats"]:
            self.out["caveats"].append(text)


def unmet(needs):
    """The needs that are not met, as one reason a reader can act on. needs = [(met?, what is wrong), ...]"""
    return "; ".join(text for ok, text in needs if not ok)


def modes(s):
    """The most frequent value(s). Nothing is reported when no value repeats; at most three tied values are listed."""
    c = s.dropna().value_counts()
    if c.empty or c.iloc[0] < 2:
        return {"values": [], "count": int(c.iloc[0]) if len(c) else 0, "tied": 0}
    top = sorted(c.index[c == c.iloc[0]])
    return {"values": top[:3], "count": int(c.iloc[0]), "tied": len(top)}


MISSED = "Missed"         # shown for an empty source value; saved data keeps the real empty value


def with_missed(s):
    """Readable categories of a column. Empty values become Missed; a real value that says so stays distinguishable."""
    t = s.map(lab, na_action="ignore").astype(object)
    same = t.map(lambda v: str(v).strip().casefold() == MISSED.casefold(), na_action="ignore").eq(True)
    return t.mask(same, f"{MISSED} (status in data)").where(t.notna(), MISSED)


def lab(v):
    """Readable label for a category value (2024.0 -> '2024')."""
    if isinstance(v, (float, np.floating)) and float(v).is_integer():
        return str(int(v))
    if isinstance(v, (bool, np.bool_)):
        return "Yes" if v else "No"
    return str(v)
