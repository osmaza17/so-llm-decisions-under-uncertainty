"""Freeze the problems, the prompts and the metrics before the first run (brief, page 10).

    python Code/freeze.py --sign P01 "Pierre Simon"    sign the review of a card, as it is now
    python Code/freeze.py                              freeze, or say what is missing
    python Code/freeze.py --check                      say what changed after the freeze
    python Code/freeze.py --amend "reason"             accept a change of a script or of experiment.json. The runs stay valid
    python Code/freeze.py --discard P03 "reason"       accept a corrected card. Its runs go to Discarded/, and must be done again

Each amendment is written with its date and its reason in Protocol/amendments.json, and the report must list them.
"""
import datetime
import sys

import yaml

import common
from check_reference import check_inputs
from run_llms import build_prompt

MANIFEST, AMENDMENTS = common.PROTOCOL / "frozen.json", common.PROTOCOL / "amendments.json"
BLIND_GAP = 1e-3  # the blind value and the reference may differ by 0.1 %


def card_problems(folder):
    """What is still missing in a card before it can be frozen or delivered."""
    if any(not (folder / n).exists() for n in ("description.md", "data.json", "answer_keys.json", "reference.tex", "reference.py")):
        return ["a file of the card does not exist"]
    meta = common.metadata(folder)
    missing = [f"{n} is not written" for n in ("reference.tex", "reference.py") if "TODO_MEMBER" in (folder / n).read_text(encoding="utf-8")]
    missing += [f"metadata: {k} is not the name of a member" for k in ("author", "reference_written_by") if not common.member(meta.get(k))]
    if not meta.get("pitfalls"):
        missing.append("metadata: the author has not written the pitfalls")
    signed = {common.member(name) for name, mark in (meta.get("reviewed_by") or {}).items() if mark == common.signature(folder)}
    if set(common.MEMBERS) - signed:
        missing.append("not reviewed as it is now by " + ", ".join(sorted(set(common.MEMBERS) - signed)))
    results = folder / "results.json"
    r = common.read_json(results) if results.exists() else None
    if r is None or r["inputs"] != check_inputs(folder):
        missing.append("no check of the card as it is now, run check_reference.py")
    elif not r["passed"]:
        missing.append("the reference does not pass its checks")
    else:
        missing += blind_problems(meta, r["objective"])
    return missing


def blind_problems(meta, objective):
    """The check by a second member, who models the card from its text alone."""
    blind = meta.get("blind_check") or {}
    solver, values = common.member(blind.get("solved_by")), (blind.get("blind_value"), blind.get("reference_value"))
    if solver is None or solver == common.member(meta.get("reference_written_by")):
        return ["blind_check: another member has to model the card from its text alone"]
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        return ["blind_check: the two values are not written"]
    if any(abs(v - objective) > BLIND_GAP * max(1, abs(objective)) for v in values):
        return [f"blind_check: {values} and the optimum of the reference do not agree"]
    return []


def experiment_problems():
    config = common.read_json(common.PROTOCOL / "experiment.json")
    return [f"experiment.json: {m['name']} has no {k}" for m in config["models"] for k in ("api_id", "effort") if not m.get(k)]


def card_files(folder):
    """What is frozen of a card: its files and the prompts that the LLMs receive."""
    pid = folder.name.split("_")[0]
    return {f"{folder.name}/{k}": v for k, v in common.fingerprint(folder).items()} | \
        {f"{pid} {p} prompt": common.digest(build_prompt(folder, p)) for p in ("direct", "structured")}


def frozen_now():
    names = [m["name"] for m in common.read_json(common.PROTOCOL / "experiment.json")["models"]]  # they name the folders of the runs
    out = {"Protocol.md": common.sha256(common.PROTOCOL / "Protocol.md"), "experiment.json, the names of the models": names}
    for folder in common.problems():
        out |= card_files(folder)
    return out


def tools_now():
    """What can be corrected with an amendment."""
    return {f.name: common.sha256(f) for f in [*sorted((common.ROOT / "Code").glob("*.py")), common.PROTOCOL / "experiment.json"]} | \
        {f"{f.parent.name}/results.json": common.sha256(f) for f in sorted(common.BENCHMARK.glob("P*_*/results.json"))}


def differences(old, new):
    return [k for k in sorted(old.keys() | new.keys()) if old.get(k) != new.get(k)]


def changes():
    if not MANIFEST.exists():
        return ["the protocol is not frozen"]
    m = common.read_json(MANIFEST)
    return [f"{k} changed, and it is frozen. Undo it, or use --discard if a card was wrong" for k in differences(m["frozen"], frozen_now())] + \
        [f"{k} changed. Use --amend with the reason" for k in differences(m["tools"], tools_now())]


def write_amendment(manifest, kind, reason, changed):
    if not reason.strip():
        raise SystemExit("Write the reason.")
    past = common.read_json(AMENDMENTS) if AMENDMENTS.exists() else []
    common.write_json(AMENDMENTS, past + [{"date": datetime.datetime.now().isoformat(timespec="seconds"), "kind": kind, "reason": reason, "changed": changed}])
    common.write_json(MANIFEST, manifest)
    print(f"Written in {AMENDMENTS.name}: {kind}, {', '.join(changed)}")
    return 0


def amend(reason):
    manifest, tools = common.read_json(MANIFEST), tools_now()
    changed = differences(manifest["tools"], tools)
    if differences(manifest["frozen"], frozen_now()):
        print("\n".join(changes()))
        return 1
    if not changed:
        print("Nothing changed.")
        return 1
    missing = [f"{c.name}: {m}" for c in common.problems() for m in card_problems(c)]
    if missing:
        print("Not amended. After a change of common.py, check_reference.py or samplers.py, first run: python Code/check_reference.py all\n" + "\n".join(missing))
        return 1
    return write_amendment({**manifest, "tools": tools}, "tools", reason, changed)


def discard(pid, reason):
    manifest, folder = common.read_json(MANIFEST), common.card(pid)
    pid = folder.name.split("_")[0]  # Windows also finds the folder with p03
    missing = card_problems(folder)
    if missing or not reason.strip():
        print(f"{folder.name} is not ready to replace the frozen one:\n" + "\n".join(missing or ["write the reason"]))
        return 1
    ours = lambda k: k.startswith((folder.name + "/", pid + " "))
    changed = [k for k in differences(manifest["frozen"], frozen_now()) if ours(k)]
    target = common.ROOT / "Discarded" / f"{pid}_{datetime.datetime.now():%Y%m%d_%H%M%S}"
    target.mkdir(parents=True)
    for run in sorted(common.RUNS.glob(f"{pid}__*")):
        run.rename(target / run.name)
    key = common.ROOT / "Blind" / "key.csv"
    if key.exists():  # the scores by hand of these runs do not pass to the new ones
        text = key.read_text(encoding="utf-8")
        common.write_text(key, text.replace(f",{pid}__", f",discarded {target.name} {pid}__"))
    frozen = {k: v for k, v in manifest["frozen"].items() if not ours(k)} | card_files(folder)
    result = f"{folder.name}/results.json"
    return write_amendment({**manifest, "frozen": frozen, "tools": manifest["tools"] | {result: tools_now()[result]}}, f"{pid} corrected, and its runs discarded", reason, changed or ["nothing in the card"])


def sign(pid, name):
    folder, who = common.card(pid), common.member(name)
    if who is None:
        raise SystemExit(f"{name} is not one of {common.MEMBERS}")
    meta = common.metadata(folder)
    meta["reviewed_by"] = {**(meta.get("reviewed_by") or {}), who: common.signature(folder)}
    (folder / "metadata.yaml").write_text(yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=110), encoding="utf-8", newline="\n")
    print(f"{who} signed {folder.name}. A later change of the card cancels this signature.")
    return 0


def freeze():
    if MANIFEST.exists():
        print("The protocol is already frozen. A correction goes with --amend or --discard.")
        return 1
    cards = common.problems()
    missing = [f"{c.name}: {m}" for c in cards for m in card_problems(c)] + experiment_problems()
    if len(cards) < 10:
        missing.append(f"only {len(cards)} problems, and the brief asks for 10")
    if missing:
        print("Not frozen:\n" + "\n".join(missing))
        return 1
    common.write_json(MANIFEST, {"date": datetime.datetime.now().isoformat(timespec="seconds"), "frozen": frozen_now(), "tools": tools_now()})
    print(f"Frozen: {MANIFEST}")
    return 0


def main(argv):
    if not argv:
        return freeze()
    if argv == ["--check"]:
        found = changes()
        print("\n".join(found) or "Nothing changed since the freeze.")
        return len(found)
    if len(argv) == 3 and argv[0] == "--sign":
        return sign(*argv[1:])
    if argv[0] in ("--amend", "--discard") and not MANIFEST.exists():
        raise SystemExit("The protocol is not frozen, so correct it directly.")
    if len(argv) == 2 and argv[0] == "--amend":
        return amend(argv[1])
    if len(argv) == 3 and argv[0] == "--discard":
        return discard(*argv[1:])
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(bool(main(sys.argv[1:])))
