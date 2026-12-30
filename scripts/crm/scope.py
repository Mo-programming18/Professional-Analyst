"""What each record can be filtered or compared by, through its own columns or its links."""
from collections import defaultdict

import pandas as pd

from pacore import MISSED, with_missed
from crm.kpis import Model

# attribute: (title, section it comes from, field)
ATTRS = {"source": ("Lead source", "leads", "source"), "lead_status": ("Lead status", "leads", "status_text"), "customer_type": ("Customer type", "customers", "type"),
         "owner": ("Employee", None, "owner"), "opportunity_status": ("Opportunity status", "opportunities", "status_text"), "plan": ("Subscription plan", "subscriptions", "plan"),
         "product": ("Product", None, "product")}
# main date of a section: the first of these that holds any date
DATES = {"leads": ["created"], "opportunities": ["created", "close"], "customers": ["since"], "activities": ["due", "created", "done"], "quotations": ["created"], "sales": ["created"],
         "subscriptions": ["start"], "support": ["created"], "usage": ["created"]}


def main_date(sec, f):
    return next((c for c in DATES[sec] if c in f and f[c].notna().any()), None)


def keys(f, ref):
    """Linked key of every record as a list, empty when there is none."""
    return [[k] if isinstance(k, str) else [] for k in f[ref + "_key"]] if ref + "_key" in f else [[] for _ in range(len(f))]


def related(frames):
    """{section: {other section: [keys per record]}}, following links in both directions."""
    own = {s: {"leads": keys(f, "lead"), "customers": keys(f, "customer"), "opportunities": keys(f, "opportunity"), "quotations": keys(f, "quotation")} for s, f in frames.items()}
    for s in own:
        if s in own[s]:
            own[s][s] = [[k] for k in frames[s]["_key"]]
    at = {s: dict(zip(f["_key"], range(len(f)))) for s, f in frames.items()}

    def back(sec, to):
        d = defaultdict(list)
        if sec in frames:
            for k, t in zip(frames[sec]["_key"], own[sec][to]):
                for x in t:
                    d[x].append(k)
        return d
    leads_of, deals_of, deals_from, plans_of = back("leads", "customers"), back("opportunities", "customers"), back("opportunities", "leads"), back("subscriptions", "customers")
    look = lambda sec, ks, to: [x for k in ks if k in at.get(sec, {}) for x in own[sec][to][at[sec][k]]]
    uniq = lambda *parts: next((list(dict.fromkeys(p)) for p in parts if p), [])
    out = {}
    for s, f in frames.items():
        r = {"leads": [], "customers": [], "opportunities": [], "subscriptions": []}
        for i in range(len(f)):
            q = own[s]["quotations"][i]
            o = uniq(own[s]["opportunities"][i], look("quotations", q, "opportunities"))
            c = uniq(own[s]["customers"][i], look("opportunities", o, "customers"), look("quotations", q, "customers"), look("leads", own[s]["leads"][i] or look("opportunities", o, "leads"), "customers"))
            le = uniq(own[s]["leads"][i], look("opportunities", o, "leads"), [x for k in c for x in leads_of[k]], [x for k in c for d in deals_of[k] for x in look("opportunities", [d], "leads")])
            if s == "leads":
                o = deals_from[le[0]]
                c = c or uniq(look("opportunities", o, "customers"))
            elif s == "customers":
                o = uniq([*deals_of[c[0]], *[x for k in le for x in deals_from[k]]])
            r["leads"].append(le)
            r["customers"].append(c)
            r["opportunities"].append(o)
            r["subscriptions"].append([f["_key"].iloc[i]] if s == "subscriptions" else [k for x in c for k in plans_of[x]])
        out[s] = r
    return out


def attributes(frames):
    """{section: {attribute: [values per record]}}. A section that cannot know an attribute does not have it."""
    rel, out = related(frames), {s: {} for s in frames}
    label = {(s, c): dict(zip(f["_key"], with_missed(f[c]))) for s, f in frames.items() for c in ("source", "status_text", "type", "owner", "plan", "product") if c in f}
    for a, (_, sec, col) in ATTRS.items():
        for s, f in frames.items():
            if sec is None or sec == s:
                if col in f:
                    out[s][a] = [[v] for v in with_missed(f[col])]
                elif a == "owner":                   # the nearest link that has an employee: the deal, then the customer
                    near = [(label[t, "owner"], rel[s][t]) for t in ("opportunities", "customers") if (t, "owner") in label and any(rel[s][t])]
                    if near:
                        out[s][a] = [next((v for m, ks in near if (v := list(dict.fromkeys(m[k] for k in ks[i] if k in m)))), [MISSED]) for i in range(len(f))]
            elif (sec, col) in label and any(rel[s][sec]):
                m = label[sec, col]
                out[s][a] = [list(dict.fromkeys(m[k] for k in ks if k in m)) or [MISSED] for ks in rel[s][sec]]
            elif a == "source" and s == "opportunities" and "source" in f:      # a deal's own source, when leads say nothing
                out[s][a] = [[v] for v in with_missed(f["source"])]
    return out


def known(attrs, sec, a):
    """Share of the records of a section whose value is known. Rates per group mislead when it is low: customers, for example, often exist only for won deals."""
    v = attrs[sec].get(a) or []
    return sum(x != [MISSED] for x in v) / len(v) if v else 0


ENOUGH = .9


def subset(M, attrs, where=None, start=None, end=None):
    """The same model with fewer records. where: {attribute: values}. Links may still look at every record."""
    frames = {}
    for s, f in M.frames.items():
        keep = pd.Series(True, index=f.index)
        for a, vals in (where or {}).items():
            if a in attrs[s]:
                keep &= pd.Series([bool(set(v) & set(vals)) for v in attrs[s][a]], index=f.index)
        if start is not None or end is not None:
            c = main_date(s, f)
            if c:
                keep &= f[c].notna() & (f[c] >= pd.Timestamp(start or "1700-01-01")) & (f[c] < pd.Timestamp(end or "2200-01-01") + pd.Timedelta(days=1))
        frames[s] = f[keep]
    return Model(frames, M.links, M.date, M.o, M.all)
