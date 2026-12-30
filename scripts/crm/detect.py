"""Suggests which CRM section a table is and what its columns mean. Unclear matches become questions."""
import re

from pacore import lab, tokens
from crm.schema import CURRENCY_CODES, CURRENCY_SIGN, SECTIONS, SHARED_SIGNS, STATUS, WORDS

CODE = re.compile(rf"(?<![A-Za-z])({CURRENCY_CODES})(?![A-Za-z])", re.I)
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
norm = lambda s: " ".join(tokens(s))
words = lambda s: set(filter(None, s.split("|")))
status_word = lambda v: " ".join(str(v).split()).casefold()


def parse(raw, column):
    """Turns {'section': 'leads', 'field.Owner': 'owner', ...} into options. Raises ValueError with a readable reason."""
    o = {"fields": {}, "statuses": {}, "links": {}}
    for key, val in raw.items():
        head, _, tail = key.partition(".")
        if head == "section":
            o["sections"] = [] if val == "none" else [x.strip() for x in val.split(",") if x.strip()]
            for s in o["sections"]:
                if s not in SECTIONS:
                    raise ValueError(f"no CRM section called {s!r}; choose from {', '.join(SECTIONS)} or none")
        elif head == "field":
            sec, _, f = val.rpartition(".")
            if val != "none" and not any(f in d["fields"] for s, d in SECTIONS.items() if sec in ("", s)):
                raise ValueError(f"no CRM field called {val!r}; see references/crm.md")
            o["fields"][column(tail)] = val
        elif head == "status":
            pairs = [x.split(">", 1) for x in val.split(";") if ">" in x]
            known = {s for m in STATUS.values() for s in m}
            if not pairs or any(b.strip() not in known for _, b in pairs):
                raise ValueError(f"write statuses as word>standard;word>standard, with standard one of {', '.join(sorted(known))}")
            o["statuses"][column(tail)] = {status_word(a): b.strip() for a, b in pairs}
        elif head == "link":
            sec, _, f = val.partition(".")
            if sec not in SECTIONS or f not in SECTIONS[sec]["fields"]:
                raise ValueError("write a link as section.field, such as customers.email")
            o["links"][column(tail)] = [sec, f]
        elif head == "currency":
            if not re.fullmatch(r"[A-Za-z]{3}", val):
                raise ValueError("currency needs a three-letter code such as JOD")
            o["currency"] = val.upper()
        elif head == "date":
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
                raise ValueError("write the report date as 2026-12-30")
            o["date"] = val
        elif head in ("idle_days", "lost_days"):
            if not val.isdigit() or int(val) < 1:
                raise ValueError(f"{head} needs a whole number above zero")
            o[head] = int(val)
        elif head in ("sales", "totals", "probability"):
            allowed = {"sales": ("confirmed",), "totals": ("add", "repeat"), "probability": ("fraction", "percent")}[head]
            if val not in allowed:
                raise ValueError(f"{head}: choose from {', '.join(allowed)}")
            o[head] = val
        elif head == "group":
            o["group"] = val
        else:
            raise ValueError(f"unknown CRM setting {head!r}; see references/commands.md")
    return o


def fits(kind, col, values):
    """Do the values look like this kind of field? An empty column fits anything."""
    if col["type"] == "empty":
        return True
    if kind == "date":
        return col["type"] == "date"
    if kind in ("amount", "percent", "number"):
        return col["type"] == "number"
    if kind == "email":
        return sum("@" in str(v) for v in values) >= .5 * len(values)
    if kind == "status":
        return len(values) <= 40
    return kind != "text" or col["type"] != "date"


def match(sec, columns, main):
    """{field: [(rank, column)]}, best first. Rank 0 is a name only this section uses, rank 1 a general name."""
    out = {}
    for f, (kind, own, general) in SECTIONS[sec]["fields"].items():
        hits = [(0, c) for c in columns if norm(c) in words(own)]
        if main:
            order = general.split("|")
            hits += sorted(((1, c) for c in columns if norm(c) in words(general)), key=lambda x: order.index(norm(x[1])))
        if hits:
            out[f] = hits
    return out


def choose(name, columns):
    """Main section and any others the table also holds."""
    main_score, main = 0, None
    for sec, d in SECTIONS.items():
        m = match(sec, columns, True)
        own = sum(h[0][0] == 0 for h in m.values())
        named = bool(set(tokens(name)) & {w for t in words(d["tables"]) for w in t.split() if " " not in t})
        if len(m) >= 2 and (own or named) and len(m) + 2 * own + 4 * named > main_score:
            main_score, main = len(m) + 2 * own + 4 * named, sec
    if not main:
        return []
    mine = {c for h in match(main, columns, True).values() for _, c in h}
    others = [s for s in SECTIONS if s != main and len({c for h in match(s, columns, False).values() for _, c in h} - mine) >= 2]
    return [main] + others


def propose(name, df, profile, o, raw=None, merged=()):
    """o: options from parse(). raw: function returning the unconverted table, used to look for currencies."""
    cols, questions = profile["columns"], []
    ask = lambda text, fix, *fields: questions.append({"text": text, "fix": fix, "fields": [list(f) for f in fields]})
    names = [c for c in df.columns if o["fields"].get(c) != "none"]
    values = {c: [v for v in df[c].dropna().map(lab).unique()[:400]] for c in names}
    secs = o["sections"] if "sections" in o else choose(name, names)
    out, used = {}, set()
    for i, sec in enumerate(secs):
        fields, M = {}, match(sec, names, i == 0)
        if i:                                       # contact details and ownership describe every section in the row
            for f, hits in match(sec, names, True).items():
                if f in ("email", "phone", "owner", "currency", "industry", "company", "source", "gender") and f not in M:
                    M[f] = hits
        for f, hits in M.items():
            kind = SECTIONS[sec]["fields"][f][0]
            best = [c for r, c in hits if r == hits[0][0]]
            good = [c for c in best if fits(kind, cols[c], values[c])]
            if len(good) > 1 and kind in ("date", "amount", "status") and not any(o["fields"].get(c) in (f, f"{sec}.{f}") for c in good):
                ask(f"{' and '.join(good)} could both be the {f} of {SECTIONS[sec]['title'].lower()}. Which one is it?", f"crm.field.{good[0]}={f}", (sec, f))
            elif good:
                fields[f] = good[0]
            else:
                ask(f"{best[0]} sounds like the {f} of {SECTIONS[sec]['title'].lower()}, but its values do not look like it. What does it hold?", f"crm.field.{best[0]}={f}", (sec, f))
        for c, target in o["fields"].items():
            s, _, f = target.rpartition(".")
            if c in names and s in ("", sec) and f in SECTIONS[sec]["fields"] and (s or i == 0 or f not in SECTIONS[secs[0]]["fields"]):
                fields = {k: v for k, v in fields.items() if v != c}
                fields[f] = c
                questions = [q for q in questions if [sec, f] not in q["fields"]]
        entry = {"fields": fields, "statuses": {}}
        if "status" in fields:
            c, mine = fields["status"], o["statuses"].get(fields["status"], {})
            known = {**WORDS[sec], **{k: v for k, v in mine.items() if v in STATUS[sec]}}
            for v in values[c]:
                if status_word(v) in known:
                    entry["statuses"][status_word(v)] = known[status_word(v)]
            new = [v for v in values[c] if status_word(v) not in known and v not in merged]
            if new:
                ask(f"What do these {SECTIONS[sec]['one']} statuses mean: {', '.join(map(str, new[:8]))}? Choose from {', '.join(STATUS[sec])}.",
                    f"crm.status.{c}=" + ";".join(f"{v}>?" for v in new[:8]), (sec, "status"))
        elif sec == "sales" and o.get("sales") != "confirmed":
            ask("The sales have no status column. Are all of them confirmed sales?", "crm.sales=confirmed", ("sales", "status"))
        if "probability" in fields and "probability" not in o:
            p = df[fields["probability"]].dropna().astype(float)
            if len(p) and (p.isin([0, 1]).all() or (p.max() > 1 and p.between(0, 1, inclusive="neither").any())):
                ask(f"Is {fields['probability']} written from 0 to 1 or from 0 to 100?", "crm.probability=percent", (sec, "probability"))
        out[sec] = entry
        used |= set(fields.values())
    money = [(s, f, e["fields"][f]) for s, e in out.items() for f in ("amount", "budget") if f in e["fields"]]
    if money and raw is not None and "currency" not in o:
        t = raw()
        for s, f, c in money:
            if f == "amount" and currencies(t, c, out[s]["fields"].get("currency"), None).isna().loc[t[c].notna()].any():
                ask(f"Which currency are the amounts in {c}? Some or all do not say.", "crm.currency=JOD", (s, "amount"))
    if out:
        main = next(iter(out))
        for c in names:
            v = values[c]
            if c in used or not v or cols[c]["type"] != "text":
                continue
            if "email" in SECTIONS[main]["fields"] and "email" not in out[main]["fields"] and sum(bool(EMAIL.match(str(x))) for x in v) >= .8 * len(v):
                ask(f"{c} holds email addresses. Is it the email of the {SECTIONS[main]['one']}?", f"crm.field.{c}=email", (main, "email"))
            elif "status" not in out[main]["fields"] and 2 <= len(v) <= 40 and sum(status_word(x) in WORDS[main] for x in v) >= .8 * len(v):
                ask(f"{c} looks like the {SECTIONS[main]['one']} status. Is it?", f"crm.field.{c}=status", (main, "status"))
    return {"sections": out, "questions": questions, "unknown": [c for c in names if c not in used] if out else [], "options": o}


def currencies(raw, amount, currency, default):
    """Currency of each row as a code, or None. Order: currency column, the value itself, the column name, the user's answer."""
    def read(v):
        t = str(v)
        m = CODE.search(t)
        return m[1].upper() if m else next((c for s, c in CURRENCY_SIGN.items() if s in t), None)
    out = raw[amount].map(read, na_action="ignore").astype(object)
    if currency:
        own = raw[currency].map(read, na_action="ignore").astype(object)
        out = own.where(own.notna(), out)
    m = CODE.search(str(amount).replace("_", " "))
    fall = m[1].upper() if m else default
    out = out.where(out.notna(), None)
    return out.where(out.notna() | raw[amount].isna(), fall) if fall else out
