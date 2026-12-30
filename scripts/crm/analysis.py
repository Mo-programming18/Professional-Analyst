"""The four analyses of linked CRM records: what changed, where and why, what may come, what to do. Returns data; draws nothing."""
import re

import numpy as np
import pandas as pd
from scipy import stats

from agents.forecaster import project
from pacore import FREQ_NAME, MISSED, SEASON, with_missed
from crm.kpis import Stop, converted
from crm.schema import SECTIONS
from crm.scope import ATTRS, ENOUGH, main_date

LEAST, ALPHA, SOON = 10, .05, 30      # records per group in a test, error rate after correction, days ahead for "soon"
METRICS = [("new_leads", "New leads", "leads", "created", None), ("new_customers", "New customers", "customers", "since", None), ("activities_done", "Completed activities", "activities", "done", "completed"),
           ("quotations", "Quotations", "quotations", "created", None), ("sales", "Confirmed sales", "sales", "created", "confirmed"), ("revenue", "Actual revenue", "sales", "created", "confirmed"),
           ("support", "Support requests", "support", "created", None)]
RATES = [("win_rate", "Win rate", "opportunities", ["source", "owner", "type", "customer_type"]), ("lead_conversion", "Lead conversion rate", "leads", ["source", "owner", "type", "industry", "rating"]),
         ("acceptance_rate", "Quotation acceptance rate", "quotations", ["owner", "customer_type", "product"]), ("follow_up_rate", "Follow-up completion rate", "activities", ["owner", "type", "priority"])]


def last_end(M, freq):
    """Last period that is certainly complete. An old export ends at its newest record, not at today's date."""
    day = pd.Timedelta(days=1)
    seen = [f.loc[f[c] <= M.date + day, c].max() for s, f in M.all.items() if (c := main_date(s, f))]
    newest = max((d for d in seen if pd.notna(d)), default=M.date)
    end = (M.date + day).to_period(freq) - 1
    if (M.date - newest).days > 30:
        p = newest.to_period(freq)
        end = min(end, p if (p.end_time - newest).days <= 3 else p - 1)
    return end


def series(M):
    """Complete periods only. A period without records is a real 0; one whose amounts are all missing is None."""
    starts = [f[c].min() for s, f in M.frames.items() if (c := main_date(s, f)) and f[c].notna().any()]
    if not starts:
        return []
    freq = "M" if (M.date - min(starts)).days >= 120 else "W"
    out, end = [], last_end(M, freq)
    for id, name, sec, field, status in METRICS:
        f = M.frames.get(sec)
        if f is None or field not in f or (status and "status" not in f):
            continue
        f = f[f["status"].eq(status)] if status else f
        d = f[field].dropna()
        if d.empty:
            continue
        first = d.min().to_period(freq)
        first += int(d.min() - first.start_time > pd.Timedelta(days=7 if freq == "M" else 1))
        idx = pd.period_range(first, end, freq=freq)
        if len(idx) < 2:
            continue
        p = f[field].dt.to_period(freq)
        n = p.value_counts().reindex(idx, fill_value=0)
        base = {"section": sec, "field": field, "freq": freq, "periods": [str(i) for i in idx], "undated": int(f[field].isna().sum())}
        if id != "revenue":
            out.append({**base, "id": id, "name": name, "currency": None, "values": [int(x) for x in n], "left": 0})
            continue
        if "amount" not in f:
            continue
        for cur in sorted(f["amount_cur"].dropna().unique()):
            ok = f["amount_cur"].eq(cur) & f["amount"].notna()
            bad = p[f["amount"].isna() | f["amount_cur"].isna()].value_counts().reindex(idx, fill_value=0)
            v, have = f["amount"][ok].groupby(p[ok]).sum().reindex(idx), p[ok].value_counts().reindex(idx, fill_value=0)
            out.append({**base, "id": f"revenue:{cur}", "name": f"{name} ({cur})", "currency": cur, "left": int(bad.sum()),
                        "values": [None if not h and b else float(x) if h else 0.0 for x, h, b in zip(v, have, bad)]})
    return out


def members(M, s, period):
    """Records behind one point of a series."""
    f = M.frames[s["section"]]
    status = next(m[4] for m in METRICS if m[0] == s["id"].split(":")[0])
    hit = f[s["field"]].dt.to_period(s["freq"]).astype(str).eq(period)
    if status:
        hit &= f["status"].eq(status)
    if s["currency"]:
        hit &= f["amount_cur"].eq(s["currency"]) & f["amount"].notna()
    return f[hit]


def trends(M, S):
    """Last change, the same period a year ago, a lasting trend and an unusual last value."""
    out = []
    for s in S:
        v, word = s["values"], FREQ_NAME[s["freq"]]
        a, b = v[-2], v[-1]
        x = {"metric": s["id"], "name": s["name"], "section": s["section"], "currency": s["currency"], "word": word, "period": s["periods"][-1], "before": s["periods"][-2], "now": b, "was": a, "n": len(v)}
        if a is None or b is None:
            out.append({**x, "change": None})
            continue
        x.update(change=b - a, relative=(b - a) / a if a else None)
        past = np.diff([y for y in v[:-1] if y is not None])
        base = v[-13:-1]
        if s["currency"] is None and len(base) >= 6 and sum(base):      # a count against up to 12 earlier ones: beyond chance, and beyond their usual spread
            mid, sure = np.mean(base), stats.binomtest(int(b), int(b + sum(base)), 1 / (len(base) + 1)).pvalue < ALPHA
            x["clear"] = bool(sure and abs(b - mid) > 2 * np.std(base, ddof=1) and (b > mid) == (b > a))
        elif s["currency"] is None:
            x["clear"] = bool(a + b and stats.binomtest(int(b), int(a + b), .5).pvalue < ALPHA)
        elif len(past) >= 5 and past.std() > 0:
            x["clear"] = bool(abs(b - a) > 2 * past.std(ddof=1))
        else:
            x["clear"] = None
        year = {"M": 12, "W": 52}[s["freq"]]
        if len(v) > year and v[-1 - year]:
            x["year_ago"], x["year_change"] = v[-1 - year], (b - v[-1 - year]) / v[-1 - year]
        full = [(i, y) for i, y in enumerate(v) if y is not None]
        if len(full) >= 8 and len({y for _, y in full}) > 2:
            t = stats.kendalltau(*zip(*full))
            if t.pvalue < ALPHA:
                x["trend"], x["tau"], x["p"] = "rising" if t.statistic > 0 else "falling", float(t.statistic), float(t.pvalue)
        old = np.array([y for y in v[:-1] if y is not None], dtype=float)
        if len(old) >= 6:
            mid = float(np.median(old))
            mad = 1.4826 * float(np.median(np.abs(old - mid)))
            if mad > 0 and abs(b - mid) > 3.5 * mad:
                x["unusual"], x["usual"] = "high" if b > mid else "low", mid
        x["ids"] = members(M, s, x["period"])["_key"].tolist()
        out.append(x)
    return out


def values_of(M, attrs, sec, a):
    """One group per record for an attribute or a plain field, or None when it is absent or a record has several."""
    f = M.frames[sec]
    if a in attrs[sec]:
        v = attrs[sec][a]
        return None if any(len(x) > 1 for x in v) else pd.Series([x[0] for x in v], index=f.index, dtype=object)
    return with_missed(f[a]) if a in f and a not in ATTRS else None


def parts(M, attrs, S, T):
    """Splits the last change of each series into the groups it came from. The parts add up exactly."""
    out = []
    for s, t in zip(S, T):
        if not t.get("change"):
            continue
        best = []
        for a in ("source", "owner", "customer_type", "type", "product", "plan", "industry"):
            g = values_of(M, attrs, s["section"], a)
            if g is None or not 2 <= g.nunique() <= 60 or (a == "type" and "customer_type" in attrs[s["section"]] and s["section"] == "customers"):
                continue
            x, y = (members(M, s, t[k]) for k in ("before", "period"))
            size = lambda f: f["amount"].groupby(g[f.index]).sum() if s["currency"] else g[f.index].value_counts()
            d = size(y).sub(size(x), fill_value=0)
            if abs(d.sum() - t["change"]) > 1e-6 * max(1, abs(t["change"])) or len(d) < 2:
                continue
            same = d[np.sign(d) == np.sign(t["change"])]
            top = same.abs().idxmax()
            best.append({"by": a, "title": ATTRS[a][0] if a in ATTRS else a.capitalize(), "group": top, "part": float(d[top]), "share": float(d[top] / t["change"]),
                         "all": sorted(([str(k), float(z)] for k, z in d.items()), key=lambda z: -abs(z[1]))[:12], "ids": pd.concat([x, y])["_key"][lambda k: g[k.index].eq(top)].tolist()})
        best = [b for b in best if b["group"] != MISSED]
        if best:
            out.append({"metric": s["id"], "name": s["name"], "section": s["section"], "currency": s["currency"], "period": t["period"], "before": t["before"], "change": t["change"],
                        "splits": sorted(best, key=lambda b: -abs(b["part"]))[:3]})
    return out


def judged(M, id):
    """(records that count, which of them succeeded) for a rate, by the definition of its KPI."""
    if id == "lead_conversion":
        f, yes, unsure = converted(M)
        return f[~unsure], yes[~unsure]
    sec, good, base = {"win_rate": ("opportunities", "won", ["won", "lost"]), "acceptance_rate": ("quotations", "accepted", ["accepted", "rejected"]), "follow_up_rate": ("activities", "completed", None)}[id]
    f = M.need(sec, "status", *(["due"] if base is None else []))
    f = f[f["status"].isin(base)] if base else f[f["status"].notna() & ~f["status"].eq("cancelled") & (f["due"] <= M.date)]
    return f, f["status"].eq(good)


def gaps(M, attrs):
    """Groups whose rate differs from the others by more than chance. Every test counts towards the correction.
    Records whose group is Missed are left out: a customer type, for example, is often known only because the deal was won."""
    sets, total = [], 0
    for id, name, sec, by in RATES:
        if sec not in M.frames:
            continue
        try:
            f, yes = judged(M, id)
        except Stop:                            # the KPI table already says why this rate is not calculable
            continue
        for a in by:
            g = values_of(M, attrs, sec, a)
            if g is not None and g.eq(MISSED).mean() > 1 - ENOUGH:      # the unknown part is not a random part
                continue
            if g is None:
                continue
            g = g[f.index]
            g = g[g.ne(MISSED)]
            n = sum(c >= LEAST and len(g) - c >= LEAST for c in g.value_counts())
            if n:
                sets.append((id, name, sec, a, f, yes, g, len(f) - len(g)))
                total += n
    out = []
    for id, name, sec, a, f, yes, g, unknown in sets:
        while True:                             # take the group that stands out most, then look at the others without it
            best = None
            for v, n in g.value_counts().items():
                if n < LEAST or len(g) - n < LEAST:
                    continue
                me = g.eq(v)
                k, rest, m = int(yes[g.index][me].sum()), int(yes[g.index][~me].sum()), int(len(g) - n)
                p = float(stats.fisher_exact([[k, n - k], [rest, m - rest]]).pvalue)
                if best is None or (p, -abs(k / n - rest / m)) < (best["p"], -abs(best["value"] - best["rest"]) / 100):
                    best = {"rate": id, "name": name, "section": sec, "by": a, "title": ATTRS[a][0] if a in ATTRS else a.capitalize(), "group": v, "yes": k, "n": int(n), "value": 100 * k / n, "rest_yes": rest, "rest_n": m,
                            "rest": 100 * rest / m, "p": p, "adjusted": min(1, p * total), "unknown": unknown, "ids": f.loc[g.index[me], "_key"].tolist()}
            if not best or best["adjusted"] >= ALPHA:
                break
            out.append(best)
            g = g[g.ne(best["group"])]
    return sorted(out, key=lambda t: t["p"]), total


def reasons(M):
    f = M.frames.get("opportunities")
    if f is None or "reason" not in f or "status" not in f:
        return None
    lost = f[f["status"].eq("lost")]
    c = with_missed(lost["reason"]).value_counts()
    if not len(c.drop(MISSED, errors="ignore")):
        return None
    top = c.drop(MISSED, errors="ignore").index[0]
    return {"total": len(lost), "counts": [[str(k), int(n)] for k, n in c.items()], "top": top, "ids": lost["_key"][lost["reason"].map(str).eq(str(top))].tolist()}


def deal_size(M):
    f = M.frames.get("opportunities")
    out = []
    if f is not None and {"status", "amount"} <= set(f):
        for cur, g in f.groupby("amount_cur"):
            w, x = (g.loc[g["status"].eq(s), "amount"].dropna() for s in ("won", "lost"))
            if len(w) >= LEAST and len(x) >= LEAST:
                out.append({"currency": cur, "won": float(w.median()), "lost": float(x.median()), "n_won": len(w), "n_lost": len(x), "p": float(stats.mannwhitneyu(w, x).pvalue)})
    return out


def forecasts(S):
    """(projections, reasons why there is none). Only the unbroken stretch up to the last period is used."""
    out, why = [], []
    for s in S:
        if s["id"] in ("activities_done", "quotations", "support"):
            continue
        v = []
        for x in reversed(s["values"]):
            if x is None:
                break
            v.insert(0, float(x))
        word = FREQ_NAME[s["freq"]]
        if len(v) < 8:
            why.append(f"{s['name']}: no forecast, because only {len(v)} complete {word}(s) without a gap are available and at least 8 are needed.")
            continue
        if not any(v):
            continue
        h, m = max(1, min(3 if s["freq"] == "M" else 4, len(v) // 3)), SEASON[s["freq"]]
        r = project(np.array(v), h, m)
        if s["currency"] is None:                   # a count varies by chance alone, however steady the past looks
            wide = 1.28 * np.sqrt(np.maximum(r["f"], 1))
            r["lo"], r["hi"] = np.maximum(np.minimum(r["lo"], r["f"] - wide), 0), np.maximum(r["hi"], r["f"] + wide)
        last = pd.Period(s["periods"][-1], freq=s["freq"]) if s["freq"] == "M" else pd.Period(s["periods"][-1].split("/")[0], freq="W")
        out.append({"metric": s["id"], "name": s["name"], "section": s["section"], "currency": s["currency"], "word": word, "periods": [str(last + i + 1) for i in range(h)], "forecast": r["f"].tolist(), "low": r["lo"].tolist(),
                    "high": r["hi"].tolist(), "method": r["method"], "tests": r["tests"], "error": float(r["error"]), "skill": float(r["skill"]), "last": sum(v[-h:]), "history": len(v)})
    return out, why


def one(text):
    """'{n} open deals are past their date' for a single record."""
    for a, b in ((r"activities", "activity"), (r"opportunities", "opportunity"), (r"(lead|deal|quotation|sale|subscription|request|customer|ticket)s", r"\1"), ("are", "is"), ("have", "has"), ("their", "its")):
        text = re.sub(rf"\b{a}\b", b, text, count=1)
    return text


def issues(M, attrs):
    """Facts that call for an action. Each one names its records; nothing here is estimated."""
    out, F, day, soon = [], M.frames, M.date, M.date + pd.Timedelta(days=SOON)
    def add(id, sec, kind, mask, text, why, action, **k):
        f = F[sec]
        mask = mask.fillna(False).astype(bool)
        if not mask.any():
            return
        hit, owner = f[mask], attrs[sec].get("owner")
        who = pd.Series([v[0] for v, m in zip(owner, mask) if m and len(v) == 1 and v[0] != MISSED], dtype=object).value_counts() if owner else pd.Series(dtype=int)
        n = len(hit)
        most = f" Most belong to {who.index[0]} ({int(who.iloc[0])} of {n})." if len(who) > 1 and who.iloc[0] >= max(3, .4 * n) else ""
        amount = {c: float(x) for c, x in hit.groupby("amount_cur")["amount"].sum().items()} if "amount" in hit else {}
        out.append({"id": id, "section": sec, "kind": kind, "count": n, "base": int(k.get("base", len(f))), "amount": amount, "text": (one(text) if n == 1 else text).format(n=n) + most, "why": why, "action": action, "ids": hit["_key"].tolist(),
                    "owner": str(who.index[0]) if len(who) else None})
    has = lambda s, *c: s in F and set(c) <= set(F[s])
    if has("activities", "status", "due"):
        f = F["activities"]
        open_ = f["status"].eq("pending")
        add("overdue", "activities", "problem", open_ & (f["due"] < day), "{n} pending activities are past their due date.", "Promised follow-ups are waiting, and leads or customers may feel forgotten.", "Complete, reschedule or cancel the overdue activities, oldest first.", base=open_.sum())
        add("due_soon", "activities", "finding", open_ & (f["due"] >= day) & (f["due"] <= day + pd.Timedelta(days=7)), "{n} activities are due within 7 days.", "They become overdue if nobody plans them now.", "Plan the activities due this week.", base=open_.sum())
    if has("leads", "follow_up"):
        f = F["leads"]
        live = ~f["status"].isin(["converted", "unqualified"]) if "status" in f else pd.Series(True, index=f.index)
        add("lead_follow_up", "leads", "problem", live & (f["follow_up"] < day), "{n} open leads have a follow-up date in the past.", "A lead that waits is easily lost to someone who answers sooner.", "Contact these leads and set a new follow-up date.", base=live.sum())
    if has("opportunities", "status", "close"):
        f = F["opportunities"]
        o = f["status"].eq("open")
        add("stale_deals", "opportunities", "problem", o & (f["close"] < day), "{n} open deals are past their expected closing date.", "They still count in expected revenue, which makes it unreliable.", "Close these deals or give them a realistic closing date.", base=o.sum())
        if "amount" in f:
            add("closing_soon", "opportunities", "opportunity", o & (f["close"] >= day) & (f["close"] <= soon), "{n} open deals are expected to close within 30 days.", "This is the nearest income that can still be influenced.", "Agree on the next step for each deal closing within 30 days.", base=o.sum())
    if has("quotations", "status", "valid_until"):
        f = F["quotations"]
        o = f["status"].eq("pending")
        add("quotes_expired", "quotations", "problem", o & (f["valid_until"] < day), "{n} quotations are still pending after their valid-until date.", "The customer never got a clear answer or a new offer.", "Ask these customers for a decision, or renew the quotation.", base=o.sum())
        add("quotes_expiring", "quotations", "opportunity", o & (f["valid_until"] >= day) & (f["valid_until"] <= day + pd.Timedelta(days=14)), "{n} pending quotations expire within 14 days.", "A reminder now can still bring a decision.", "Remind these customers before the quotation expires.", base=o.sum())
    if has("quotations", "status") and "sales" in F and M.linked("sales", "quotation") is not None:
        f = F["quotations"]
        done = set(M.all["sales"]["quotation_key"].dropna())
        add("accepted_unsold", "quotations", "opportunity", f["status"].eq("accepted") & ~f["_key"].isin(done), "{n} accepted quotations have no linked sale.", "Either the order was never entered, or it was never placed.", "Check each accepted quotation without an order.", base=f["status"].eq("accepted").sum())
    if has("subscriptions", "end"):
        f = F["subscriptions"]
        live = ~f["status"].isin(["ended"]) if "status" in f else pd.Series(True, index=f.index)
        add("renewals", "subscriptions", "opportunity", live & (f["end"] >= day) & (f["end"] <= soon), "{n} subscriptions end within 30 days.", "Without a renewal these customers leave.", "Contact these customers about renewal before the end date.", base=live.sum())
    if has("support", "status", "created"):
        f = F["support"]
        o = f["status"].eq("open")
        add("old_tickets", "support", "problem", o & (f["created"] < day - pd.Timedelta(days=SOON)), "{n} support requests have been open for more than 30 days.", "Unsolved requests can cost a customer.", "Solve or answer the oldest support requests first.", base=o.sum())
    if "leads" in F and "activities" in M.all and "status" in F["leads"] and M.linked("activities", "lead") is not None:
        f = F["leads"]
        o = f["status"].isin(["new", "qualified"])
        add("untouched", "leads", "problem", o & ~f["_key"].isin(set(M.all["activities"]["lead_key"].dropna())), "{n} new or qualified leads have no recorded activity.", "Nobody may have contacted them yet, or the contact was not recorded.", "Give each of these leads an owner and a first contact.", base=o.sum())
    if has("sales", "status", "amount") and M.linked("sales", "customer") is not None:
        f = F["sales"][F["sales"]["status"].eq("confirmed") & F["sales"]["amount"].notna()]
        for cur, g in f.groupby("amount_cur"):
            t = g.groupby("customer_key")["amount"].sum().sort_values(ascending=False)
            if len(t) >= 5 and t.sum() > 0 and t.iloc[0] / t.sum() >= .3:
                ids = g["_key"][g["customer_key"].eq(t.index[0])].tolist()
                out.append({"id": f"concentration:{cur}", "section": "sales", "kind": "problem", "count": len(ids), "base": len(g), "amount": {cur: float(t.iloc[0])}, "share": float(t.iloc[0] / t.sum()), "owner": None, "ids": ids,
                            "text": f"One customer ({t.index[0]}) brings {100 * t.iloc[0] / t.sum():.0f}% of the linked revenue in {cur}, among {len(t)} customers.", "why": "Losing this one customer would be felt at once.",
                            "action": "Look after this customer closely, and look for more customers of a similar size."})
    for sec, status, what in (("sales", "confirmed", "confirmed sales"), ("opportunities", "won", "won deals")):
        if has(sec, "status", "amount"):
            f = F[sec]
            b = f["status"].eq(status)
            gone = b & (f["amount"].isna() | f["amount_cur"].isna())
            if b.any() and gone.sum() / b.sum() >= .1:
                add(f"no_amount:{sec}", sec, "problem", gone, "{n} " + f"{what} have no amount or currency.", "They are missing from the money figures, so the totals are too low.", f"Fill in the amount and currency of these {what} in the CRM.", base=b.sum())
    return out


def analyse(M, attrs, goals, sections=None):
    """Runs the analyses the plan asks for. sections limits the output, not the links."""
    S = [s for s in series(M) if not sections or s["section"] in sections]
    T = trends(M, S)
    on = lambda xs: [x for x in xs if not sections or x["section"] in sections]
    out = {"series": S, "trends": T, "parts": [], "gaps": [], "tests": 0, "reasons": None, "deal_size": [], "forecasts": [], "no_forecast": [], "issues": on(issues(M, attrs)), "goals": goals}
    if "diagnostic" in goals:
        out["parts"] = parts(M, attrs, S, [t if t.get("clear") is not False else {} for t in T])      # chance needs no explanation
        out["gaps"], out["tests"] = gaps(M, attrs)
        out["gaps"] = on(out["gaps"])
        if not sections or "opportunities" in sections:
            out["reasons"], out["deal_size"] = reasons(M), deal_size(M)
    if "predictive" in goals:
        out["forecasts"], out["no_forecast"] = forecasts(S)
    return out


def titles(sec):
    return SECTIONS[sec]["title"]
