"""Ranks single records by a measure. Category rankings are made in the page, because they follow its filters."""
import pandas as pd

from pacore import with_missed

MIN_ROWS, SHOWN = 20, 10


def records(df, rows, measures, dims, ids=()):
    """The highest and lowest records per measure, on all rows. rows = the position of each record in the source
    (1 is the first row below the header). ids = extra columns that name a record; leave empty to keep them private."""
    out = []
    show = {d: with_missed(df[d]).astype(str) for d in [*dims, *ids]}
    for m in measures:
        s = df[m["col"]].astype(float).dropna()
        base = {"measure": m["name"], "unit": m["unit"], "rows": len(s), "missing": int(len(df) - len(s))}
        if len(s) < MIN_ROWS:
            out.append({**base, "why": f"Only {len(s)} rows have a value for {m['name']}; at least {MIN_ROWS} are needed for a ranking."})
            continue
        if s.nunique() < 3:
            out.append({**base, "why": f"{m['name']} has only {s.nunique()} different value(s), so records cannot be ranked by it."})
            continue
        mean = float(s.mean())
        def side(ascending):
            place = s.rank(method="min", ascending=ascending).astype(int)
            order = s.sort_values(ascending=ascending, kind="stable").index
            last = s[order[min(SHOWN, len(order)) - 1]]
            pick = order[:SHOWN]
            return {"items": [[int(place[i]), int(rows[i]), float(s[i]), float(s[i]) - mean, [show[d][i] for d in dims], [show[d][i] for d in ids]] for i in pick],
                    "tied_more": int((s == last).sum() - sum(s[i] == last for i in pick))}
        out.append({**base, "average": mean, "top": side(False), "bottom": side(True)})
    return out


def positions(path, n):
    """Source position of every cleaned row, or its place in the cleaned data for runs made before this was saved."""
    kept = list(pd.read_pickle(path)) if path.exists() else range(n)
    return [int(i) + 1 for i in kept]
