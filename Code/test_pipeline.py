"""Test every script on GreenCrate, in a temporary copy of the project. No LLM is called.

    python Code/test_pipeline.py

The answers are written by hand: a right one, seeded errors (E1, E2, E5) and broken ones. The checks that GreenCrate
cannot test receive invented numbers, and no model. The result does not depend on the state of the ten real cards.
"""
import http.server
import csv
import json
import os
import shutil
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="so_test_"))
for part in ("Benchmark", "Protocol", "Code"):
    shutil.copytree(SOURCE / part, TMP / part, ignore=shutil.ignore_patterns("__pycache__", "frozen.json"))
os.environ["SO_ROOT"] = str(TMP)

import blind  # noqa: E402
import build_package  # noqa: E402
import check_reference  # noqa: E402
import common  # noqa: E402
import freeze  # noqa: E402
import run_llms  # noqa: E402
import score  # noqa: E402
import yaml  # noqa: E402

REAL = {f.name: {n: run_llms.build_prompt(f, n) for n in ("direct", "structured")} for f in common.problems()}
(TMP / "real").mkdir()
for folder in common.problems():
    shutil.move(folder, TMP / "real" / folder.name)
EX = common.card("EX")
SOLVER = '''
import csv, json
from scipy.optimize import linprog
d = json.load(open("data.json"))
cases = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(open("cases.csv"))]
%s
n = len(cases)
c = [d["tray_cost_per_box"]] + [r["probability"] * d["wholesaler_cost_per_box"] for r in cases] + [-r["probability"] * d["restaurant_price_per_box"] for r in cases]
A = [[1.0] + [float(i == j) for j in range(n)] + [-float(i == j) for j in range(n)] for i in range(n)]
res = linprog(c, A_eq=A, b_eq=[r["demand"] for r in cases])
revenue = sum(r["probability"] * d["price_per_box"] * r["demand"] for r in cases)
print(json.dumps({"objective": revenue - res.fun, "decision": {"trays": res.x[0]}}))
'''
MEAN = 'cases = [{"probability": 1.0, "demand": sum(r["probability"] * r["demand"] for r in cases)}]'
EQUAL = 'for r in cases: r["probability"] = 1 / len(cases)'
NO_FRIDAY = '''
import csv, json
from scipy.optimize import linprog
d = json.load(open("data.json"))
cases = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(open("cases.csv"))]
n = len(cases)  # x, and the boxes sold in each case, at most x and at most the demand
p, q = d["price_per_box"], d["restaurant_price_per_box"]
c = [d["tray_cost_per_box"] - q] + [-r["probability"] * (p - q) for r in cases]
res = linprog(c, A_ub=[[-1.0] + [float(i == j) for j in range(n)] for i in range(n)], b_ub=[0] * n, bounds=[(0, None)] + [(0, r["demand"]) for r in cases])
print(json.dumps({"objective": -res.fun, "decision": {"trays": res.x[0]}}))
'''


def answer(code):
    return f"The model.\n```python\n{code}\n```\n"


def prints(objective, trays):
    return answer(f'print(\'{{"objective": {objective}, "decision": {{"trays": {trays}}}}}\')')


def near(a, b, tol=1e-4):
    return abs(a - b) <= tol


def test_example():
    r = check_reference.check(EX)
    v = r["values"]
    assert r["passed"] and near(r["objective"], 1938) and near(r["decision"]["trays"], 550)
    assert near(v["EEV"], 1916.4) and near(v["WS"], 2086.5) and near(v["VSS"], 21.6) and near(v["EVPI"], 148.5)


def test_seeded_answers():
    go = lambda text, timeout=60: score.score(text, EX, timeout)
    right = go(answer(SOLVER % ""))
    assert (right["executes"], right["match"], right["regret"], right["suggested_codes"]) == ("yes", "yes", 0, "")
    e1, e2, e5 = go(answer(SOLVER % MEAN)), go(answer(NO_FRIDAY)), go(answer(SOLVER % EQUAL))
    assert e1["match"] == "no" and near(e1["gap"], 0.0766) and near(e1["regret"], 0.0111) and e1["suggested_codes"] == "E1"
    assert e2["match"] == "no" and near(e2["gap"], 0.0186) and near(e2["regret"], 0)
    assert e5["match"] == "yes" and near(e5["gap"], 0.0015) and near(e5["regret"], 0)  # the metrics do not see this error
    crash = go(answer("raise ValueError('no licence')") + '```json\n{"objective": 1938, "decision": {"trays": 550}}\n```')
    assert crash["executes"] == "no" and "no licence" in crash["why_not"] and "regret" not in crash  # a guess in the text is not scored
    assert "time limit" in go(answer("while True: pass"), 3)["why_not"]
    assert go(answer('import os; print(os.environ["OPENROUTER_API_KEY"])'))["executes"] == "no"
    assert go("I cannot help.")["suggested_codes"] == go("")["suggested_codes"] == "E12"
    print("  seeded errors: E1 gap %.2f %% regret %.2f %%, E2 gap %.2f %%, E5 gap %.2f %%" % tuple(100 * x for x in (e1["gap"], e1["regret"], e2["gap"], e5["gap"])))


def test_answer_forms():
    go = lambda text: score.score(text, EX, 20)
    ok = 'import json; print(json.dumps({"objective": 1938, "decision": {"trays": 550}}))'
    for text in (f"1. Code:\n\n   ```python\n   import json\n   if True:\n       {ok}\n   ```\n", f"```py\n{ok}\n```", f"max z\n```\nmax 3 x\n```\n```\n{ok}\n```"):
        assert go(text)["executes"] == "yes", text  # indented in a list, another name, no name
    assert "joined" in go(f"```python\n{ok}\n```\nTo use it:\n```python\nx = 1\n```")["block"]
    for value in ("Infinity", "true", "NaN", "null", "[1]"):
        assert go(prints(1938, value))["decision_state"] == "wrong format", value
    assert go(prints(1938, -5))["decision_state"] == "infeasible" and go(prints(1938, -5))["match"] == "no"
    keys = {"n": {"type": "integer", "min": 0, "max": 9}, "c": {"type": "choice", "options": [50, 100, "closed"]}}
    near_whole = {"n": 2.99999, "c": 99.9999999}
    assert common.decision_problem(near_whole, keys) is None and common.clean(near_whole, keys) == {"n": 3, "c": 100}
    assert all(common.decision_problem({"n": n, "c": c}, keys) for n, c in ((2.9, 50), (3, 99), (3, "open"), (3, True), (3, [50])))


def test_checks_with_invented_numbers():
    data, decision = {"cases": [{"a": i < 4, "b": 4 <= i < 8} for i in range(100)]}, {"x": 1}
    ref, meta = SimpleNamespace(violated=lambda d, r, _: r), {"id": "none", "allowed_violation": 0.05}
    ok, text, values = check_reference.check_violation(ref, data, meta, decision)
    assert not ok and values["violation"] == {"any": 0.08} and "exact count over the 100" in text  # 4 % and 4 % are 8 % together
    assert check_reference.check_violation(ref, data, {**meta, "promises": "separate"}, decision)[0]

    def risk(neutral, with_rule, average_of_the_decision):
        fake = SimpleNamespace(solve=lambda d, risk_weight=None: {"objective": neutral if risk_weight == 0 else with_rule, "decision": risk_weight},
                               evaluate=lambda x, d, risk_weight=None: neutral if x == 0 and risk_weight == 0 else average_of_the_decision if risk_weight == 0 else with_rule + 1)
        return check_reference.check_risk(fake, {}, "min", {"objective": with_rule, "decision": None})[0]
    assert risk(100, 130, 110)
    assert not risk(100, 100, 100)  # the bad outcomes do not count
    assert not risk(100, 130, 90)  # risk weight 0 does not give the best average

    def whole(d, risk_weight=None):
        return {"objective": len(range(d["cases"][0]["n"])), "decision": {}}
    fake = SimpleNamespace(solve=whole, evaluate=lambda *_, **__: 1)
    assert "rounded" in check_reference.check_order(fake, {"cases": [{"n": 1}, {"n": 2}]}, "min")[1]


def test_wrong_reference():
    ref = EX / "reference.py"
    text = ref.read_text(encoding="utf-8")
    ref.write_text(text.replace("data[\"tray_cost_per_box\"] * x", "data[\"tray_cost_per_box\"] * x * (1 if fixed is not None else 1.5)"), encoding="utf-8")
    assert not check_reference.check(EX)["passed"]
    ref.write_text(text, encoding="utf-8")
    assert check_reference.check(EX)["passed"]


def test_real_prompts():
    for name, prompts in REAL.items():
        for text in prompts.values():
            assert not any(w in text for w in ("{problem}", "{key_list}", "{<keys>}", "{time_limit}", "metadata", "pitfall", "TODO", "allowed_violation"))
            assert not build_package.re.search(build_package.FORBIDDEN, text, build_package.re.I), name


def finished_cards():
    """Ten finished cards: copies of GreenCrate with the classes that the brief asks."""
    text = " ".join((EX / "description.md").read_text(encoding="utf-8").split()) + "\n"
    for i in range(10):
        new = common.BENCHMARK / f"P{i + 1:02d}_copy"
        shutil.copytree(EX, new, ignore=shutil.ignore_patterns("__pycache__"))
        (new / "description.md").write_text(text * 2, encoding="utf-8")
        meta = common.metadata(EX) | {"id": f"P{i + 1:02d}", "class": (["two_stage"] * 3 + ["chance_constraint"] * 2 + ["risk_averse"] * 2 + ["static"] * 3)[i],
                                      "origin": "original", "author": "Pierre Simon", "reference_written_by": "Pierre Simon"}
        (new / "metadata.yaml").write_text(yaml.safe_dump(meta, allow_unicode=True), encoding="utf-8")
        assert check_reference.check(new)["passed"]


def change(folder, **fields):
    (folder / "metadata.yaml").write_text(yaml.safe_dump(common.metadata(folder) | fields, allow_unicode=True), encoding="utf-8")


def test_reviews_and_package():
    finished_cards()
    p1, blind_ok = common.card("P01"), {"solved_by": "Mohammed Yassine Bihi", "blind_value": 1938.0, "reference_value": 1938.0}
    assert build_package.main() == 1
    says = lambda text: any(text in m for m in freeze.card_problems(p1))
    assert says("blind_check")
    for wrong in ({"solved_by": "pierre  SIMON"}, {"solved_by": "Claude"}, {"blind_value": 1902.0}, {"blind_value": None}):  # the same person, nobody of the group, another value, no value
        change(p1, blind_check=blind_ok | wrong)
        assert says("blind_check")
    change(p1, author="Claude")
    assert says("author")
    change(p1, author="Pierre Simon")
    for card in common.problems():
        change(card, blind_check=blind_ok)
        for name in ("Oscar Martinez Zamora", "Pierre Simon", "Mohammed Yassine Bihi"):  # with or without accents
            freeze.sign(card.name.split("_")[0], name)
    assert not freeze.card_problems(p1)
    tex = p1 / "reference.tex"
    old = tex.read_text(encoding="utf-8")
    tex.write_text(old + "% changed\n", encoding="utf-8")
    assert says("not reviewed") and says("no check of the card as it is now")  # a change cancels the signatures and the check
    tex.write_text(old, encoding="utf-8")
    change(p1, sense="min")
    assert says("not reviewed") and says("no check of the card as it is now")
    change(p1, sense="max")
    result = common.read_json(p1 / "results.json")
    common.write_json(p1 / "results.json", result | {"inputs": result["inputs"] | {"check_reference.py": "an old version"}})
    assert says("no check of the card as it is now")  # a new checker cancels the old checks
    common.write_json(p1 / "results.json", result)
    data = p1 / "data.json"
    old = data.read_text(encoding="utf-8")
    data.write_text(old.replace("{", '{"scenario": 1,', 1), encoding="utf-8")
    assert any("data.json says" in m for m in build_package.missing())
    data.write_text(old, encoding="utf-8")
    assert build_package.main() == 0 and len(list(TMP.glob("*.zip"))) == 1


class Provider(http.server.BaseHTTPRequestHandler):
    """A false provider on this computer. mode says how it answers."""
    calls, mode, last = 0, "right", None

    def do_POST(self):
        Provider.calls += 1
        Provider.last = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        content, finish = {"null": (None, "stop"), "long": ("too lo\ud800", "length"), "error": ("", "error")}.get(Provider.mode, (prints(1938, 550), "stop"))
        reply = b"<html>not json" if Provider.mode == "broken" else json.dumps(
            {"model": Provider.last["model"], "usage": {}, "choices": [{"finish_reason": finish, "message": {"content": content}}]}).encode()
        if Provider.mode == "cut":
            return self.connection.close()
        self.send_response({"refuse": 429, "late": 502}.get(Provider.mode, 200))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *_):
        pass


def rows(name):
    with (TMP / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_freeze_runs_and_scores():
    path = common.PROTOCOL / "experiment.json"
    config = common.read_json(path)
    assert len(list(run_llms.plan(config))) == 120  # 60 runs and 60 repeats
    server = http.server.HTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    config["base_url"] = f"http://127.0.0.1:{server.server_port}"
    for i, m in enumerate(config["models"]):
        m.update(api_id=None if i == 0 else f"fake/{i}", effort="high")
    common.write_json(path, config)
    assert freeze.main([]) == 1 and not freeze.MANIFEST.exists()  # no freeze without the identifiers
    config["models"][0]["api_id"] = "fake/0"
    common.write_json(path, config)
    assert run_llms.main([]) == 0 and not common.RUNS.exists()  # nothing enters Runs/ before the freeze
    assert freeze.main([]) == 0 and freeze.main(["--check"]) == 0 and freeze.main([]) == 1
    os.environ.pop("OPENROUTER_API_KEY", None)
    assert run_llms.main(["--send", "--only", "P01"]) == 1 and Provider.calls == 0
    os.environ["OPENROUTER_API_KEY"] = "fake"

    # Each way to fail, on another problem. Only a refused call is sent again. calls: of the first time and of the second.
    for pid, mode, first, second, code in (("P02", "right", 6, 0, 0), ("P03", "null", 6, 0, 0), ("P04", "error", 18, 0, 1), ("P05", "broken", 6, 0, 1),
                                           ("P06", "cut", 6, 0, 1), ("P08", "refuse", 6, 6, 0), ("P09", "late", 18, 0, 1)):
        Provider.mode, before = mode, Provider.calls
        assert run_llms.main(["--send", "--only", pid]) == (1 if mode == "refuse" else code) and Provider.calls == before + first, mode
        raw = {f: f.read_bytes() for f in common.RUNS.glob(f"{pid}*/raw.json")}
        Provider.mode, before = "right", Provider.calls
        assert run_llms.main(["--send", "--only", pid]) == code and Provider.calls == before + second, mode
        assert all(f.read_bytes() == b for f, b in raw.items())
    Provider.mode = "long"
    assert run_llms.main(["--send", "--only", "P07"]) == 0
    assert all(common.read_json(f)["finish_reason"] == "length" for f in common.RUNS.glob("P07*/run.json"))
    Provider.mode = "right"
    assert run_llms.main(["--send", "--only", "P01"]) == 0

    # Three answers by hand: without its date and effort, with another prompt, and with a damaged run.json.
    assert run_llms.main(["--only", "P10"]) == 0
    first, second, third = sorted(common.RUNS.glob("P10*"))[:3]
    assert common.read_json(first / "run.json")["effort"] is None  # nobody confirmed it
    for run in (first, second, third):
        (run / "answer.md").write_text(prints(1938, 550), encoding="utf-8")
    common.write_json(second / "run.json", common.read_json(second / "run.json") | {"date": run_llms.now(), "model_reported": "by hand", "effort": "high"})
    (second / "prompt.md").write_text("another prompt", encoding="utf-8")
    (third / "run.json").write_text("[", encoding="utf-8")

    assert blind.prepare() == 0
    common.write_csv(blind.FOLDER / "scorer_2.csv", [], blind.FIELDS)  # as if the first time had stopped before this sheet
    assert blind.prepare() == 0
    sheets, key = [blind.read(n) for n in blind.SHEETS], {r["code"]: r["run"] for r in blind.read("key.csv")}
    assert len(key) == 57 and "GPT" not in (blind.FOLDER / "scorer_1.csv").read_text(encoding="utf-8")
    p1 = [c for c, r in key.items() if r.startswith("P01__GPT-6__direct")]
    p2 = next(c for c, r in key.items() if r.startswith("P02__GPT-6__direct"))
    om, ps = "Oscar Martinez Zamora", "Pierre Simon"
    fill = lambda sheet, code, s5, codes, who: next(r for r in sheets[sheet] if r["code"] == code).update({**dict.fromkeys(blind.ITEMS, "2"), "S5": s5, "error_codes": codes, "scored_by": who})
    fill(0, p1[0], "2", "none", om), fill(1, p1[0], "2", "none", ps)
    fill(0, p1[1], "2", "none", om), fill(1, p1[1], "0", "e8", ps), fill(2, p1[1], "0", "E8", om)
    fill(0, p1[2], "2", "none", om), fill(1, p1[2], "0", "E8", ps)
    fill(0, p2, "2", "E99", om), fill(1, p2, "2", "E99", ps)
    for name, sheet in zip(blind.SHEETS, sheets):
        common.write_csv(blind.FOLDER / name, sheet, blind.FIELDS)
    assert blind.prepare() == 0 and len(blind.read("key.csv")) == 57  # nothing is lost or doubled
    sheet = blind.FOLDER / "scorer_1.csv"
    old = sheet.read_bytes()
    sheet.write_bytes(old + b"A1,P01,2,2,2,2,2,none,x,a note, with a comma\r\n")
    try:
        blind.prepare()
        raise AssertionError("a damaged sheet was accepted")
    except SystemExit:
        assert sheet.read_bytes().startswith(old)
    sheet.write_bytes(old)

    assert score.main() == 1  # the three answers by hand are not valid
    table = {r["run"]: r for r in rows("scoring_sheet.csv")}
    assert len(table) == 57 and all(t in table[run.name]["state"] for run, t in ((first, "no effort"), (second, "not the frozen prompt"), (third, "JSONDecodeError")))
    assert [table[key[c]]["structural"] for c in p1] == ["10", "8", ""] and "differ" in table[key[p1[2]]]["by_hand"] and "does not exist" in table[key[p2]]["by_hand"]
    assert all(r["suggested_codes"] == "E12" for n, r in table.items() if n.startswith(("P03", "P07")))
    total = rows("summary.csv")[0]
    assert (total["combinations"], total["runs"], total["mean_regret"], total["mean_structural"], total["error_codes"]) == ("30", "54", "0.0", "9.0", "E8:0.50")
    assert float(total["executes"]) == 0.6  # P01, P02 and P08 of five problems. P01 counts once, not three times

    # After the freeze. A setting or a script: a reason, and the runs stay valid.
    config["models"][0]["api_id"] = "fake/new"
    common.write_json(path, config)
    assert score.main() == 1 and freeze.main(["--check"]) == 1
    assert freeze.main(["--amend", "the provider changed the name"]) == 0 and freeze.main(["--check"]) == 0
    score.main()
    assert {r["run"]: r["state"] for r in rows("scoring_sheet.csv")} == {n: r["state"] for n, r in table.items()}
    result, name = common.card("P02") / "results.json", config["models"][0]["name"]
    good = common.read_json(result)
    common.write_json(result, good | {"inputs": {}, "objective": 1.0})
    assert score.main() == 1 and freeze.main(["--amend", "x"]) == 1  # the optimum is covered, and an old check is refused
    common.write_json(result, good)
    config["models"][0]["name"] = "GPT-6b"
    common.write_json(path, config)
    assert freeze.main(["--amend", "x"]) == 1  # another name would pay for every run again
    config["models"][0]["name"] = name
    common.write_json(path, config)
    # A card: only its own runs are lost.
    description = common.card("P01") / "description.md"
    description.write_text(description.read_text(encoding="utf-8") + "One more sentence.\n", encoding="utf-8")
    calls = Provider.calls
    assert freeze.main(["--amend", "x"]) == 1 and freeze.main(["--discard", "P01", "a wrong sentence"]) == 1  # not signed again
    assert run_llms.main(["--send", "--only", "P01"]) == 1 and Provider.calls == calls
    check_reference.check(common.card("P01"))
    for name in common.MEMBERS:
        freeze.sign("P01", name)
    assert freeze.main(["--discard", "p01" if os.name == "nt" else "P01", "a wrong sentence"]) == 0 and freeze.main(["--check"]) == 0
    assert not list(common.RUNS.glob("P01__*")) and len(list((TMP / "Discarded").glob("*/P01__*"))) == 18
    assert run_llms.main(["--send", "--only", "P01"]) == 0 and Provider.calls == calls + 18
    assert blind.prepare() == 0 and len(blind.read("key.csv")) == 75
    score.main()
    again = {r["run"]: r for r in rows("scoring_sheet.csv")}
    assert len(again) == 57 and again[key[p1[0]]]["structural"] == ""  # the old scores do not pass to the new answers
    assert len(common.read_json(freeze.AMENDMENTS)) == 2
    server.shutdown()


if __name__ == "__main__":
    os.environ["OPENROUTER_API_KEY"] = "secret"
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("PASSED", name)
    print("All the tests passed. Temporary copy:", TMP)
