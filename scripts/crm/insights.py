"""Turns the results of the four analyses into findings for the report and ranked insights. It interprets; it adds no numbers of its own."""
import re

from pacore import MISSED, fmt
from crm.analysis import LEAST

STATUS = {"fact": "Fact from the data", "possible": "Possible explanation, not proven", "forecast": "Forecast, not guaranteed", "suggestion": "Suggestion based on a finding"}
MAIL = re.compile(r"([^\s@()]+)@[^\s()]+\.[^\s().]+")
hide = lambda t: MAIL.sub(r"\1@...", t)                # an owner or key can be an email address


def amount(x, cur=None):
    return fmt(x) + (f" {cur}" if cur else "")


plural = lambda n, word: f"{n} {word}" + ("" if n == 1 else "s")
be = lambda name, one, many: one if name.startswith("Actual") else many


low = lambda name: name[0].lower() + name[1:]


def signed(x, cur=None):
    return ("+" if x > 0 else "") + amount(x, cur)


def interpret(A, put):
    """put(stage, statement, evidence, strength, caveat) saves a finding and returns its ID. Returns insights, best first."""
    out, acts = [], []

    def add(kind, section, title, text, why, status, score, ids, evidence, records=(), limits="", **k):
        out.append({"kind": kind, "section": section, "title": hide(title), "text": hide(text), "why": why, "status": status, "score": round(float(score), 3), "finding_ids": ids, "evidence": evidence,
                    "records": list(records), "limits": hide(limits), **k})

    causes = {p["metric"]: p for p in A["parts"]}
    for t in A["trends"]:
        cur, name, word = t["currency"], t["name"], t["word"]
        if t["change"] is None:
            put("descriptive", f"{name}: {t['before']} and {t['period']} cannot be compared, because the amounts of one of them are {MISSED}.", {"now": t["now"], "was": t["was"]}, "low", None)
            continue
        up, rel = t["change"] > 0, t["relative"]
        ev = {k: t[k] for k in ("now", "was", "change", "relative") if t.get(k) is not None}
        if rel is not None:
            ev["percent"] = 100 * rel
        move = "did not change" if not t["change"] else ("rose" if up else "fell") + (f" by {abs(100 * rel):.0f}%" if rel is not None else "")
        text = f"{name} {move} in {t['period']}: {amount(t['now'], cur)}, against {amount(t['was'], cur)} in {t['before']}."
        note = {True: "", False: f"A change of this size also happens by chance from one {word} to the next.", None: f"There are too few {word}s to say whether this is unusual."}[t["clear"]]
        if t.get("year_change") is not None:
            ev["year_ago"], ev["year_percent"] = t["year_ago"], 100 * t["year_change"]
            text += f" The same {word} a year earlier had {amount(t['year_ago'], cur)}."
        i = put("descriptive", text, ev, "high" if t["clear"] else "medium", note or None)
        ids = [i]
        if t["change"] and t["metric"] in causes:
            c = causes[t["metric"]]
            for n, s in enumerate(c["splits"]):
                cid = put("diagnostic", f"{name}, change of {signed(c['change'], cur)} from {c['before']} to {c['period']}: by {s['title'].lower()}, the largest part is {s['group']} with {signed(s['part'], cur)}.",
                          {"change": c["change"], "part": s["part"], "parts": dict(s["all"])}, "high" if t["clear"] else "medium", "This shows where the change happened, not why.")
                if n == 0:
                    ids.append(cid)
                    if t["clear"]:
                        add("cause", t["section"], f"{s['group']} accounts for most of the change in {low(name)}" if s["share"] >= .5 else f"{s['group']} is the largest part of the change in {low(name)}",
                            f"{name} changed by {signed(c['change'], cur)} from {c['before']} to {c['period']}. By {s['title'].lower()}, {s['group']} contributed {signed(s['part'], cur)}.",
                            "It tells you where to look first.", "fact", .5 + .2 * min(1, abs(s["share"])), [cid], {"Change": signed(c["change"], cur), str(s["group"]): signed(s["part"], cur)}, s["ids"],
                            "It shows where the change happened. The reason behind it is not in the data.", parts=s["all"], metric=t["metric"])
        good = up != (t["metric"] == "support")
        if t["change"] and t["clear"]:
            add("trend" if good else "problem", t["section"], f"{name} {'rose' if up else 'fell'} clearly in {t['period']}", text, "The change is larger than normal variation." , "fact",
                .55 + .35 * min(1, abs(rel) if rel is not None else 1) + (0 if good else .05), ids, {t["period"]: amount(t["now"], cur), t["before"]: amount(t["was"], cur)}, t["ids"], "", metric=t["metric"])
        if t.get("unusual"):
            i = put("descriptive", f"{name} {be(name, 'was', 'were')} unusually {t['unusual']} in {t['period']}: {amount(t['now'], cur)}, while the middle of earlier {word}s is {amount(t['usual'], cur)}.", {"now": t["now"], "usual": t["usual"]}, "high",
                    "Check first that no records are missing or doubled.")
            if not t["clear"]:                         # otherwise the change itself is already an insight
                add("unusual", t["section"], f"{t['period']} was unusually {t['unusual']} for {low(name)}", f"{name} came to {amount(t['now'], cur)}. The middle of earlier {word}s is {amount(t['usual'], cur)}.",
                "An unusual value is either real news or a data problem.", "fact", .8, [i], {t["period"]: amount(t["now"], cur), "Usual": amount(t["usual"], cur)}, t["ids"], "Check first that no records are missing or doubled.", metric=t["metric"])
        if t.get("trend"):
            i = put("descriptive", f"{name} {be(name, 'has', 'have')} been {t['trend']} over {t['n']} {word}s.", {"kendall_tau": t["tau"], "p": t["p"], "periods": t["n"]}, "high", "Kendall's trend test. It does not say how long the trend will last.")
            add("trend" if (t["trend"] == "rising") != (t["metric"] == "support") else "problem", t["section"], f"{name} {be(name, 'is', 'are')} {t['trend']} over time", f"Over {t['n']} {word}s, {low(name)} moved steadily in one direction.",
                "A lasting direction matters more than a single good or bad month.", "fact", .6, [i], {"Periods": t["n"], "p-value": f"{t['p']:.3f}"}, (), "The test shows a direction, not its cause.", metric=t["metric"])

    for g in A["gaps"]:
        up = g["value"] > g["rest"]
        text = f"{g['name']} is {g['value']:.1f}% for {g['title'].lower()} {g['group']} ({g['yes']} of {g['n']}), against {g['rest']:.1f}% for the others ({g['rest_yes']} of {g['rest_n']})."
        i = put("diagnostic", text, {k: g[k] for k in ("value", "yes", "n", "rest", "rest_yes", "rest_n", "p", "adjusted")}, "high", f"Fisher's exact test, corrected for {A['tests']} comparisons. A difference between groups does not prove that the group is the cause." + (f" {plural(g['unknown'], 'record')} with a {MISSED} {g['title'].lower()} left out." if g["unknown"] else ""))
        size = min(1, abs(g["value"] - g["rest"]) / 40)
        add("opportunity" if up else "problem", g["section"], f"{g['group']} has a {'higher' if up else 'lower'} {low(g['name'])}", text, "Knowing what works better shows where effort pays." if up else "A weak spot in one group pulls the whole result down.",
            "possible", .5 + .4 * size, [i], {str(g["group"]): f"{g['value']:.1f}%", "The others": f"{g['rest']:.1f}%"}, g["ids"], "The groups may also differ in other ways, such as the kind of customer they get.", metric=g["rate"])
        acts.append((g["section"], f"Find out what {'makes ' + str(g['group']) + ' work better, and try it elsewhere' if up else 'holds ' + str(g['group']) + ' back'}." if g["by"] != "owner" else
                     (f"Ask {g['group']} what works, and share it with the team." if up else f"Look at the cases of {g['group']} together before judging: the mix of cases may differ."), text, [i], .45 + .3 * size, g["ids"]))
    if "diagnostic" in A["goals"] and A["tests"] and not A["gaps"]:
        put("diagnostic", f"None of {A['tests']} comparisons between groups shows a reliable difference in win, conversion, acceptance or completion rate.", {"tests": A["tests"]}, "medium", f"Only groups with at least {LEAST} records can be tested.")
    if A["reasons"]:
        r = A["reasons"]
        n = dict(r["counts"])[str(r["top"])]
        text = f"{r['top']} is the most often stated reason for lost deals ({n} of {r['total']})."
        i = put("diagnostic", text, {"count": n, "lost": r["total"], "reasons": dict(r["counts"])}, "high" if n >= LEAST else "medium", "This is what was written in the CRM, which may not be the whole story.")
        add("cause", "opportunities", f"Deals are most often lost for: {r['top']}", text, "It is the clearest stated reason for lost income.", "fact", .45 + .3 * n / r["total"], [i], {str(k): v for k, v in r["counts"][:4]}, r["ids"], "This is what was written in the CRM, which may not be the whole story.", parts=r["counts"][:12])
    for d in A["deal_size"]:
        sure = d["p"] < .05
        text = f"The middle won deal is {amount(d['won'], d['currency'])} and the middle lost deal {amount(d['lost'], d['currency'])}."
        i = put("diagnostic", text + ("" if sure else " The difference may be chance."), {k: d[k] for k in ("won", "lost", "n_won", "n_lost", "p")}, "high" if sure else "low", "Mann-Whitney test. Size may go together with other things that decide a deal.")
        if sure:
            add("cause", "opportunities", f"{'Larger' if d['lost'] > d['won'] else 'Smaller'} deals are lost more often", text, "It may show which deals need more support.", "possible", .5, [i], {"Won": amount(d["won"], d["currency"]), "Lost": amount(d["lost"], d["currency"])}, (), "Deal size may go together with other things that decide a deal.")

    for f in A["forecasts"]:
        cur, weak = f["currency"], f["skill"] <= 0 or f["error"] >= .25
        n, total = len(f["periods"]), sum(f["forecast"])
        show = amount if cur else lambda x, _=None: f"{round(x):,}"
        text = (f"{f['name']}: about {show(total, cur)} expected over the next {plural(n, f['word'])}, against {amount(f['last'], cur)} in the last {n}. "
                f"{f['periods'][0]} should land between {show(f['low'][0], cur)} and {show(f['high'][0], cur)}.")
        note = "Assumes that recent patterns continue; the range covers about 80% of past errors." + (" No method clearly beat repeating the last value." if f["skill"] <= 0 else "") + (f" Past forecasts missed by {100 * f['error']:.0f}% on average." if f["error"] >= .25 else "")
        i = put("predictive", text, {"forecast": total, "last": f["last"], "next": f["forecast"][0], "low": f["low"][0], "high": f["high"][0], "error": f["error"], "tests": f["tests"], "method": f["method"]}, "low" if weak else "medium", note)
        add("prediction", f["section"], f"What to expect: {low(f['name'])}", text, "It helps to plan people, stock and money.", "forecast", .2 if weak else .55, [i],
            {f["periods"][0]: f"{show(f['low'][0], cur)} to {show(f['high'][0], cur)}", "Method": f["method"], "Tests on past data": f["tests"]}, (), note, metric=f["metric"])

    for x in A["issues"]:
        share = x.get("share", x["count"] / x["base"] if x["base"] else 0)
        money = "; ".join(amount(v, c) for c, v in x["amount"].items() if v)
        text = x["text"] + (f" Together they are worth {money}." if money and not x["id"].startswith("concentration") else "")
        i = put("diagnostic" if x["kind"] == "problem" else "descriptive", text, {"count": x["count"], "base": x["base"], "share": share, "amounts": x["amount"]}, "high", None)
        weight = {"problem": .95, "opportunity": .75, "finding": .4}[x["kind"]] * (.45 + .55 * share) * min(1, .6 + x["count"] / 25)
        ev = {"Records": f"{x['count']:,}"} if x["id"].startswith("concentration") else {"Records": f"{x['count']:,} of {x['base']:,}"}
        add(x["kind"], x["section"], x["text"].split(". Most")[0].rstrip("."), text, x["why"], "fact", weight, [i], ev | ({"Worth": money} if money else {}), x["ids"], "", issue=x["id"])
        acts.append((x["section"], x["action"], text + " " + x["why"], [i], weight, x["ids"]))

    if "prescriptive" in A["goals"]:
        for sec, act, why, ids, score, recs in sorted(acts, key=lambda a: -a[4])[:12]:
            i = put("prescriptive", hide(act), {"records": len(recs), "based_on": ids}, "high", f"Because: {hide(why)}")
            add("recommendation", sec, act.rstrip("."), why, "It follows directly from a finding.", "suggestion", score * .8, ids + [i], {"Records": f"{len(recs):,}"}, recs, "The effect cannot be calculated from these data. Try it on a small part first.")
    out.sort(key=lambda x: -x["score"])
    top, used = [], set()
    for x in out:                                      # the Overview shows three insights from different sections
        if len(top) < 3 and x["kind"] != "recommendation" and x["section"] not in used and x["score"] >= .3:
            top.append(x)
            used.add(x["section"])
    for n, x in enumerate(out):
        x["id"], x["top"] = f"i{n + 1}", any(x is y for y in top)
        x["status_text"] = STATUS[x["status"]]
    return out
