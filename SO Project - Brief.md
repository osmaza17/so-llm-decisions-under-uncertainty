---
Date: 2026-12-23
MOCs:
  - "[[ORRA MENTION IN 3A - PROJECT]]"
  - "[[SO - Stochastic Optimization]]"
  - "[[SO Project - LLMs and Decisions under Uncertainty]]"
aliases:
Cover:
Description: "Brief of the group project of Stochastic Optimization (SO), explained, with its sources: where the problems can come from, the reading list and the tools."
Private:
Favorite:
---
The original brief is [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], by Yiping Fang.


# THE QUESTION
A manager describes a problem with uncertainty, without technical vocabulary. Can an LLM turn it into the right stochastic optimization model and give a good decision?

Most published work tests LLMs on deterministic models. Real decisions are made before the uncertainty is revealed, and nobody really knows yet whether LLMs handle recourse, chance constraints and risk.[^1]


# THE WORK
- [ ] Write at least 10 word problems, each with its verified reference model.
- [ ] Ask several LLMs to formulate and solve them.
- [ ] Measure and classify their errors.
- [ ] Bonus: build an agent that catches or repairs those errors.[^2]


# WHERE THE PROBLEMS COME FROM
The brief gives no list of problems and no source to take them from. We invent them, or we adapt a known one to a new setting with new data.

At most 3 can be adapted textbook examples, because the LLMs have very likely memorised the farmer problem and the classic newsvendor. The results are reported separately by origin.

The minimum variety is this:[^3]

| Class | Minimum |
|---|---|
| Two-stage with recourse, LP or MILP | 3 |
| Individual or joint chance constraints | 2 |
| Risk-averse objective, CVaR or mean-risk | 2 |
| Free choice: static, multistage, robust or DRO | 3 |


# THE PROBLEM CARD
- [ ] The text, of 150 to 500 words, written the way a manager would. It never says «two-stage», «recourse», «scenario» or «chance constraint», because recognising the structure is the job of the LLM.
- [ ] The data, in CSV or JSON: the scenarios with their probabilities, or a distribution with a sample.
- [ ] The reference formulation, with its Python code. It must be our own: if an LLM writes it, we test the LLM against itself.
- [ ] The reference results, with their checks.
- [ ] The metadata: class, origin, author and notes on the difficulty and the pitfalls.[^4]


## The Example of the Brief
GreenCrate orders trays of herbs at 2.10 euros on Monday, before knowing the demand of Saturday. It sells each box at 6, buys the missing ones at 4.80 and gets rid of the unsold ones at 0.60. The demand is 400, 550 or 700 boxes, with probabilities 0.3, 0.5 and 0.2.[^5]

| Measure | What it is | Value |
|---|---|---|
| RP | Optimum of the stochastic model, with 550 trays | 1938.00 |
| EEV | Expected profit when ordering the mean demand, 535 | 1916.40 |
| WS | Expected profit with perfect information | 2086.50 |
| VSS, RP minus EEV | Value of the stochastic model | 21.60 |
| EVPI, WS minus RP | Value of perfect information | 148.50 |


## How to Verify a Reference
- [ ] Two-stage: with a profit, EEV is at most RP, and RP is at most WS. With a cost, the order is reversed. The card reports EVPI and VSS.
- [ ] Chance constraints: the violation simulated on a new sample respects the allowed level.
- [ ] Risk measures: with a risk weight of 0, the model gives the risk-neutral solution.
- [ ] The whole team checks every card, because a wrong reference invalidates every score computed against it.[^6]


# THE EXPERIMENT
- [ ] At least three LLMs: GPT-6, Gemini 3.1 Pro and DeepSeek-V4-Pro with thinking. We record the name of the model and the date.
- [ ] At least two ways of asking. The direct one says «formulate and solve». The structured one asks for the sets, the parameters, the decisions and their timing, the uncertainty, the model and the code.
- [ ] Each answer gives the formulation, runnable code and the first-stage decision in JSON.
- [ ] Every combination runs once, and at least 5 problems run 3 times.
- [ ] The problems, the prompts and the metrics are fixed before the first run, and they do not change afterwards.[^7]


# THE METRICS
- [ ] Whether the code runs.
- [ ] The relative gap with the reference optimum. Up to 1 % counts as a match.
- [ ] A structural score, from a checklist with partial credit.
- [ ] The regret of the decision.
- [ ] The codes of the errors.[^8]

The regret says how much worse the decision of the LLM is. We fix its first stage $\hat{x}$ in our model, solve the recourse and compare it with the optimum $x^*$, when minimising:

$$\text{Regret}(\hat{x})=\frac{F(\hat{x})-F(x^*)}{|F(x^*)|}$$

An infeasible decision is recorded as infeasible. A wrong model can still give a decision that is almost right: in GreenCrate, ordering the mean is an E1 error with only 1.1 % of regret.[^9]

| Code | Error |
|---|---|
| E1 | Uses the mean instead of the distribution |
| E2 | Forgets the recourse |
| E3 | Decides with information of the future (non-anticipativity) |
| E4 | Puts a decision in the wrong stage |
| E5 | Weighs the scenarios wrongly |
| E6 | Mishandles a chance constraint |
| E7 | Gets the risk measure wrong |
| E8 | Omits or invents a constraint |
| E9 | Gets the objective wrong |
| E10 | The model and the code do not match |
| E11 | Error in the data or the units |
| E12 and beyond | Our own codes |

The report gives the frequency of each code per model and per prompt, and 2 or 3 failures in depth.[^10]


# THE DELIVERABLES
- [ ] First, the benchmark package: one zip per group, named after its members, with one folder per problem. Each folder holds `description.md`, the data, `reference.tex`, `reference.py`, `results.json` and `metadata.yaml`.
- [ ] Then, the experiment log, with every prompt and raw answer, the model and the date.
- [ ] The scoring sheet, with one row per run.
- [ ] A report of at most 10 pages, plus the contribution of each member and an appendix.
- [ ] Everything goes to the Nextcloud folder of the course. Its link is in [[Practical Information for SO]].[^11]

The dates and the grading are in [[Practical Information for SO]].


# THE BONUS
The agent takes the answer of the LLM, runs its code, checks it and returns the feedback. The checks come from the error codes, such as a solution equal to the one of the mean value (E1).[^12]
- [ ] 3 points: a working loop with automatic checks that improves the results on our own benchmark.
- [ ] 4 points: the improvement also shows on the problems of another group.
- [ ] 5 points: a clear improvement on the problems of another group and on unseen ones, with a demo.[^13]


# THE USE OF AI
AI assistants may help with the code and the text, and the agent may be built with Codex or Claude Code. The reference formulations are ours, and every use of AI is declared.[^14]


# SOURCES
A problem from any of these public sources may be in the training data of the LLMs.


## Textbooks
- [ ] [[SO Introduction to Stochastic Programming - Birge and Louveaux.pdf]]: chapter 1 has worked cases on farming, finance, capacity expansion, manufacturing quality and routing. Section 2.7 treats probabilistic programming, and section 2.8 is a modelling exercise.
- [ ] [[SO Lectures on Stochastic Programming - Shapiro, Dentcheva and Ruszczyński.pdf]]: the other textbook of the course.


## Lectures
- [ ] [[SO Lecture 1 - Introduction.pdf]]: gasoline production, routing and Pierre's planting plan.
- [ ] [[SO Lecture 2 - Static and Two-Stage Stochastic Programs.pdf]]: pooled blood testing, the newsvendor and the design of a network capacity.
- [ ] [[SO Lecture 4 - Sample Average Approximation.pdf]]: the height of a dike against floods.
- [ ] [[SO Lecture 6 - Optimization Models with Probabilistic Constraints.pdf]]: a production plan with a chance constraint.


## Public Datasets
- [ ] [Stochastic Programming Datasets of Huseyin Topaloglu](https://people.orie.cornell.edu/huseyin/research/sp_datasets/sp_datasets.html), at Cornell: electricity planning, two kinds of fleet size planning and product distribution, with their data.
- [ ] [The code and the data of the paper of Talebi](https://github.com/Amirreza-96/LLM-SO-manuscript), which tests LLMs on stochastic problems, as this project does.


## Reading List of the Brief
- [ ] A. Talebi, [Large Language Model-Based Automatic Formulation for Stochastic Optimization Models](https://arxiv.org/abs/2508.17200).
- [ ] A. AhmadiTeshnizi, W. Gao and M. Udell, [OptiMUS: Optimization Modeling Using MIP Solvers and Large Language Models](https://arxiv.org/abs/2310.06116).
- [ ] [Opti-Agent-Bench: Benchmarking End-to-End Optimization R&D Agents on Real-World Business Problems](https://arxiv.org/abs/2607.10768).[^15]


## Tools
- [ ] Python with RSOME. Free solvers are enough, and Gurobi and MOSEK give free academic licences.
- [ ] A free chat interface is enough to ask the LLMs. An API is optional.
- [ ] A starter kit with an example card, a scoring script, the structured prompt and the scoring sheet, which the brief promises.[^14]

___

___

[^1]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 2.
[^2]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 3.
[^3]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 9.
[^4]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], pages 5 and 18.
[^5]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], pages 6 to 8.
[^6]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], pages 4 and 8.
[^7]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 10.
[^8]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 11.
[^9]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 12.
[^10]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 13.
[^11]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 16.
[^12]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 14.
[^13]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 15.
[^14]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], pages 14 and 18.
[^15]: [[SO Mini-Challenge - Can LLMs Model Decisions under Uncertainty.pdf]], page 19.
