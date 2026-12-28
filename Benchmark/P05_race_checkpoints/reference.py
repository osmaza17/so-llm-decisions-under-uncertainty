"""Reference of P05. TODO_MEMBER: a member of the group writes solve, evaluate and violated without an LLM.

The interface is in Code/README.md.
A realisation is {'water_litres': {checkpoint: litres}, 'food_portions': {checkpoint: portions}}.
"""
import csv
import json
from pathlib import Path


def load(folder=Path(__file__).parent):
    data = json.loads((Path(folder) / "data.json").read_text(encoding="utf-8"))
    cases = Path(folder) / "cases.csv"
    if cases.exists():
        with cases.open(encoding="utf-8", newline="") as f:
            data["cases"] = [{k: _number(v) for k, v in row.items()} for row in csv.DictReader(f)]
    return data


def _number(text):
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            pass
    return text


def solve(data, risk_weight=None):
    raise NotImplementedError("TODO_MEMBER")


def evaluate(decision, data, risk_weight=None):
    raise NotImplementedError("TODO_MEMBER")


def violated(decision, realisation, data):
    raise NotImplementedError("TODO_MEMBER")


if __name__ == "__main__":
    print(json.dumps(solve(load())))
