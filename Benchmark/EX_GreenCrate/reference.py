"""Reference of GreenCrate, the worked example of the brief (page 7). The interface is explained in Code/README.md."""
import csv
import json
from pathlib import Path

import gurobipy as gp


def load(folder=Path(__file__).parent):
    data = json.loads((Path(folder) / "data.json").read_text(encoding="utf-8"))
    with (Path(folder) / "cases.csv").open(encoding="utf-8", newline="") as f:
        data["cases"] = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]
    return data


def _model(data, fixed=None):
    with gp.Env(params={"OutputFlag": 0}) as env, gp.Model(env=env) as m:
        x = m.addVar(name="trays")
        profit = -data["tray_cost_per_box"] * x
        for case in data["cases"]:
            y, z = m.addVar(), m.addVar()
            m.addConstr(x + y - z == case["demand"])
            profit += case["probability"] * (data["price_per_box"] * case["demand"] - data["wholesaler_cost_per_box"] * y
                                             + data["restaurant_price_per_box"] * z)
        if fixed is not None:
            m.addConstr(x == fixed)
        m.setObjective(profit, gp.GRB.MAXIMIZE)
        m.optimize()
        return (m.ObjVal, x.X) if m.Status == gp.GRB.OPTIMAL else None


def solve(data, risk_weight=None):
    objective, trays = _model(data)
    return {"objective": objective, "decision": {"trays": trays}}


def evaluate(decision, data, risk_weight=None):
    solution = _model(data, fixed=decision["trays"])
    return solution and solution[0]


if __name__ == "__main__":
    print(json.dumps(solve(load())))
