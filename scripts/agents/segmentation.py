from pacore import *
from scipy.spatial.distance import cdist

META = {"id": "segmentation", "title": "Segmentation Agent", "tier": "specialized", "stage": "descriptive", "after": ["cleaner"],
        "does": "Looks for natural groups of similar rows, and says so when there are none."}


def applies(p, cfg):
    enough = len(p["measures"]) >= 3 and p["rows"] >= 100
    ok = enough and (cfg["depth"] == "deep" or "segmentation" in cfg["goals"])
    return ok, "Several numeric columns to group by" if ok else "Runs on deep analysis or on request, with 3+ measures and 100+ rows"


def kmeans(X, k, rng, tries=6):
    best = None
    for _ in range(tries):
        C = X[[rng.integers(len(X))]]
        while len(C) < k:
            d = cdist(X, C, "sqeuclidean").min(1)
            C = np.vstack([C, X[rng.choice(len(X), p=d / d.sum() if d.sum() > 0 else None)]])
        for _ in range(50):
            L = cdist(X, C, "sqeuclidean").argmin(1)
            N = np.array([X[L == j].mean(0) if (L == j).any() else C[j] for j in range(k)])
            if np.allclose(N, C):
                break
            C = N
        D = cdist(X, C, "sqeuclidean")
        if best is None or D.min(1).sum() < best[0]:
            best = (D.min(1).sum(), D.argmin(1), C)
    return best[1], best[2]


def silhouette(X, L):
    D, ks, out = cdist(X, X), np.unique(L), []
    for i in range(len(X)):
        same = L == L[i]
        if same.sum() < 2:
            out.append(0)
            continue
        a = D[i, same].sum() / (same.sum() - 1)
        b = min(D[i, L == k].mean() for k in ks if k != L[i])
        out.append((b - a) / max(a, b, 1e-12))
    return float(np.mean(out))


def run(ctx):
    ms = [c for c in ctx.measures if ctx.df[c].isna().mean() < .3][:8]
    d = ctx.df[ms].astype(float).dropna()
    if len(ms) < 3 or len(d) < 100:
        return ctx.caveat("Not enough complete numeric rows to look for groups.")
    Z = d.copy()
    for c in ms:
        if Z[c].min() >= 0 and Z[c].skew() > 1:
            Z[c] = np.log1p(Z[c])
    Z = ((Z - Z.mean()) / Z.std().replace(0, 1)).clip(-4, 4).to_numpy()
    rng = np.random.default_rng(0)
    F = Z[rng.choice(len(Z), min(len(Z), 20_000), replace=False)]
    S = F[:1200]
    scores = {}
    for k in range(2, 7):
        _, C = kmeans(F, k, rng)
        L = cdist(S, C).argmin(1)
        scores[k] = (silhouette(S, L) if len(np.unique(L)) > 1 else 0, C)
    k = max(scores, key=lambda k: scores[k][0])
    sil, C = scores[k]
    ctx.out["data"] = {"silhouette": {a: b[0] for a, b in scores.items()}}
    if sil < .35:
        ctx.finding(f"Rows do not fall into clear natural groups (best separation score {sil:.2f}; 0.35 or more is needed).",
                    {"score": sil, "groups_tried": 6}, "medium", stage="descriptive")
        return
    L = cdist(Z, C).argmin(1)
    names, prof, size = [], [], np.bincount(L, minlength=k)
    for j in range(k):
        z = Z[L == j].mean(0)
        top = np.argsort(-np.abs(z))[:2]
        names.append("Group %d: %s" % (j + 1, ", ".join(("high " if z[i] > 0 else "low ") + ms[i] for i in top)))
        prof.append(d[L == j].median())
    ctx.finding(f"Rows fall into {k} natural groups (separation {sil:.2f}). The largest is {names[size.argmax()]} with {pct(size.max() / len(L))} of rows.",
                {"groups": k, "score": sil, "sizes": dict(zip(names, size))}, "low" if k == 6 else "high" if sil >= .5 else "medium",
                "Groups describe similarity; names are shorthand for their typical values."
                + (" Six is the most groups tried, so this may only slice up columns with few distinct values." if k == 6 else ""), "descriptive")
    ctx.table("Groups found (typical values)", ["Group", "Rows"] + ms, [[names[j], int(size[j])] + [fmt(v) for v in prof[j]] for j in range(k)])
