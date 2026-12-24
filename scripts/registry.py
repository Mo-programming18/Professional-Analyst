"""Finds analysis agents. An agent is one .py file with META, applies() and run().
Built-in agents live in scripts/agents; per-run ones in <run>/custom_agents."""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent


def discover(run_dir=None):
    found, folders = {}, [HERE / "agents"]
    if run_dir:
        folders.append(Path(run_dir) / "custom_agents")
    for folder in folders:
        for f in sorted(folder.glob("*.py")) if folder.is_dir() else []:
            if f.name.startswith("_"):
                continue
            spec = importlib.util.spec_from_file_location(f"pa_agent_{f.stem}", f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            for need in ("META", "applies", "run"):
                if not hasattr(mod, need):
                    raise SystemExit(f"{f}: an agent file must define {need}. See references/extending.md")
            mod.META.setdefault("tier", "custom")
            mod.META.setdefault("after", ["cleaner"])
            mod.META.setdefault("stage", "descriptive")
            found[mod.META["id"]] = mod
    return found


def dependencies(ids, agents):
    """'*' in META['after'] means: every selected agent that does not itself wait for '*'."""
    free = [i for i in ids if "*" not in agents[i].META["after"]]
    out = {}
    for i in ids:
        a = agents[i].META["after"]
        want = set(a) | (set(free) if "*" in a else set())
        out[i] = sorted(d for d in want if d in ids and d != i)
    return out
