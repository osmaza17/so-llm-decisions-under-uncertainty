"""Paths and small helpers that every script shares."""
import csv
import hashlib
import importlib.util
import io
import json
import math
import os
import sys
import unicodedata
from pathlib import Path

import yaml

sys.stdout.reconfigure(encoding="utf-8")  # the names of the members have accents

ROOT = Path(os.environ.get("SO_ROOT", Path(__file__).resolve().parent.parent))  # the tests use a copy
BENCHMARK, PROTOCOL, RUNS = ROOT / "Benchmark", ROOT / "Protocol", ROOT / "Runs"
DATA_FILES = ["data.json", "cases.csv", "sample.csv"]  # what the LLM and its program see, with description.md
CARD_FILES = ["description.md", *DATA_FILES, "answer_keys.json", "reference.tex", "reference.py"]
MODEL_FIELDS = ["id", "class", "origin", "sense", "checks", "promises", "allowed_violation"]  # what the checks depend on
MEMBERS = ["Mohammed Yassine Bihi", "Pierre Simon", "Óscar Martínez Zamora"]
TOLERANCE = 1e-4  # one tolerance for every card: a limit is kept if it is exceeded by at most TOLERANCE * max(1, abs(limit))


def problems():
    return sorted(p for p in BENCHMARK.glob("P*_*") if p.is_dir())


def card(pid):
    found = sorted(BENCHMARK.glob(f"{pid}_*"))
    if len(found) != 1:
        raise SystemExit(f"{pid}: {len(found)} folders found in {BENCHMARK}")
    return found[0]


def metadata(folder):
    return yaml.safe_load((folder / "metadata.yaml").read_text(encoding="utf-8"))


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_text(path, text):
    """Write everything to a second file and then replace, so an error never leaves a file empty or cut."""
    temporary = Path(f"{path}.tmp")
    temporary.write_bytes(text.encode("utf-8", "replace"))  # an LLM can return half a character
    os.replace(temporary, path)


def write_json(path, value):
    write_text(path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def has_answer(run):
    """An empty file is not an answer. When the LLM returned no text, run_llms.py writes a line that says so."""
    return (run / "answer.md").exists() and (run / "answer.md").stat().st_size > 0


def reference(folder):
    spec = importlib.util.spec_from_file_location(f"reference_{folder.name}", folder / "reference.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def member(name):
    """The member with this name, written with or without accents and capitals, or None."""
    plain = lambda t: " ".join("".join(c for c in unicodedata.normalize("NFKD", str(t)) if not unicodedata.combining(c)).casefold().split())
    return next((m for m in MEMBERS if plain(m) == plain(name)), None)


def sha256(path):
    # Text with LF, so that the same file gives the same hash on Windows and on Linux.
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def fingerprint(folder):
    """What a check of the reference depends on."""
    meta = metadata(folder)
    return {name: sha256(folder / name) for name in CARD_FILES if (folder / name).exists()} | \
        {"metadata.yaml": digest({k: meta.get(k) for k in MODEL_FIELDS})}


def signature(folder):
    """What a member signs: the files and all the metadata, except the signatures."""
    meta = {k: v for k, v in metadata(folder).items() if k != "reviewed_by"}
    return digest([fingerprint(folder), meta])[:16]


def gain(sense, new, old):
    """How much better new is than old: positive is better."""
    return new - old if sense == "max" else old - new


def tolerance(*values):
    return 1e-6 + 1e-4 * max(abs(v) for v in values)  # above the MIP gap of a solver, below the 1 % of a match


def decision_problem(decision, keys):
    """Why a decision does not have the form that answer_keys.json asks, or None."""
    if not isinstance(decision, dict) or set(decision) != set(keys):
        return "the keys are not those of answer_keys.json"
    for name, rule in keys.items():
        value = decision[name]
        if rule["type"] == "choice":
            if option(value, rule["options"]) is None:
                return f"{name}: {value!r} is not an option"
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return f"{name}: {value!r} is not a finite number"
        if rule["type"] == "integer" and abs(value - round(value)) > TOLERANCE:
            return f"{name}: {value} is not whole"
        top = rule.get("max", math.inf)
        if value < rule["min"] - TOLERANCE * max(1, abs(rule["min"])) or value > top and value - top > TOLERANCE * max(1, abs(top)):
            return f"{name}: {value} is out of its range"
    return None


def option(value, options):
    """The option that the value is, with the tolerance if it is a number, or None."""
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    return next((o for o in options if o == value and number(o) == number(value) or
                 number(o) and number(value) and abs(o - value) <= TOLERANCE * max(1, abs(o))), None)


def clean(decision, keys):
    """Whole numbers as integers, and nothing out of its range by a rounding."""
    out = {}
    for k, rule in keys.items():
        v = decision[k]
        if rule["type"] == "choice":
            v = option(v, rule["options"])
        else:
            v = min(max(int(round(v)) if rule["type"] == "integer" else v, rule["min"]), rule.get("max", math.inf))
        out[k] = v
    return out


def same_decision(a, b):
    return all(abs(a[k] - b[k]) <= 1e-4 * max(1, abs(b[k])) if isinstance(b[k], (int, float)) and isinstance(a[k], (int, float))
               else a[k] == b[k] for k in b)


def write_csv(path, rows, fields):
    f = io.StringIO()
    writer = csv.DictWriter(f, fields)
    writer.writeheader()
    writer.writerows(rows)
    write_text(path, f.getvalue())
