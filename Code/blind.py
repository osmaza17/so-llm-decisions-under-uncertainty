"""The scores that two members give by hand, without seeing the name of the model.

    python Code/blind.py    copy each new answer to Blind/answers/<code>.md and add its row to the three sheets

Each of the two members fills in one sheet, scorer_1.csv or scorer_2.csv: S1 to S5 with 0, 1 or 2, the error codes
separated by a space (or "none") and the full name. Where they differ, both fill in agreed.csv with the final values and the reason.
key.csv says which run each code is. Do not open it before the scores are finished.
An answer can name its own model in its text. This script does not remove it.
"""
import csv
import secrets

import common

FOLDER = common.ROOT / "Blind"
ITEMS = ["S1", "S2", "S3", "S4", "S5"]
CODES = {f"E{i}" for i in range(1, 14)}
FIELDS = ["code", "problem", *ITEMS, "error_codes", "scored_by", "notes"]
SHEETS = ["scorer_1.csv", "scorer_2.csv", "agreed.csv"]


def read(name):
    path = FOLDER / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        text = f.read()
    return list(csv.DictReader(text.splitlines(), delimiter=";" if ";" in text.split("\n")[0] else ","))  # Excel in Spanish or French saves with ;


def prepare():
    (FOLDER / "answers").mkdir(parents=True, exist_ok=True)
    key = read("key.csv")
    known, new = {r["run"] for r in key}, []
    sheets = {name: read(name) for name in SHEETS}
    for name, rows in sheets.items():
        for r in rows:
            if None in r:
                raise SystemExit(f"{name}: the row {r['code']} has more columns than the first line. Look for a comma without quotes. Nothing was changed")
    for answer in common.RUNS.glob("*/answer.md"):
        if common.has_answer(answer.parent) and answer.parent.name not in known:
            code = "A" + secrets.token_hex(3)
            (FOLDER / "answers" / f"{code}.md").write_bytes(answer.read_bytes())
            new.append({"code": code, "run": answer.parent.name})
    new.sort(key=lambda r: r["code"])  # the order says nothing about the run
    common.write_csv(FOLDER / "key.csv", key + new, ["code", "run"])
    for name, rows in sheets.items():  # every code that the sheet does not have, so an interrupted run is completed by the next one
        there = {r["code"] for r in rows}
        rows += [{"code": r["code"], "problem": r["run"].split("__")[0]} for r in key + new if r["code"] not in there and not r["run"].startswith("discarded")]
        common.write_csv(FOLDER / name, rows, FIELDS)
    print(f"{len(new)} new answers to score in {FOLDER}")
    return 0


def valid(row):
    if not row or not all(row[i].strip() in ("0", "1", "2") for i in ITEMS) or not row["scored_by"].strip():
        return False
    given = set(codes(row).split())
    return given == {"NONE"} or bool(given) and given <= CODES


def codes(row):
    found = set(row["error_codes"].upper().replace(",", " ").split())
    return " ".join(sorted(found, key=lambda c: (len(c), c)))


def final_scores():
    """For each run: the values if the two members agree or if agreed.csv has them, and the state if not."""
    first, second, agreed = ({r["code"]: r for r in read(name)} for name in SHEETS)
    out = {}
    for r in read("key.csv"):
        a, b, c = (sheet.get(r["code"]) for sheet in (first, second, agreed))
        if not (valid(a) and valid(b)):
            out[r["run"]] = {"by_hand": "not scored by two members, or a score or a code that does not exist"}
            continue
        if common.member(a["scored_by"]) is None or common.member(b["scored_by"]) is None:
            out[r["run"]] = {"by_hand": "scored_by is not the name of a member"}
            continue
        if common.member(a["scored_by"]) == common.member(b["scored_by"]):
            out[r["run"]] = {"by_hand": "the two scores are of the same member"}
            continue
        same = [int(a[i]) for i in ITEMS] == [int(b[i]) for i in ITEMS] and codes(a) == codes(b)
        source = a if same else c if valid(c) else None
        if source is None:
            out[r["run"]] = {"by_hand": "the two members differ, and agreed.csv is empty"}
            continue
        out[r["run"]] = {**{i: source[i] for i in ITEMS}, "structural": sum(int(source[i]) for i in ITEMS), "error_codes": codes(source),
                         "by_hand": "same score" if same else "agreed after a difference", "notes": source["notes"]}
    return out


if __name__ == "__main__":
    raise SystemExit(prepare())
