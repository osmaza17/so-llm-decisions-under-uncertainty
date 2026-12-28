"""Score every answer of Runs/ by running its program, and write three tables.

    python Code/score.py

- scoring_sheet.csv: one row per run. It is written again each time, so nobody edits it. The scores by hand come from Blind/.
- summary.csv: the metrics and the error codes by model, prompt, class and origin. The repeats of a combination are averaged first,
  so a problem with three repeats does not count three times.
- repeats.csv: how much the answers change between the repeats of a combination.

The program of an LLM runs in another process, in a temporary folder with only the data of the card, with a time limit
and without our environment variables. This is not a sandbox: read a program before you run it if you do not trust it.
"""
import datetime
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import blind
import common
import freeze
from check_reference import check_inputs, check_violation

MATCH = 0.01
BETTER = 0.001  # a decision that beats our reference by more than 0.1 % says that the reference is wrong
FIELDS = ["run", "problem", "class", "origin", "model", "model_reported", "effort", "prompt", "repeat", "date", "finish_reason", "state", "executes", "why_not",
          "block", "objective", "gap", "match", "decision", "decision_state", "regret", "suggested_codes", *blind.ITEMS, "structural", "error_codes", "by_hand", "notes"]


def programs(answer):
    """The Python blocks. A block inside a list is indented, and we remove that indentation.
    Without any, the blocks with no language that are valid Python and print something."""
    found = []
    pattern = r"^([ \t]*)(`{3,}|~{3,})[ \t]*([\w+.-]*)[^\n]*\n(.*?)^[ \t]*\2[ \t]*$"
    for indent, _, language, body in re.findall(pattern, answer.replace("\r\n", "\n"), re.S | re.M):
        text = "\n".join(line[len(indent):] if line.startswith(indent) else line.lstrip() for line in body.split("\n"))
        found.append((language.lower(), text))
    return [t for l, t in found if l in ("python", "python3", "py")] or [t for l, t in found if not l and "print(" in t and is_python(t)]


def is_python(text):
    try:
        compile(text, "answer", "exec")
        return True
    except (SyntaxError, ValueError):
        return False


def parse(text):
    """The objective and the decision of a JSON text, or None."""
    try:
        value = json.loads(text)
        objective = value["objective"]
        if isinstance(objective, bool) or not isinstance(objective, (int, float)) or not math.isfinite(objective):
            return None
        return {"objective": objective, "decision": value["decision"]}
    except (ValueError, KeyError, TypeError):
        return None


def execute(code, card, timeout):
    """Run the program apart. Returns (result, reason of the failure)."""
    with tempfile.TemporaryDirectory(prefix="so_run_", ignore_cleanup_errors=True) as tmp:
        for name in common.DATA_FILES:
            if (card / name).exists():
                shutil.copy(card / name, tmp)
        (Path(tmp) / "answer.py").write_text(code, encoding="utf-8")
        keep = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "GRB_LICENSE_FILE", "GUROBI_HOME", "NUMBER_OF_PROCESSORS")
        env = {k: v for k, v in os.environ.items() if k.upper() in keep} | {"PYTHONUTF8": "1"}
        try:
            done = subprocess.run([sys.executable, "-I", "-X", "utf8", "answer.py"], cwd=tmp, env=env, timeout=timeout,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return None, f"time limit of {timeout} s"
    if done.returncode:
        return None, (done.stderr.strip().splitlines() or [f"exit code {done.returncode}"])[-1][:200]
    lines = done.stdout.strip().splitlines()
    result = parse(lines[-1]) if lines else None
    return result, None if result else "the last line is not the JSON that we ask for"


def run_programs(texts, card, timeout):
    """One program is what we ask. With several blocks: the last one, then all of them joined, then the others from the end."""
    if not texts:
        return None, "no python program", ""
    tries = [("last", texts[-1])]
    if len(texts) > 1:
        tries += [("all joined", "\n".join(texts))] + [(str(i + 1), texts[i]) for i in range(len(texts) - 2, -1, -1)]
    first_reason = None
    for name, code in tries:
        result, why = execute(code, card, timeout)
        if result:
            return result, None, "" if len(texts) == 1 else f"{name} of {len(texts)}"
        first_reason = first_reason or why
    return None, first_reason, ""


def score(answer, card, timeout):
    """Only what the program prints counts. The LLM could not run it, so numbers in its text would be guesses."""
    meta, keys = common.metadata(card), common.read_json(card / "answer_keys.json")
    results = common.read_json(card / "results.json")
    if not results["passed"] or results["inputs"] != check_inputs(card):
        raise ValueError("the reference has no valid check, run check_reference.py")
    best, codes = results["objective"], []
    used, why, block = run_programs(programs(answer), card, timeout)
    row = {"executes": "yes" if used else "no", "why_not": why or "", "block": block}
    if not used:
        return {**row, "suggested_codes": "E12"}
    gap = abs(used["objective"] - best) / abs(best)
    row.update(objective=used["objective"], gap=round(gap, 6), match="yes" if gap <= MATCH else "no", decision=json.dumps(used["decision"]))
    problem = common.decision_problem(used["decision"], keys)
    if problem:
        out_of_range = "out of its range" in problem
        row.update(decision_state="infeasible" if out_of_range else "wrong format", why_not=row["why_not"] or problem)
    else:
        ref = common.reference(card)
        data, decision = ref.load(card), common.clean(used["decision"], keys)
        value = ref.evaluate(decision, data)
        row["decision_state"] = "infeasible" if value is None else "allowed"
        if value is not None:
            regret = common.gain(meta["sense"], best, value) / abs(best)  # signed: negative says that our reference is not the best
            row["regret"] = round(regret, 6)
            if regret < -BETTER:
                row["why_not"] = "THE DECISION IS BETTER THAN OUR REFERENCE: check the reference"
        mean_plan = results["values"].get("mean_value_decision")
        if mean_plan and common.same_decision(decision, mean_plan) and not common.same_decision(decision, results["decision"]):
            codes.append("E1")
        if meta["class"] == "chance_constraint" and not check_violation(ref, data, meta, decision, draws=2000)[0]:
            codes.append("E6")
    if row["decision_state"] != "allowed":
        row["match"] = "no"
    return {**row, "suggested_codes": " ".join(codes)}


def run_problem(folder, info):
    """Why a run does not follow the protocol, or an empty text."""
    if not common.has_answer(folder):
        return "answer.md is empty"
    if not all(info.get(k) for k in ("model_reported", "effort", "date")):
        return "run.json has no exact model, no effort or no date"
    try:
        early = datetime.datetime.fromisoformat(info["date"]).replace(tzinfo=None) < datetime.datetime.fromisoformat(common.read_json(freeze.MANIFEST)["date"])
    except ValueError:
        return "the date of run.json is not like 2027-01-20T10:30:00"
    if early:
        return "the run is older than the freeze"
    text = (folder / "prompt.md").read_text(encoding="utf-8")
    if common.digest(text) != common.read_json(freeze.MANIFEST)["frozen"].get(f"{info['problem']} {info['prompt']} prompt"):
        return "prompt.md is not the frozen prompt"
    return ""


def mean(values):
    values = [v for v in values if v not in ("", None)]
    return round(sum(values) / len(values), 6) if values else ""


def combinations(rows):
    """The rows of each combination of problem, model and prompt."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["problem"], r["model"], r["prompt"]].append(r)
    return groups


def summary(rows):
    merged = []
    for group in combinations(rows).values():
        share = lambda test: sum(map(test, group)) / len(group)
        coded = [set(r["error_codes"].split()) - {"NONE"} for r in group if r["error_codes"]]
        merged.append({**{k: group[0][k] for k in ("problem", "model", "prompt", "class", "origin")}, "runs": len(group),
                       "executes": share(lambda r: r["executes"] == "yes"), "match": share(lambda r: r["match"] == "yes"),
                       "infeasible": share(lambda r: r["decision_state"] == "infeasible"), "wrong_format": share(lambda r: r["decision_state"] == "wrong format"),
                       "regret": mean([r["regret"] for r in group]), "structural": mean([r["structural"] for r in group]),
                       "codes": {c: sum(c in s for s in coded) / len(coded) for c in set().union(*coded)} if coded else None})
    views = {"all": lambda m: "all", "model": lambda m: m["model"], "prompt": lambda m: m["prompt"], "model and prompt": lambda m: f"{m['model']}, {m['prompt']}",
             "class": lambda m: m["class"], "origin": lambda m: m["origin"]}
    out = []
    for by, key in views.items():
        for value in sorted({key(m) for m in merged}):
            group = [m for m in merged if key(m) == value]
            coded, codes, regrets = [m["codes"] for m in group if m["codes"] is not None], Counter(), [m["regret"] for m in group if m["regret"] != ""]
            for c in coded:
                codes.update(c)
            out.append({"by": by, "value": value, "combinations": len(group), "runs": sum(m["runs"] for m in group),
                        **{k: mean([m[k] for m in group]) for k in ("executes", "match", "infeasible", "wrong_format")},
                        "with_regret": len(regrets), "mean_regret": mean(regrets), "median_regret": round(statistics.median(regrets), 6) if regrets else "",
                        "with_structural": sum(m["structural"] != "" for m in group), "mean_structural": mean([m["structural"] for m in group]),
                        "error_codes": " ".join(f"{c}:{n / len(coded):.2f}" for c, n in sorted(codes.items(), key=lambda x: (len(x[0]), x[0])))})
    return out


def repeats(rows):
    out = []
    for (problem, model, prompt), group in combinations(rows).items():
        if len(group) > 1:
            span = lambda k: (lambda v: [min(v), max(v)] if v else ["", ""])([r[k] for r in group if r[k] != ""])
            (o1, o2), (r1, r2), (s1, s2) = span("objective"), span("regret"), span("structural")
            out.append({"problem": problem, "model": model, "prompt": prompt, "runs": len(group), "execute": sum(r["executes"] == "yes" for r in group),
                        "match": sum(r["match"] == "yes" for r in group), "different_decisions": len({r["decision"] for r in group}),
                        "lowest_objective": o1, "highest_objective": o2, "lowest_regret": r1, "highest_regret": r2, "lowest_structural": s1, "highest_structural": s2})
    return out


def main():
    changed = freeze.changes()
    if changed:
        print("Nothing scored:\n" + "\n".join(changed))
        return 1
    timeout, by_hand, rows = common.read_json(common.PROTOCOL / "experiment.json")["code_timeout_seconds"], blind.final_scores(), []
    for answer in sorted(common.RUNS.glob("*/answer.md")):
        name = answer.parent.name
        row = dict.fromkeys(FIELDS, "") | {"run": name}
        try:  # a strange answer or a damaged run.json must not cost the other rows
            card, info = common.card(name.split("__")[0]), common.read_json(answer.parent / "run.json")
            meta = common.metadata(card)
            row |= {"class": meta["class"], "origin": meta["origin"]}
            row |= {k: info.get(k) or "" for k in ("problem", "model", "model_reported", "effort", "prompt", "repeat", "date", "finish_reason")}
            problem = run_problem(answer.parent, info)
            if problem:
                row["state"] = "NOT VALID: " + problem
            else:
                row |= score(answer.read_text(encoding="utf-8"), card, timeout) | {"state": "scored"}
                row |= by_hand.get(name, {"by_hand": "not in Blind/ yet"})
        except Exception as error:
            row["state"] = f"NOT SCORED: {type(error).__name__}: {error}"
        rows.append(row)
        print(name, "|", row["state"], "| executes", row["executes"], "| gap", row["gap"], "| regret", row["regret"], "|", row["suggested_codes"])
    if not rows:
        print("Runs/ has no answer yet, so there is nothing to score.")
        return 0
    good = [r for r in rows if r["state"] == "scored"]
    common.write_csv(common.ROOT / "scoring_sheet.csv", rows, FIELDS)
    for name, table in (("summary.csv", summary(good)), ("repeats.csv", repeats(good))):
        if table:
            common.write_csv(common.ROOT / name, table, list(table[0]))
    print(f"{len(rows)} rows in scoring_sheet.csv, {len(rows) - len(good)} of them not valid or not scored.")
    return int(len(good) < len(rows))


if __name__ == "__main__":
    sys.exit(main())
