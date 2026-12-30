"""Compares groups or periods inside one CRM, only when the user asks for it."""
import pandas as pd

from crm.kpis import calculate
from crm.schema import SECTIONS
from crm.scope import ATTRS, ENOUGH, known, subset

BY = {"employee": "owner", "source": "source", "product": "product", "plan": "plan", "type": "customer_type"}
# only figures that mean the same for every group
SHOW = ["total_leads", "lead_conversion", "qualification_rate", "total_opportunities", "won", "win_rate", "average_deal", "expected_revenue", "total_customers", "completed", "overdue", "follow_up_rate",
        "total_quotations", "acceptance_rate", "total_sales", "actual_revenue", "average_sale"]
FROM = {"product": ("quotations", "sales"), "plan": ("customers", "sales", "subscriptions", "support")}


def periods(M, by):
    """Two periods of equal length: the last complete month and the one before, or this year so far and the same days last year."""
    if by == "month":
        p = (M.date + pd.Timedelta(days=1)).to_period("M") - 1
        return [(str(p - 1), (p - 1).start_time, (p - 1).end_time.normalize()), (str(p), p.start_time, p.end_time.normalize())]
    a, b = pd.Timestamp(M.date.year, 1, 1), M.date
    back = pd.DateOffset(years=1)
    return [(f"{a.year - 1} to {(b - back).strftime('%m-%d')}", a - back, b - back), (f"{a.year} to {b.strftime('%m-%d')}", a, b)]


def compare(M, attrs, text):
    """text: 'employee', 'source=Web,Fair', 'month' or 'year'. Returns {by, groups, rows, notes}."""
    by, _, names = text.partition("=")
    by, notes = by.strip().lower(), []
    if by in ("month", "year"):
        parts = {n: subset(M, attrs, start=a, end=b) for n, a, b in periods(M, by)}
        title, secs = f"This {by} vs last {by}", tuple(M.frames)
        notes.append("Each section is counted by its own main date, such as the order date of sales. Newer leads and deals have had less time to convert or close.")
    elif by in BY:
        a = BY[by]
        title, secs = ATTRS[a][0], FROM.get(by, tuple(M.frames))
        have = pd.Series([v for s in secs if s in attrs and a in attrs[s] for vs in attrs[s][a] for v in vs], dtype=object).value_counts()
        want = [x.strip() for x in names.split(",") if x.strip()] or list(have.index[:6])
        lost = [x for x in want if x not in have.index]
        if lost:
            raise ValueError(f"no {title.lower()} called {', '.join(lost)}; choose from {', '.join(map(str, have.index[:20]))}")
        if len(want) < 2:
            raise ValueError(f"at least two values are needed to compare by {by}")
        if not names and len(have) > 6:
            notes.append(f"The 6 largest of {len(have)} groups are shown.")
        parts = {n: subset(M, attrs, {a: [n]}) for n in want}
        secs = tuple(s for s in secs if s in attrs and a in attrs[s])
        notes.append("A record linked to several groups counts in each of them.")
    else:
        raise ValueError(f"cannot compare by {by!r}; choose from {', '.join([*BY, 'month', 'year'])}")
    got = {n: {(k["id"], k["currency"]): k for k in calculate(m)[0]} for n, m in parts.items()}
    rows, unfair = [], {}
    for i in SHOW:
        for key in sorted({k for g in got.values() for k in g if k[0] == i}, key=lambda k: str(k[1])):
            cells = [g.get(key) for g in got.values()]
            if all(c is None or c["value"] is None for c in cells) or not next(c for c in cells if c)["section"] in secs:
                continue
            one = next(c for c in cells if c)
            if by in BY and any(c and c["unit"] == "%" for c in cells) and (share := known(attrs, one["section"], BY[by])) < ENOUGH:
                unfair[one["name"]] = (share, one["section"])
                continue
            v = [None if c is None else c["value"] for c in cells]
            d = v[-1] - v[0] if len(v) == 2 and None not in v else None
            rows.append({"id": i, "name": one["name"], "section": one["section"], "currency": key[1], "unit": next((c["unit"] for c in cells if c and c["value"] is not None), ""), "values": v,
                         "records": [0 if c is None else len(c["records"]) for c in cells], "few": [bool(c and c["note"].startswith("Based on few")) for c in cells],
                         "difference": d, "relative": 100 * d / abs(v[0]) if d is not None and v[0] and one["unit"] != "%" else None})
    if any(x for r in rows for x in r["few"]):
        notes.append("Rates marked * rest on fewer than 30 records, so differences between them may be chance.")
    for n, (share, s) in unfair.items():
        notes.append(f"{n} is not compared: the {title.lower()} is known for only {100 * share:.0f}% of {SECTIONS[s]['title'].lower()}, so the rates would mislead.")
    if not rows:
        raise ValueError(f"nothing can be compared by {by} in {', '.join(SECTIONS[s]['title'].lower() for s in M.frames)}")
    return {"by": by, "title": title, "groups": list(parts), "rows": rows, "notes": notes}
