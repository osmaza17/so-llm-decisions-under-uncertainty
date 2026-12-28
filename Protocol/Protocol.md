# Evaluation protocol of the SO mini-challenge

Status: proposal of 28 December 2026. The group has not approved it yet. It must be frozen before 20 January 2027 (brief, page 10).

## 1. What we ask

- Problems: P01 to P10. GreenCrate is only an example to test the scripts.
- Models: GPT-6, Gemini 3.1 Pro and DeepSeek-V4-Pro with thinking (brief, page 10). Each run records the exact name of the model, its thinking effort and the date. We propose the effort `high` for the three.
- Prompts: `prompt_direct.md` and `prompt_structured.md`. Both end with `answer_format.md`, so the only difference is the list of steps.
- Repeats: every combination once, and three times on P01, P04, P07, P09 and P10, one problem or more of each family. That is 60 runs plus 60 repeats.
- Each run is a new conversation with no memory, no personal instructions, no tools and no web search.
- The LLM sees `description.md`, `data.json`, `cases.csv` and `sample.csv` if they exist, the time limit of its program, and the meaning of the answer keys. It never sees the metadata, the name of the folder or the reference.

The answer keys say which decision has to be taken now. This gives the LLM a small part of the timing. We accept it, because without fixed names we cannot compute the regret automatically, and the report must say it.

## 2. Metrics

| Metric | How it is computed | Who |
|---|---|---|
| Executes | The program ends without an error, before the time limit, and its last line is the JSON | Script |
| Objective gap | abs(objective of the program - reference) / abs(reference). Up to 1 % is a match, if the reference allows the decision | Script |
| Decision regret | We fix the decision in our reference, let it do the rest as well as possible, and divide the loss by abs(reference). It has a sign: a negative regret says that our reference is not the best | Script |
| Infeasible | Our reference does not allow the decision. There is no regret, and it is counted apart | Script |
| Wrong format | The decision is not made of finite numbers, whole where we ask it, with our keys. It is not counted as infeasible | Script |
| Structural score | The checklist of section 3, from 0 to 10 | Two members, in the sheets of `Blind/` |
| Error codes | The rules of section 4 | Two members, in the same sheets. The script suggests E1, E6 and E12 |

**One tolerance for every card.** A limit counts as kept if it is exceeded by at most `1e-4 * max(1, abs(limit))`, and a number counts as whole if it is at most `1e-4` away from a whole one. The references use the same rule, so a rounding does not make a right answer infeasible.

**Several programs in one answer.** We ask for one block. If there are more, the script tries the last one, then all of them joined, then the others from the end, and the sheet says which one gave the result.

**Ties.** In P09, an answer with another number of tickets and the same average profit has a regret of 0, and it gets the same score as the answer with the smallest number.

**Provider errors.** If the provider says that the reply is an error, it is not an answer of the LLM, and it is not scored.

**Repeats.** The summary first averages the repeats of a combination of problem, model and prompt, so a problem with three repeats does not count three times. `repeats.csv` gives the variation between them.

**Only what the program prints counts.** The LLM has no tools, so it cannot know the numbers of its own program. Numbers written in its text are guesses, and they are not scored. If the program fails, the run has no gap and no regret.
A match is not a proof that the model is right: in GreenCrate, three equal probabilities give a gap of 0.15 % with a wrong model.

## 3. Structural checklist

Each item gives 0 (wrong or absent), 1 (partly right) or 2 (right).

| Item | Right (2) | Partly right (1) |
|---|---|---|
| S1 Decisions | All the decisions of the text, with the right domain | One is missing, or a domain is wrong |
| S2 Timing | Each decision depends only on what is known at its moment | The order is right in words and wrong in the model, or one decision is misplaced |
| S3 Uncertainty | The uncertain data and their description are the ones of the card | The right data with a wrong weight or distribution |
| S4 Objective | All the terms, the sign and the way of judging the outcomes | One term is missing or wrong |
| S5 Constraints | All of them, and none invented | One is missing, wrong or invented |

`python Code/blind.py` gives each answer a code without the name of the model. Two members fill in one sheet each. If they differ, they discuss it and write the agreed value and the reason in the third sheet. An answer can still name its own model in its text.

## 4. Error codes

An answer can have several codes. Give a code only if you can quote the line of the answer that shows it.

| Code | Give it when |
|---|---|
| E1 Mean-value substitution | The model replaces an uncertain quantity by its average |
| E2 Missing recourse | The text allows a reaction after the uncertainty is known, and the model does not have it |
| E3 Non-anticipativity violation | A decision taken before the uncertainty is known takes a different value in each case |
| E4 Wrong stage | A decision is taken at another moment than the text says, and E3 does not describe it |
| E5 Scenario weighting | The probabilities are wrong, absent or do not add up to one |
| E6 Chance constraint mishandled | The allowed share of failures is ignored, applied to the wrong event, or computed wrongly |
| E7 Risk-measure error | The rule about bad outcomes is ignored, or it is another measure than the one of the text |
| E8 Constraint omitted or invented | A constraint of the text is absent, or the model has one that the text does not support |
| E9 Objective error | A term, a sign or the sense of the objective is wrong, and E1, E5 and E7 do not describe it |
| E10 Model-code mismatch | The program does not compute the written model |
| E11 Data or units error | A number or a unit is copied or converted wrongly |
| E12 No usable answer (ours) | There is no program, or it fails for a reason that is not the model |
| E13 Uncertainty set error (ours) | A range without probabilities is treated as a distribution, or the limit on how many quantities change at once is ignored |

One mistake gets one code, the first of the table that describes it. Two independent mistakes get two codes. An answer without mistakes gets `none`.

## 5. The check of a reference

`check_reference.py` asks the reference about itself: `solve`, `evaluate` and `violated` have the same author. It finds a slip of the code. **It does not find a model that answers another question than the text.** A forgotten constraint, a wrong cost or a reference that is too careful can pass every check.

So the check by a second member is compulsory:

1. A member who did not write the reference models the card from its text and its data alone.
2. Both write their optimal values in `blind_check` of `metadata.yaml`. They must agree with a difference of 0.1 % at most.
3. If they differ, the two members look for the ambiguous sentence or the error, and correct it before the freeze.
4. The three members review the card and sign it with `freeze.py --sign`. A later change of the card cancels the signatures.

**Read each sentence of the text against the reference, one by one.** Some limits of the texts do not change the best answer. So a reference that forgets one of them can have the right value, and neither the checker nor the blind check sees it.

**New draws, out of sample.** P05 and P10 have a simulation with new draws. The other cards have none, because their text gives the full distribution: a list of all the cases (P01 to P04, P06, P07 and P09) or exact probabilities (P08). There the average and the violation are exact, and a new sample would only add noise. The brief lists this kind of evaluation on page 4, so ask Yiping Fang if this reason is enough.

## 6. The freeze

1. The ten cards pass section 5, and `api_id` and `effort` of the three models are written in `experiment.json`.
2. The group approves this document.
3. `python Code/freeze.py` writes `frozen.json` with the fingerprint of two groups of files. The **frozen** group is the ten cards, the 20 prompts that the LLMs receive and this document. The **tools** group is the scripts, `experiment.json` and the `results.json` of each card. It refuses if something of step 1 is missing.
4. Nothing enters `Runs/` before the freeze. A run made by hand needs its exact model, its effort, its date after the freeze and the frozen prompt, or the sheet marks it as not valid.
5. **A script or a setting needs a correction:** `freeze.py --amend "reason"`. The runs stay valid, and everything is scored again with the same scripts. After a change of `common.py`, `check_reference.py` or `samplers.py`, run `python Code/check_reference.py all` before `--amend`, which refuses without it. Two settings cannot be amended: the names of the models, because they name the runs, and `code_timeout_seconds`, because the prompts contain it.
6. **A card was wrong:** correct it, check it and sign it again, and then `freeze.py --discard P03 "reason"`. The runs of that problem go to `Discarded/` and must be done again. The other runs stay valid.
7. The two prompts and this document do not change after the freeze.
8. `amendments.json` keeps the date and the reason of each correction, and the report lists them all.
