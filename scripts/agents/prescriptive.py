from pacore import *

META = {"id": "prescriptive", "title": "Prescriptive Agent", "tier": "specialized", "stage": "prescriptive",
        "after": ["cleaner", "explorer", "descriptive", "*"], "does": "Turns findings into sized candidate actions with their assumptions."}


def applies(p, cfg):
    ok = "prescriptive" in cfg["goals"]
    return ok, "You want recommendations" if ok else "Not among the goals"


def run(ctx):
    R, t = ctx.results, ctx.target
    acts = []
    def add(action, why, refs, size, assume, test):
        acts.append({"action": action, "why": why, "based_on": refs, "size": size, "assumes": assume, "how_to_check": test})
    by = lambda a, pre="": [f for f in R.get(a, {}).get("findings", []) if pre in f["statement"]]
    total = R.get("descriptive", {}).get("data", {}).get("totals", {}).get(t, {})
    options, none = [], "Scenarios need a main measure that adds up to a positive total" + (f"; {t} is an average or a share" if t and total.get("agg") == "mean" else "")
    if total.get("agg") == "sum" and total.get("value", 0) > 0:
        options = []
        for d, seg in R["descriptive"]["data"]["segments"].items():
            seg = {k: v for k, v in seg.items() if k != MISSED and v["count"] >= max(20, .02 * total["rows"])}
            if len(seg) < 3:
                continue
            avg = sum(v["sum"] for v in seg.values()) / sum(v["count"] for v in seg.values())
            k = max(seg, key=lambda k: (avg - seg[k]["mean"]) * seg[k]["count"])
            gap = (avg - seg[k]["mean"]) * seg[k]["count"]
            if seg[k]["mean"] < .5 * avg:      # e.g. cheap accessories next to laptops: a different kind of row, not a gap to close
                continue
            if gap > .01 * total["value"]:
                options.append({"dim": d, "segment": k, "rows": seg[k]["count"], "mean": seg[k]["mean"], "overall": avg, "gap": gap, "share": gap / total["value"]})
        options.sort(key=lambda x: -x["gap"])
        best = [options[0][x] for x in ("gap", "dim", "segment", "mean", "overall")] if options else None
        if not options:
            none = f"No group with enough rows sits far enough below the average {t} to size a gap (more than 1% of the total)"
        if best:
            gap, d, k, m, avg = best
            fid = ctx.finding(f"{d} = {k} averages {fmt(m)} {t} per row against {fmt(avg)} overall. Closing that gap would be worth up to {fmt(gap)}, "
                              f"{pct(gap / total['value'])} of the total.", {"segment": k, "mean": m, "overall": avg, "gap": gap, "share": gap / total["value"]},
                              "low", "An upper limit, not a forecast: the group may differ for good reasons.", "prescriptive")
            add(f"Find out why {d} = {k} is below average, and pilot a fix there first", "Largest gap to the average", [fid],
                f"Up to {fmt(gap)}", "The gap can be influenced and is not caused by a different product or customer mix",
                f"Run the change in part of {k} and compare with the rest")
    for f in [x for x in by("diagnostic") if "net_change" in x["evidence"]][:1]:
        e = f["evidence"]
        bad = e.get("net_change", 0) < 0
        add(f"{'Investigate the decline in' if bad else 'Learn from the growth in'} {e.get('dimension')} = {e.get('lead')}",
            "It is the largest source of the recent change", [f["id"]], fmt(abs(e.get("lead_change", 0))),
            f"A {'lower' if bad else 'higher'} {t} is {'bad' if bad else 'good'}", "Ask the owners what changed, and match it to dates in the data")
    q = R.get("customer", {}).get("data", {}).get("quiet")
    if q:
        add(f"Contact the {q['count']} regular customers who have gone quiet, highest value first", "They used to buy often",
            [f["id"] for f in by("customer", "gone quiet")], f"They spent {fmt(q['past_value'])} in the past",
            "Some of them can be won back", "Hold back a random part of the list and compare return rates")
    for f in by("experiment"):
        e = f["evidence"]
        act = f"Roll out {e['group']}" if e["clear"] and e["difference"] > 0 else f"Do not roll out {e['group']}" if e["clear"] else \
            f"Keep testing {e['group']}, or accept that any effect is small"
        add(act, "Test result", [f["id"]], f"{fmt(e['difference'])} per row (likely {fmt(e['low'])} to {fmt(e['high'])})",
            f"Higher {ctx.target} is better and groups were random", "Track the same measure after the decision")
    m = R.get("modeler", {})
    if m.get("data", {}).get("useful") and "auc" in m["data"]:
        add(f"Use the {t} ranking to decide who to look at first", "The model finds likely cases much faster than chance",
            [f["id"] for f in m["findings"][:1]], f"{fmt(m['data'].get('lift'))} times the average rate in the top 10%",
            "New rows resemble past ones", "Compare actual rates in the top 10% each month")
    fc = by("forecaster")[:1]
    if fc and fc[0]["strength"] != "low":
        e = fc[0]["evidence"]
        add("Plan for the forecast range, not only its midpoint", "Past errors show how far off it can be", [fc[0]["id"]],
            f"{fmt(e['next_low'])} to {fmt(e['next_high'])} next period", "No major change in conditions", "Update every period and track the error")
    for a in ("explorer", "cleaner"):
        for f in [x for x in R.get(a, {}).get("findings", []) if x["stage"] == "quality"][:1]:
            add("Fix this data issue at the source: " + f["statement"], "It limits how far results can be trusted", [f["id"]], "Not sized",
                "The source system can be changed", "Re-run this analysis and compare the data quality section")
    ctx.out["data"] = {"actions": acts, "options": options, "total": total.get("value"), "no_options": None if options else none}
    if acts:
        ctx.table("Candidate actions", ["Action", "Based on", "Size", "Assumes", "How to check"],
                  [[x["action"], ", ".join(x["based_on"]), x["size"], x["assumes"], x["how_to_check"]] for x in acts])
