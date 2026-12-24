"""Reads SPSS files (.sav, .zsav, .por) with their metadata, and writes them back intact.
The raw codes are never altered: labels and missing-value rules are applied to a copy."""
import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

EXTS = {".sav", ".zsav", ".por"}
LEVELS = ("nominal", "ordinal", "scale")


def _lib():
    try:
        import pyreadstat
        return pyreadstat
    except ImportError:
        raise ValueError("Reading SPSS files needs pyreadstat. Install it with: python -m pip install pyreadstat")


def read(path, encoding=None):
    """(raw codes, metadata). User-missing codes stay in the data so that they can be counted."""
    lib, por = _lib(), Path(path).suffix.lower() == ".por"
    try:
        df, m = lib.read_por(str(path)) if por else lib.read_sav(str(path), user_missing=True, encoding=encoding)
    except lib.ReadstatError as e:
        raise ValueError(f"not a readable SPSS file ({e})")
    var = {}
    for c in df.columns:
        level = (m.variable_measure or {}).get(c)
        vals = (m.variable_value_labels or {}).get(c) or {}
        var[c] = {"label": (m.column_names_to_labels or {}).get(c) or "", "level": level if level in LEVELS else None,
                  "format": (m.original_variable_types or {}).get(c) or "", "values": [[k, str(v)] for k, v in sorted(vals.items(), key=lambda x: (isinstance(x[0], str), x[0]))],
                  "missing": [{"lo": r["lo"], "hi": r["hi"]} for r in (m.missing_ranges or {}).get(c, [])]}
    notes = [m.notes] if isinstance(m.notes, str) else list(m.notes or [])
    return df, {"file_label": m.file_label or "", "notes": notes, "encoding": m.file_encoding, "variables": var}


def missing_mask(s, rules):
    mask = pd.Series(False, index=s.index)
    for r in rules:
        for kind in (str, (int, float)):
            if isinstance(r["lo"], kind):
                ok = s.map(lambda v: isinstance(v, kind) and not (isinstance(v, float) and np.isnan(v))).astype(bool)
                if ok.any():
                    v = s[ok].str.rstrip() if kind is str else s[ok].astype(float)
                    mask[v.index[(v >= r["lo"]) & (v <= r["hi"])]] = True
    return mask


def code(k):
    return str(int(k)) if isinstance(k, float) and k.is_integer() else str(k)


def readable(s, v, level):
    """One column ready for analysis: (series, forced type or None, info). Codes become their labels
    unless the variable is a scale, where the number itself is the measurement."""
    names = {k: t for k, t in v["values"]}
    info = {"label": v["label"], "level": level, "values": v["values"], "missing_rules": v["missing"]}
    bad = missing_mask(s, v["missing"])
    if bad.any():
        info["user_missing"] = {names.get(k, code(k)) + (f" ({code(k)})" if k in names else ""): int(n) for k, n in s[bad].value_counts().items()}
        s = s.where(~bad)
    kinds = {type(x) for x in s.dropna()}
    if dt.time in kinds:
        info["role"] = "measure"
        return s.map(lambda x: x.hour + x.minute / 60 + x.second / 3600, na_action="ignore").astype(float), "number", {**info, "unit": " h"}
    present = [x for x in s.dropna().unique()]
    plain = [x for x in present if x not in names]
    numeric = pd.api.types.is_numeric_dtype(s)
    if numeric and (level == "scale" or not names or (level is None and len(plain) > len(present) / 2)):
        if level in ("nominal", "ordinal"):
            info["role"] = "id" if len(present) > .95 * s.notna().sum() and len(present) > 20 else "category"
            if level == "ordinal":
                info["order"] = [code(float(x)) for x in sorted(present)]
        elif level == "scale":
            info["role"] = "measure"
        return s, "number", info
    if names:
        twice = {t for t in names.values() if list(names.values()).count(t) > 1}
        text = {k: f"{t} ({code(k)})" if t in twice else t for k, t in names.items()}
        valid = [k for k in names if not missing_mask(pd.Series([k], dtype=object), v["missing"]).iloc[0]]
        extra = sorted(plain, key=str)
        if extra:
            info["unlabelled"] = [code(x) for x in extra[:5]]
        info["order"] = [text[k] for k in valid] + [code(x) for x in extra]
        s = s.map(lambda x: text.get(x, code(x)), na_action="ignore").astype(object)
        yes_no = {x.lower() for x in s.dropna().unique()} == {"yes", "no"}
        return s, None if yes_no else "text", {**info, "labelled": True}
    return s, None, info


def write(path, df, meta):
    """Raw codes plus every label, level, format and missing rule, as a new .sav file."""
    V = {c: v for c, v in meta["variables"].items() if c in df}
    dated = {c for c in df if df[c].map(lambda x: isinstance(x, (dt.date, dt.time)), na_action="ignore").fillna(False).any()}
    _lib().write_sav(df, str(path), file_label=meta["file_label"], column_labels={c: v["label"] for c, v in V.items()}, note=meta["notes"] or None,
                     variable_value_labels={c: {k: t for k, t in v["values"]} for c, v in V.items() if v["values"]},
                     missing_ranges={c: v["missing"] for c, v in V.items() if v["missing"]},
                     variable_measure={c: v["level"] for c, v in V.items() if v["level"]},
                     variable_format={c: v["format"] for c, v in V.items() if v["format"] and c not in dated})


def same_meta(a, b):
    """Names of variables whose metadata differ between two files."""
    A, B = a["variables"], b["variables"]
    keys = ("label", "values", "missing", "level")
    return [c for c in A if c not in B or any(A[c][k] != B[c][k] for k in keys if not (k == "level" and A[c][k] is None))]


def dictionary(meta):
    """Rows for a data dictionary table."""
    span = lambda r: code(r["lo"]) if r["lo"] == r["hi"] else f"{code(r['lo'])} to {code(r['hi'])}"
    return [[c, v["label"], v["level"] or "not set", "; ".join(f"{code(k)} = {t}" for k, t in v["values"][:30]) + (" ..." if len(v["values"]) > 30 else ""),
             ", ".join(map(span, v["missing"])), v["format"]] for c, v in meta["variables"].items()]
