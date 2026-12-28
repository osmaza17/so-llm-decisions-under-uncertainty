"""Check the reference that a member wrote, and write results.json.

    python Code/check_reference.py EX        one card
    python Code/check_reference.py all       the ten cards

WHAT THIS SCRIPT CANNOT SEE. It asks the reference about itself: solve, evaluate and violated come from the same author.
It finds a slip of the code, and it does not find a model that answers another question than the text. A forgotten
constraint, a wrong cost or a reference that is too careful can pass every check. That is why another member has to
model the card from its text alone, and the two values must agree (blind_check in metadata.yaml).
"""
import itertools
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

import common
from samplers import SAMPLERS

DRAWS = 20000
MAX_NEIGHBOURS = 400


def check_inputs(folder):
    """A result is old if the card, this script or the draws changed after it."""
    here = Path(__file__).parent
    return common.fingerprint(folder) | {n: common.sha256(here / n) for n in ("check_reference.py", "samplers.py", "common.py")}


def weights(cases):
    return [c.get("probability", 1 / len(cases)) for c in cases]


def average_case(cases):
    w = weights(cases)
    out = {k: sum(p * c[k] for p, c in zip(w, cases)) if isinstance(v, (int, float)) else v for k, v in cases[0].items()}
    return {k: int(round(v)) if isinstance(v, float) and abs(v - round(v)) < 1e-9 else v for k, v in out.items()} | \
        ({"probability": 1.0} if "probability" in out else {})


def whole_average(cases):
    """The average with the columns that only have whole numbers rounded to a whole number."""
    return {k: int(round(v)) if isinstance(v, float) and k != "probability" and all(isinstance(c[k], int) for c in cases) else v
            for k, v in average_case(cases).items()}


def one_case(case):
    return {**case, "probability": 1.0} if "probability" in case else case


def check_order(ref, data, sense):
    """WS, RP and EEV with the plain average as objective."""
    rp = ref.solve(data, risk_weight=0)["objective"]
    rounded = ""
    try:
        mean_plan = ref.solve({**data, "cases": [average_case(data["cases"])]}, risk_weight=0)["decision"]
    except Exception as error:  # a model with whole units may not accept an average of 73.4 beds
        rounded = f". The average was rounded, because the reference does not accept it ({type(error).__name__})"
        mean_plan = ref.solve({**data, "cases": [whole_average(data["cases"])]}, risk_weight=0)["decision"]
    eev = ref.evaluate(mean_plan, data, risk_weight=0)
    ws = sum(p * ref.solve({**data, "cases": [one_case(c)]}, risk_weight=0)["objective"]
             for p, c in zip(weights(data["cases"]), data["cases"]))
    tol = common.tolerance(rp, ws)
    ok = common.gain(sense, ws, rp) >= -tol and (eev is None or common.gain(sense, rp, eev) >= -tol)
    values = {"RP": rp, "WS": ws, "EEV": eev, "EVPI": common.gain(sense, ws, rp),
              "VSS": None if eev is None else common.gain(sense, rp, eev), "mean_value_decision": mean_plan}
    return ok, "WS, RP and EEV are in the right order" + (" (the mean plan is not allowed)" if eev is None else "") + rounded, values


def check_risk(ref, data, sense, solution):
    """With risk weight 0 the model must give the risk-neutral solution, and the bad outcomes must count in the objective."""
    neutral = ref.solve(data, risk_weight=0)
    with_rule = ref.evaluate(solution["decision"], data, risk_weight=0)
    back = ref.evaluate(neutral["decision"], data, risk_weight=0)
    if with_rule is None or back is None:
        return False, "evaluate(..., risk_weight=0) refuses a decision of solve", {}
    tol = common.tolerance(back, with_rule)
    ok = abs(back - neutral["objective"]) <= tol and common.gain(sense, back, with_rule) >= -tol
    under_rule = ref.evaluate(neutral["decision"], data)
    ok = ok and (under_rule is None or common.gain(sense, solution["objective"], under_rule) >= -tol)
    counts = common.gain(sense, neutral["objective"], solution["objective"]) > common.tolerance(solution["objective"])
    return ok and counts, "risk weight 0 gives the best average, and the bad outcomes count in the objective" + \
        ("" if ok and counts else ": NO"), {"risk_neutral_objective": neutral["objective"]}


def failure_rates(ref, data, meta, decision, draws=DRAWS):
    """Share of failed realisations: all together, or for each name if metadata.yaml says promises: separate."""
    if meta["id"] in SAMPLERS:
        rng = np.random.default_rng(1)
        realisations, exact = (SAMPLERS[meta["id"]](data, rng) for _ in range(draws)), False
    else:
        realisations, exact = data["cases"], True  # equally likely cases that are the full picture
    failures, n = Counter(), 0
    for realisation in realisations:
        result, n = ref.violated(decision, realisation, data), n + 1
        failures.update({k: bool(v) for k, v in result.items()} if meta.get("promises") == "separate" else {"any": any(result.values())})
    return {k: v / n for k, v in failures.items()}, n, exact


def limit(meta, n, exact):
    allowed = meta["allowed_violation"]
    return allowed + (1e-9 if exact else 3 * math.sqrt(allowed * (1 - allowed) / n))  # three standard errors of a simulation


def check_violation(ref, data, meta, decision, draws=DRAWS):
    rates, n, exact = failure_rates(ref, data, meta, decision, draws)
    if not rates:
        return False, "violated() returned no requirement", {}
    how = f"exact count over the {n} cases of the card" if exact else f"simulation of {n} new draws"
    kind = "each promise apart" if meta.get("promises") == "separate" else "one failure is enough"
    return max(rates.values()) <= limit(meta, n, exact), f"violation at most {meta['allowed_violation']:.0%} ({how}, {kind})", {"violation": rates}


def neighbours(decision, keys):
    """The decision with one or two of its values moved a little."""
    moves = {}
    for k, rule in keys.items():
        v = decision[k]
        if rule["type"] == "choice":
            moves[k] = [o for o in rule["options"] if o != v]
        elif rule["type"] == "integer":
            moves[k] = [v + s for s in (1, -1, 5, -5)]
        else:
            moves[k] = [v + s * max(1.0, abs(v)) for s in (0.01, -0.01, 0.1, -0.1)]
    single = [{**decision, k: v} for k in moves for v in moves[k]]
    double = [{**decision, a: va, b: vb} for a, b in itertools.combinations(moves, 2) for va in moves[a] for vb in moves[b]]
    np.random.default_rng(1).shuffle(double)
    # ponytail: a sample of the pairs, not all of them. Raise MAX_NEIGHBOURS if a card needs more.
    return [d for d in (single + double)[:MAX_NEIGHBOURS] if common.decision_problem(d, keys) is None]


def check_neighbours(ref, data, sense, solution, keys):
    tol, tried = common.tolerance(solution["objective"]), 0
    for d in neighbours(solution["decision"], keys):
        value, tried = ref.evaluate(d, data), tried + 1
        if value is not None and common.gain(sense, value, solution["objective"]) > tol:
            return False, f"a neighbour is better: {d} gives {value:.4f}", {}
    return True, f"none of {tried} neighbours is better", {}


def check(folder, draws=DRAWS):
    meta, keys = common.metadata(folder), common.read_json(folder / "answer_keys.json")
    ref, sense = common.reference(folder), meta["sense"]
    data = ref.load(folder)
    solution = ref.solve(data)
    results = {"id": meta["id"], "inputs": check_inputs(folder),
               "objective": solution["objective"], "decision": solution["decision"], "values": {}, "checks": {}, "passed": False}

    def note(name, ok, text, values=None):
        results["checks"][name] = {"passed": bool(ok), "detail": text}
        results["values"].update(values or {})

    problem = common.decision_problem(solution["decision"], keys)
    note("form", problem is None, problem or "the decision has the form of answer_keys.json")
    if problem is None:
        own = ref.evaluate(solution["decision"], data)
        note("own_value", own is not None and abs(own - solution["objective"]) <= common.tolerance(solution["objective"]),
             f"evaluate gives {own} for the decision of solve")
        if "order" in meta["checks"]:
            note("order", *check_order(ref, data, sense))
        if "risk" in meta["checks"]:
            note("risk", *check_risk(ref, data, sense, solution))
        if "violation" in meta["checks"]:
            note("violation", *check_violation(ref, data, meta, solution["decision"], draws))
        note("neighbours", *check_neighbours(ref, data, sense, solution, keys))
    results["passed"] = all(c["passed"] for c in results["checks"].values())
    common.write_json(folder / "results.json", results)
    return results


def main(argv):
    if len(argv) != 1:
        raise SystemExit(__doc__)
    failed = 0
    for folder in common.problems() if argv[0] == "all" else [common.card(argv[0])]:
        if "TODO_MEMBER" in (folder / "reference.py").read_text(encoding="utf-8"):
            print(f"{folder.name}: NOT WRITTEN, a member has to write reference.py")
            failed += 1
            continue
        r = check(folder)
        print(f"{folder.name}: {'PASSED' if r['passed'] else 'FAILED'}, objective {r['objective']:.4f}, decision {r['decision']}")
        for name, c in r["checks"].items():
            print(f"  {'ok  ' if c['passed'] else 'FAIL'} {name}: {c['detail']}")
        for name, v in r["values"].items():
            print(f"       {name} = {v}")
        failed += not r["passed"]
    return failed


if __name__ == "__main__":
    sys.exit(bool(main(sys.argv[1:])))
