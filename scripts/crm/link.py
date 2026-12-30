"""Connects records between sections. Exact IDs link by themselves; everything else needs the user's approval."""
import re

from crm.schema import SECTIONS

LEAST = .5      # share of filled values that must match before an ID column is trusted


def refs(sec):
    return {f: k[0].partition(":")[2] for f, k in SECTIONS[sec]["fields"].items() if k[0].startswith("ref:")}


def plain(field, v):
    return v.strip().casefold() if field in ("email", "name") else re.sub(r"\D", "", v) if field == "phone" else v


def targets(f, field, doubtful):
    """{value: key} for values that point to exactly one record, and the values that point to several."""
    one, many = {}, set(doubtful) if field == "id" else set()
    s = f["_key"] if field == "id" else f[field]
    for v, k in zip(s, f["_key"]):
        if isinstance(v, str) and (p := plain(field, v)):
            if p in one and one[p] != k:
                many.add(p)
            one[p] = k
    return {v: k for v, k in one.items() if v not in many}, many


def connect(frames, conflicts, approved):
    """approved: {(section, field): (target section, target field)}. Adds <ref>_key columns; returns (links, questions)."""
    links, questions = [], []
    doubt = lambda sec: {c["id"] for c in conflicts if c["section"] == sec and c["field"] == "name"}
    for sec, f in frames.items():
        for ref, to in refs(sec).items():
            if to not in frames:
                continue
            f[ref + "_key"] = None
            ways = [(ref, "id", False)] if ref in f else []
            ways += [(a, tf, True) for (s, a), (t, tf) in approved.items() if s == sec and t == to and a in f]
            for field, tfield, agreed in ways:
                one, many = targets(frames[to], tfield, doubt(to))
                v = f[field].map(lambda x: plain(tfield, x) or None, na_action="ignore")
                hit, unsure = v.map(lambda x: one.get(x), na_action="ignore"), v.isin(many)
                if tfield == "name":                  # a name must be unique on both sides
                    unsure |= v.notna() & v.duplicated(keep=False)
                    hit = hit.mask(unsure, None)
                filled, matched = int(v.notna().sum()), int(hit.notna().sum())
                used = agreed or (filled > 0 and matched >= LEAST * filled)
                links.append({"from": sec, "to": to, "ref": ref, "by": field, "matched": matched, "ambiguous": int(unsure.sum()),
                              "unmatched": filled - matched - int(unsure.sum()), "empty": len(f) - filled, "used": used})
                if used:
                    f[ref + "_key"] = f[ref + "_key"].where(f[ref + "_key"].notna(), hit).astype(object)
                    f[ref + "_key"] = f[ref + "_key"].where(f[ref + "_key"].notna(), None)
                elif filled:
                    questions.append({"text": f"Only {matched} of {filled} {ref} values in {SECTIONS[sec]['title'].lower()} match a {SECTIONS[to]['one']} ID, so they are not linked. "
                                              "Do these tables belong together?", "fix": None, "fields": [[sec, ref]]})
            if f[ref + "_key"].isna().all():
                for x in ("email", "phone"):
                    if x in f and x in frames[to] and (sec, x) not in approved:
                        one, _ = targets(frames[to], x, ())
                        n = int(f[x].map(lambda v: plain(x, v) in one, na_action="ignore").eq(True).sum())
                        if n:
                            questions.append({"text": f"{n} record(s) in {SECTIONS[sec]['title'].lower()} share {"an email" if x == "email" else "a phone"} with a {SECTIONS[to]['one']}. Link them?",
                                              "fix": f"crm.link.{x}={to}.{x}", "fields": [[sec, ref]]})
                            break
    return links, questions
