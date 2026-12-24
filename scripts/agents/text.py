from pacore import *
from scipy import stats

META = {"id": "text", "title": "Text Analysis Agent", "tier": "specialized", "stage": "descriptive", "after": ["cleaner"],
        "does": "Recurring words and phrases in free text, and their link to the target."}
STOP = set("""a an the and or but if so of to in on at for from by with as is are was were be been it its this that these those i we you he she they my our
your their me us them not no do does did have has had will would can could should very just too also than then there here when which who what how far all any some more most
من في على الى إلى عن مع هذا هذه ذلك التي الذي كان كانت لا ما لم لن أن ان و او أو هو هي""".split())


def applies(p, cfg):
    ok = bool(p["texts"])
    return ok, f"{', '.join(p['texts'][:3])} contain free text" if ok else "No free-text column"


def run(ctx):
    y = ctx.num(ctx.target) if ctx.target else None
    for c in ctx.profile["texts"][:3]:
        s = ctx.df[c].dropna().astype(str)
        if len(s) > 20_000:
            s = s.sample(20_000, random_state=0)
        docs = []
        for v in s:
            w = re.findall(r"[^\W\d_]{2,}", v.lower())
            docs.append({x for x in w if x not in STOP and len(x) > 2} |
                        {f"{a} {b}" for a, b in zip(w, w[1:]) if a not in STOP and b not in STOP})
        df = Counter(x for d in docs for x in d)
        top = []
        for w, k in df.most_common(80):
            if k >= 3 and not any(w in o.split() and df[o] >= .8 * k for o, _ in top):
                top.append((w, k))
        top = top[:15]
        if not top:
            continue
        ctx.finding(f"In {c}, the most frequent terms are {', '.join(f'{w!r} ({pct(k / len(s), 0)})' for w, k in top[:4])} of {len(s):,} entries.",
                    {"entries": len(s), "terms": {w: k / len(s) for w, k in top}}, "medium",
                    "Counts words only; read examples before drawing meaning from them.", "descriptive")
        ctx.chart("bar", f"Most frequent terms in {c}", "Share of entries mentioning each", labels=[w for w, _ in top],
                  values=[100 * k / len(s) for _, k in top], unit="%")
        if y is not None:
            yy, rows = y.reindex(s.index).to_numpy(), []
            for w, k in top:
                has = np.array([w in d for d in docs])
                a, b = yy[has & np.isfinite(yy)], yy[~has & np.isfinite(yy)]
                if len(a) >= 15 and len(b) >= 15 and np.std(yy[np.isfinite(yy)]) > 0:
                    rows.append((w, a.mean(), b.mean(), stats.mannwhitneyu(a, b).pvalue, len(a)))
            for r, q in sorted(zip(rows, bh_adjust([r[3] for r in rows])), key=lambda x: x[1])[:2]:
                if q < .05:
                    ctx.finding(f"Entries mentioning {r[0]!r} average {fmt(r[1])} on {ctx.target}, against {fmt(r[2])} for the rest.",
                                {"term": r[0], "with": r[1], "without": r[2], "entries": r[4], "adjusted_p": q}, "medium",
                                "Association only.", "diagnostic")
        ctx.out["data"].setdefault("samples", {})[c] = s.sample(min(25, len(s)), random_state=1).str.slice(0, 300).tolist()
