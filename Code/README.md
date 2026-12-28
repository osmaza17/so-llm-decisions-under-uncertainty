# Scripts of the SO mini-challenge

They need Python 3.11 or later with `gurobipy`, `numpy`, `scipy`, `pandas` and `pyyaml`, and a Gurobi licence. The prompts tell the LLM that its program can use the first four. Run the scripts from the project folder.

| Step | Command | What it does |
|---|---|---|
| 1 | `python Code/check_reference.py P01` | Checks the reference that a member wrote, and writes `results.json` |
| 2 | `python Code/freeze.py --sign P01 "Pierre Simon"` | Signs the review of a card, as it is now |
| 3 | `python Code/freeze.py` | Freezes the problems, the prompts and the metrics. `--check` finds later changes |
| | `python Code/freeze.py --amend "reason"` | After the freeze: accepts a corrected script or setting. The runs stay valid |
| | `python Code/freeze.py --discard P03 "reason"` | After the freeze: accepts a corrected card, and discards its runs |
| 4 | `python Code/run_llms.py` | Shows the plan and, after the freeze, writes every prompt in `Runs/`. `--send` calls the models and costs money |
| 5 | `python Code/blind.py` | Prepares the sheets where two members score each answer without the name of the model |
| 6 | `python Code/score.py` | Runs each program apart, and writes `scoring_sheet.csv`, `summary.csv` and `repeats.csv` |
| 7 | `python Code/build_package.py` | Builds the zip of the first delivery, or lists what is missing |

`python Code/test_pipeline.py` tests all of them in a temporary copy, with GreenCrate, small invented cards and a false provider. It calls no LLM.

## How a member writes a reference

1. Read `description.md` and the data of the card, and write the model by hand in `reference.tex`. The brief forbids a reference written by an LLM.
2. Write `solve` and `evaluate` in `reference.py`, and `violated` if the stub has it. `Benchmark/EX_GreenCrate/reference.py` is a complete example.
3. Delete the `TODO_MEMBER` marks and run step 1. Solve integer models with `MIPGap` at `1e-6`.
4. In `metadata.yaml`, write your full name in `author` and `reference_written_by`, and the traps of the card in `pitfalls`.
5. Another member models the card from its text alone, without opening the reference. Write the name in `solved_by`, and the two optimal values in `blind_value` and `reference_value`.
6. The three members review the card, and each one signs it with step 2, after everything else.

## The interface

- `load()` returns `data.json` as a dictionary, with the rows of `cases.csv` in `data["cases"]`.
- `solve(data, risk_weight=None)` returns `{"objective": number, "decision": {key: value}}`, with the keys of `answer_keys.json`. `risk_weight=0` asks for the risk-neutral solution (brief, page 8), and only the risk-averse cards use it.
- `evaluate(decision, data, risk_weight=None)` returns the objective of that decision, or `None` if it is not allowed.
- `violated(decision, realisation, data)` returns `{name: True if it fails}` for one realisation. One failure is enough to count the realisation as failed. With `promises: separate` in `metadata.yaml`, each name is counted apart.
- **Tolerance:** a limit counts as kept if it is exceeded by at most `1e-4 * max(1, abs(limit))`.
- **Averages:** the checker also calls `solve` with one single case and with the average of the cases, which may not be whole. If the reference does not accept it, the checker rounds the columns that only have whole numbers and says so.

## What the checker cannot see

It asks the reference about itself, so it finds a slip of the code and not a wrong model. A forgotten constraint, a wrong cost or a reference that is too careful can pass.

The blind check finds more, and not everything: some limits of the texts do not change the best answer. **So read each sentence of the text against the reference, one by one, before you sign.**
