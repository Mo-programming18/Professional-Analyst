"""CRM figures. Each one returns its value, formula, records and what was left out, or the reason it cannot be calculated."""
import pandas as pd

from pacore import FREQ_NAME, MISSED, with_missed
from crm.schema import SECTIONS

KPIS, FEW = [], 30


class Stop(Exception):
    """The reason a figure cannot be calculated."""


def kpi(id, section, name, formula, uses):
    def add(fn):
        KPIS.append({"id": id, "section": section, "name": name, "formula": formula, "uses": [tuple(u.split(".")) for u in uses.split()], "fn": fn})
        return fn
    return add


class Model:
    """What a KPI function may use."""

    def __init__(self, frames, links, date, options, every=None):
        self.frames, self.links, self.date, self.o = frames, links, pd.Timestamp(date), options
        self.all = every or frames          # what links may look at when frames is only a part

    def need(self, sec, *fields):
        f = self.frames[sec]
        for x in fields:
            if x not in f:
                raise Stop(f"{SECTIONS[sec]['title']} have no {x.replace('_', ' ')} column")
            if len(f) and f[x].isna().all():
                raise Stop(f"Every {x.replace('_', ' ')} in {SECTIONS[sec]['title'].lower()} is {MISSED} or not understood")
        return f

    def linked(self, sec, ref):
        f = self.all[sec]
        return f[ref + "_key"] if ref + "_key" in f and f[ref + "_key"].notna().any() else None

    def periods(self, dates):
        """(period word, last complete period, the one before). Unfinished periods are never compared."""
        d = dates.dropna()
        d = d[d <= self.date + pd.Timedelta(days=1)]
        if d.empty:
            raise Stop("There are no dates up to the report date")
        months = (self.date - d.min()).days / 30.4
        freq = "M" if months < 24 else "Q" if months < 72 else "Y"
        now = (self.date + pd.Timedelta(days=1)).to_period(freq) - 1
        first = d.min().to_period(freq)
        if d.min() - first.start_time > pd.Timedelta(days=7):
            first += 1
        if now - 1 < first:
            raise Stop(f"There are not two complete {FREQ_NAME[freq]}s to compare")
        return FREQ_NAME[freq], now, now - 1


def done(value, records, unit="", top=None, bottom=None, left=0, why="", **k):
    small = bottom is not None and bottom < FEW
    return {"value": value, "unit": unit, "records": list(records), "numerator": top, "denominator": bottom, "left_out": int(left), "left_reason": why if left else "",
            "note": f"Based on few records ({bottom})" if small and unit == "%" else "", "state": "calculated_with_gaps" if left else "calculated", **k}


def nothing(reason, **k):
    return {"value": None, "unit": "", "records": [], "numerator": None, "denominator": None, "left_out": 0, "left_reason": "", "note": "", "state": "not_calculable", "reason": reason, **k}


def ratio(f, top, base, left=0, why="", **k):
    n = int(base.sum())
    if not n:
        raise Stop("No records qualify for the denominator")
    a = int((top & base).sum())
    return [done(100 * a / n, f.loc[base, "_key"], "%", a, n, left, why, **k)]


def groups(f, field, **k):
    s = with_missed(f[field]).value_counts()
    return [done(len(f), f["_key"], groups=[{"label": str(i), "count": int(c), "share": c / len(f)} for i, c in s.items()], **k)]


def known(f):
    return f["status"].notna(), int(f["status"].isna().sum()), f"status is {MISSED} or not understood"


def growth(M, dates, values=None, keys=None, currency=None):
    word, now, was = M.periods(dates)
    p = dates.dt.to_period(now.freq)
    a, b = (int(p.eq(x).sum()) if values is None else float(values[p.eq(x)].sum()) for x in (was, now))
    if a <= 0:
        raise Stop(f"The {word} before ({was}) is 0, so growth cannot be expressed")
    return done(100 * (b - a) / a, keys[p.isin([was, now])], "%", b, a, int(dates.isna().sum()), f"date is {MISSED}", period=f"{now} vs {was}", currency=currency, note="")


def money(f, mask, what, fn):
    """One result per currency. Amounts without a known currency are left out and counted."""
    if not mask.any():
        raise Stop(f"There are no {what}")
    ok = mask & f["amount"].notna() & f["amount_cur"].notna()
    if not ok.any():
        raise Stop(f"The amount or its currency is {MISSED} for all {what}")
    left = int((mask & ~ok).sum())
    out = []
    for c in sorted(f.loc[ok, "amount_cur"].unique()):
        try:
            out.append(fn(f[ok & (f["amount_cur"] == c)], c, left, f"amount or currency is {MISSED}"))
        except Stop as e:                              # one currency without history must not hide the others
            out.append(nothing(str(e), currency=c))
    return out


# ---- counts, new records and groups that work the same way in several sections

def total(sec):
    return lambda M: [done(len(M.frames[sec]), M.frames[sec]["_key"], note="" if "id" in M.frames[sec] else "Counted as rows, because there is no ID column")]


def new(sec, field):
    def fn(M):
        f = M.need(sec, field)
        _, now, _ = M.periods(f[field])
        hit = f[field].dt.to_period(now.freq).eq(now)
        return [done(int(hit.sum()), f.loc[hit, "_key"], left=f[field].isna().sum(), why=f"date is {MISSED}", period=str(now))]
    return fn


def with_status(sec, *std):
    def fn(M):
        f = M.need(sec, "status")
        _, left, why = known(f)
        hit = f["status"].isin(std)
        return [done(int(hit.sum()), f.loc[hit, "_key"], left=left, why=why)]
    return fn


def share(sec, std, base):
    def fn(M):
        f = M.need(sec, "status")
        _, left, why = known(f)
        return ratio(f, f["status"].isin(std), f["status"].isin(base), left, why)
    return fn


def split(sec, field):
    return lambda M: groups(M.need(sec, field), field)


for s in ("leads", "opportunities", "customers", "activities", "quotations"):
    kpi(f"total_{s}", s, f"Total {s}", "Number of different records", f"{s}.id")(total(s))
for i, s, n, fld in (("leads_by_source", "leads", "Leads by source", "source"), ("leads_by_status", "leads", "Leads by status", "status_text"),
                     ("opportunities_by_stage", "opportunities", "Opportunities by stage", "status_text"), ("customers_by_type", "customers", "Customers by type", "type"),
                     ("customers_by_industry", "customers", "Customers by industry", "industry"), ("subscriptions_by_plan", "subscriptions", "Subscriptions by plan", "plan"),
                     ("subscriptions_by_status", "subscriptions", "Subscriptions by status", "status_text")):
    kpi(i, s, n, "Records per group; the share is of all records", f"{s}.{fld.removesuffix('_text')}")(split(s, fld))
for i, s, n, std in (("won", "opportunities", "Won opportunities", "won"), ("lost", "opportunities", "Lost opportunities", "lost"),
                     ("completed", "activities", "Completed activities", "completed"), ("pending", "activities", "Pending activities", "pending"),
                     ("accepted", "quotations", "Accepted quotations", "accepted"), ("rejected", "quotations", "Rejected quotations", "rejected"),
                     ("total_sales", "sales", "Total sales", "confirmed")):
    kpi(i, s, n, f"Number of {s} with the status {std}", f"{s}.status")(with_status(s, std))
kpi("win_rate", "opportunities", "Win rate", "Won / (won + lost)", "opportunities.status")(share("opportunities", ["won"], ["won", "lost"]))
kpi("loss_rate", "opportunities", "Loss rate", "Lost / (won + lost)", "opportunities.status")(share("opportunities", ["lost"], ["won", "lost"]))
kpi("acceptance_rate", "quotations", "Quotation acceptance rate", "Accepted / (accepted + rejected)", "quotations.status")(share("quotations", ["accepted"], ["accepted", "rejected"]))
kpi("qualification_rate", "leads", "Lead qualification rate", "Qualified and converted leads / leads with a known status", "leads.status")(
    share("leads", ["qualified", "converted"], ["new", "working", "qualified", "unqualified", "converted"]))
kpi("new_leads", "leads", "New leads", "Leads created in the last complete period", "leads.created")(new("leads", "created"))
kpi("new_customers", "customers", "New customers", "Customers who joined in the last complete period", "customers.since")(new("customers", "since"))


# ---- leads

@kpi("lead_growth", "leads", "Lead growth rate", "(New leads in the last complete period - the period before) / the period before", "leads.created")
def _(M):
    f = M.need("leads", "created")
    return [growth(M, f["created"], keys=f["_key"])]


@kpi("lead_conversion", "leads", "Lead conversion rate", "Leads that are converted, linked to a customer or linked to a won opportunity / all leads",
     "leads.status leads.customer opportunities.lead opportunities.status")
def _(M):
    f, proof, unsure = converted(M)
    return ratio(f, proof, ~unsure, unsure.sum(), f"status is {MISSED} or not understood")


def converted(M):
    """Leads, which of them converted, and which cannot be judged."""
    f, proof, seen = M.frames["leads"], pd.Series(False, index=M.frames["leads"].index), False
    if "status" in f and f["status"].notna().any():
        proof, seen = proof | f["status"].eq("converted"), True
    if (c := M.linked("leads", "customer")) is not None:
        proof, seen = proof | c.reindex(f.index).notna(), True
    if "opportunities" in M.all and (c := M.linked("opportunities", "lead")) is not None and "status" in M.all["opportunities"]:
        won = M.all["opportunities"]["status"].eq("won")
        proof, seen = proof | f["_key"].isin(c[won].dropna()), True
    if not seen:
        raise Stop("Nothing shows which leads converted: no understood status and no link to customers or opportunities")
    return f, proof, ~proof & f["status"].isna() if "status" in f else pd.Series(False, index=f.index)


@kpi("lead_to_opportunity", "leads", "Lead to opportunity rate", "Leads linked to at least one opportunity / all leads", "opportunities.lead")
def _(M):
    c = M.linked("opportunities", "lead") if "opportunities" in M.all else None
    if c is None:
        raise Stop("Leads and opportunities are not linked")
    f = M.frames["leads"]
    return ratio(f, f["_key"].isin(c.dropna()), pd.Series(True, index=f.index))


# ---- opportunities

@kpi("expected_revenue", "opportunities", "Expected revenue", "Sum of amount x probability over open opportunities", "opportunities.amount opportunities.probability opportunities.status")
def _(M):
    f = M.need("opportunities", "status", "amount", "probability")
    f = f.assign(amount=(f["amount"] * f["probability"]).where(f["probability"].between(0, 1)))
    return money(f, f["status"].eq("open"), "open opportunities", lambda g, c, left, why: done(
        float(g["amount"].sum()), g["_key"], "", bottom=len(g), left=left, why="amount, probability or currency is " + MISSED, currency=c))


@kpi("average_deal", "opportunities", "Average deal value", "Amount of won opportunities / won opportunities with an amount", "opportunities.amount opportunities.status")
def _(M):
    f = M.need("opportunities", "status", "amount")
    return money(f, f["status"].eq("won"), "won opportunities", lambda g, c, left, why: done(
        float(g["amount"].mean()), g["_key"], "", float(g["amount"].sum()), len(g), left, why, currency=c))


# ---- customers

LEAVING = f"customer, start or end date is {MISSED}"


def spans(M):
    """Start and end of every customer relationship, from customer dates or subscriptions, and how many had to be left out."""
    f = M.frames["customers"]
    if "since" in f and "end" in f and f["end"].notna().any():
        return f[["_key", "since", "end"]].rename(columns={"since": "start"}).dropna(subset=["start"]), int(f["since"].isna().sum())
    if "subscriptions" in M.frames and M.linked("subscriptions", "customer") is not None:
        s = M.need("subscriptions", "start", "end")
        ok = s["customer_key"].notna() & s["start"].notna()
        if "status" in s:
            ok &= ~(s["status"].eq("ended") & s["end"].isna())      # ended, but nobody knows when
        return s.assign(_key=s["customer_key"])[ok][["_key", "start", "end"]], int((~ok).sum())
    raise Stop("There are no dates showing when customers left; today's status alone is not enough")


def active(s, day):
    return set(s.loc[(s["start"] < day) & (s["end"].isna() | (s["end"] >= day)), "_key"])


@kpi("retention", "customers", "Customer retention rate", "Customers active at the start and still active at the end / customers active at the start", "customers.since customers.end subscriptions.start subscriptions.end")
def _(M):
    s, left = spans(M)
    _, now, _ = M.periods(s["start"])
    a, b = active(s, now.start_time), active(s, (now + 1).start_time)
    if not a:
        raise Stop("No customer was active at the start of the period")
    return [done(100 * len(a & b) / len(a), sorted(a), "%", len(a & b), len(a), left, LEAVING, period=str(now))]


@kpi("customer_growth", "customers", "Customer growth rate", "(Customers at the end - at the start) / customers at the start", "customers.since customers.end subscriptions.start subscriptions.end")
def _(M):
    s, left = spans(M)
    _, now, _ = M.periods(s["start"])
    a, b = active(s, now.start_time), active(s, (now + 1).start_time)
    if not a:
        raise Stop("No customer was active at the start of the period")
    return [done(100 * (len(b) - len(a)) / len(a), sorted(a | b), "%", len(b), len(a), left, LEAVING, period=str(now))]


@kpi("acquisition", "customers", "Customer acquisition rate", "New customers in the period / customers at the start", "customers.since")
def _(M):
    f = M.need("customers", "since")
    _, now, _ = M.periods(f["since"])
    start = f["since"] < now.start_time
    if "end" in f:
        start &= f["end"].isna() | (f["end"] >= now.start_time)
    hit = f["since"].dt.to_period(now.freq).eq(now)
    if not start.any():
        raise Stop("There were no customers at the start of the period")
    return [done(100 * hit.sum() / start.sum(), f.loc[hit | start, "_key"], "%", int(hit.sum()), int(start.sum()), f["since"].isna().sum(), f"date is {MISSED}", period=str(now))]


@kpi("customers_by_status", "customers", "Active, idle and lost customers", "From the status column, or days since the last sale or activity as agreed", "customers.status")
def _(M):
    f = M.frames["customers"]
    if "status" in f and f["status"].notna().any():
        return groups(f, "status")
    if not (M.o.get("idle_days") and M.o.get("lost_days")):
        raise Stop("There is no understood status column, and no number of days was agreed for idle and lost")
    seen = []
    for sec, cols in (("sales", ["created"]), ("activities", ["done", "created"])):
        if sec in M.all and M.linked(sec, "customer") is not None:
            seen += [M.all[sec][["customer_key", c]].rename(columns={c: "d"}) for c in cols if c in M.all[sec]]
    if not seen:
        raise Stop("No dated sales or activities are linked to customers")
    d = pd.concat(seen).dropna()
    days = (M.date - f["_key"].map(d[d["d"] <= M.date + pd.Timedelta(days=1)].groupby("customer_key")["d"].max())).dt.days
    st = pd.Series("active", index=f.index).mask(days >= M.o["idle_days"], "idle").mask(days >= M.o["lost_days"], "lost").where(days.notna(), None)
    ok = st.notna()
    return groups(f.assign(status=st)[ok], "status", left=(~ok).sum(), why="no dated sale or activity")


@kpi("customers_by_age", "customers", "Customers by age", "Customers per age group", "customers.age")
def _(M):
    f = M.need("customers", "age")
    band = pd.cut(f["age"], [0, 18, 25, 35, 45, 55, 65, 121], right=False, labels=["Under 18", "18-24", "25-34", "35-44", "45-54", "55-64", "65 and over"])
    return groups(f.assign(age=band.astype(object).where(band.notna(), None)), "age")


# ---- activities and support

@kpi("overdue", "activities", "Overdue activities", "Pending activities due before the report date", "activities.status activities.due")
def _(M):
    f = M.need("activities", "status", "due")
    hit = f["status"].eq("pending") & (f["due"] < M.date)
    left = f["status"].isna() | (f["status"].eq("pending") & f["due"].isna())
    return [done(int(hit.sum()), f.loc[hit, "_key"], left=left.sum(), why=f"status or due date is {MISSED}")]


@kpi("follow_up_rate", "activities", "Follow-up completion rate", "Completed / activities due by the report date, without cancelled ones", "activities.status activities.due")
def _(M):
    f = M.need("activities", "status", "due")
    live = ~f["status"].eq("cancelled")
    base = live & f["status"].notna() & (f["due"] <= M.date)
    return ratio(f, f["status"].eq("completed"), base, (live & (f["status"].isna() | f["due"].isna())).sum(), f"status or due date is {MISSED}")


def duration(sec):
    def fn(M):
        f = M.need(sec, "created", "done")
        days = (f["done"] - f["created"]).dt.total_seconds() / 86400
        ok = days >= 0
        closed = f["done"].notna()
        if not ok.any():
            raise Stop("No record has a usable start and end date")
        return [done(float(days[ok].mean()), f.loc[ok, "_key"], " days", bottom=int(ok.sum()), left=(closed & ~ok).sum(), why=f"start date is {MISSED} or after the end")]
    return fn


kpi("resolution_time", "support", "Average resolution time", "Average of resolution date - opening date", "support.created support.done")(duration("support"))
kpi("activity_time", "activities", "Average time to complete an activity", "Average of completion date - creation date", "activities.created activities.done")(duration("activities"))


# ---- sales and subscriptions

@kpi("actual_revenue", "sales", "Actual revenue", "Sum of the total of confirmed sales, as given in the source", "sales.amount sales.status")
def _(M):
    f = M.need("sales", "status", "amount")
    return money(f, f["status"].eq("confirmed"), "confirmed sales", lambda g, c, left, why: done(float(g["amount"].sum()), g["_key"], "", bottom=len(g), left=left, why=why, currency=c))


@kpi("average_sale", "sales", "Average sales value", "Actual revenue / confirmed sales with an amount", "sales.amount sales.status")
def _(M):
    f = M.need("sales", "status", "amount")
    return money(f, f["status"].eq("confirmed"), "confirmed sales", lambda g, c, left, why: done(
        float(g["amount"].mean()), g["_key"], "", float(g["amount"].sum()), len(g), left, why, currency=c))


@kpi("sales_growth", "sales", "Sales growth rate", "(Actual revenue in the last complete period - the period before) / the period before", "sales.amount sales.status sales.created")
def _(M):
    f = M.need("sales", "status", "amount", "created")
    return money(f, f["status"].eq("confirmed"), "confirmed sales", lambda g, c, left, why: growth(M, g["created"], g["amount"], g["_key"], c) | ({"left_out": left, "left_reason": why, "state": "calculated_with_gaps"} if left else {}))


@kpi("price_by_plan", "subscriptions", "Average actual price by plan", "Average price of the subscriptions in each plan", "subscriptions.plan subscriptions.amount")
def _(M):
    f = M.need("subscriptions", "plan", "amount")
    out = []
    for p in sorted(f["plan"].dropna().unique()):
        try:
            out += money(f, f["plan"].eq(p), f"{p} subscriptions", lambda g, c, left, why: done(float(g["amount"].mean()), g["_key"], "", bottom=len(g), left=left, why=why, currency=c, group=p))
        except Stop:
            continue
    if not out:
        raise Stop(f"The price or its currency is {MISSED} for all subscriptions")
    return out


@kpi("satisfaction", "support", "Average customer satisfaction", "Average of the satisfaction scores, in the units of the source", "support.satisfaction")
def _(M):
    f = M.need("support", "satisfaction")
    ok = f["satisfaction"].notna()
    if not ok.any():
        raise Stop("There are no scores")
    return [done(float(f["satisfaction"].mean()), f.loc[ok, "_key"], bottom=int(ok.sum()), left=(~ok).sum(), why=f"score is {MISSED}")]


kpi("usage_by_feature", "usage", "Log entries by feature", "Records per group; the share is of all records", "usage.feature")(split("usage", "feature"))


@kpi("time_by_feature", "usage", "Time spent by feature", "Sum of the time column per feature, in the units of the source", "usage.feature usage.time")
def _(M):
    f = M.need("usage", "feature", "time")
    ok = f["feature"].notna() & f["time"].notna()
    t = f[ok].groupby("feature")["time"].sum().sort_values(ascending=False)
    return [done(float(v), f.loc[ok & f["feature"].eq(p), "_key"], left=(f["feature"].eq(p) & ~ok).sum(), why=f"time is {MISSED}", group=p) for p, v in t.items()]


def calculate(M):
    """Every KPI of every section that is present. One failure never stops the rest."""
    out, errors = [], []
    for k in KPIS:
        if k["section"] not in M.frames:
            continue
        base = {x: k[x] for x in ("id", "section", "name", "formula")} | {"origin": "calculated", "period": "all records", "currency": None, "group": None, "groups": None}
        try:
            out += [{**base, **r} for r in k["fn"](M)]
        except Exception as e:
            if not isinstance(e, Stop):
                errors.append(f"{k['name']} failed: {type(e).__name__}: {e}")
            out.append({**base, **nothing(str(e) if isinstance(e, Stop) else "An error stopped this calculation")})
    return out, errors


def affected(sec, field):
    return [k["name"] for k in KPIS if (sec, field) in k["uses"]]
