# Task 4 — Analysis

All numbers come from `results/table.csv` and `results/per_task.csv`, built by
`evaluate.py` from the rows in `results/raw/`; the run directories in `logs/` are the runs
those rows are based on.

**Runs.** `openai.gpt-4o-mini`: **3 runs × 10 bench tasks × 3 configurations** (30 task-runs per
configuration). `openai.gpt-6-luna`: **2 runs × 10 tasks × 3** (20 per configuration). **150
task-runs total**, cache off for every one of them, ~$0.50 on the gateway. Every configuration
gets the same budget: 30 steps / 400k prompt tokens per task; `reflexion` splits 30 over up to
3 attempts = 10 steps each.

**One row was re-run.** `react_thought`/luna/`bench06` run 1 hit a gateway `400 Request blocked`
—an infrastructure error, not a model failure, and it was recorded as `stop_reason: "error"`.
It was re-run once (passed, 8 steps) and that row replaced; without it the table would report
0.95 for a loop that in fact solved 20/20.

## Results

| model | loop | runs | n | success | run-to-run sd | steps | tokens | wall s | cost/task | **cost/success** |
|---|---|---|---|---|---|---|---|---|---|---|
| 4o-mini | `act_only` | 3 | 30 | **0.567** | 0.047 | 11.1 | 48.2k | 18.1 | $0.0045 | **$0.0079** |
| 4o-mini | `react_thought` | 3 | 30 | **0.567** | 0.047 | 12.2 | 72.0k | 27.0 | $0.0067 | $0.0119 |
| 4o-mini | `reflexion` | 3 | 30 | **0.433** | 0.047 | 26.4 | 91.9k | 64.1 | $0.0098 | $0.0226 |
| luna | `act_only` | 2 | 20 | 1.000 | 0.000 | 7.5 | 31.0k | 16.0 | $0.0015 | $0.0015 |
| luna | `react_thought` | 2 | 20 | 1.000 | 0.000 | 7.8 | 33.7k | 18.1 | $0.0017 | $0.0017 |
| luna | `reflexion` | 2 | 20 | 1.000 | 0.000 | 18.9 | 84.2k | 55.6 | $0.0043 | $0.0043 |

The `sd` column is the standard deviation of the **per-run** success rates (3 values for
4o-mini, 2 for luna) — that is the noise any difference has to beat.

### How much of the benchmark can even separate the loops

Of the 30 task-runs per configuration on 4o-mini, **18 are fixed**: `bench03`, `bench04`,
`bench10` failed for *every* loop in *every* run (0/3 each), and `bench01`, `bench06`,
`bench07` passed for every loop in every run (3/3 each). Only **12 task-runs** (tasks 02, 05,
08, 09 × 3 runs) carry any signal at all. That is why success rate is reported with its
per-run spread and not treated as a ranking.

Paired on the same task and run, `act_only` and `react_thought` agree on **8/10 tasks on
4o-mini and 10/10 on luna** — 18 of 20 task-cells identical. The two that differ cancel:
`bench05` favours `react_thought` (0/3 vs 1/3), `bench08` favours `act_only` (2/3 vs 1/3).

### Success by feedback type (4o-mini, from `tasks.json`)

| feedback | tasks | `act_only` | `react_thought` | `reflexion` |
|---|---|---|---|---|
| failing-test | 01, 02 | **1.00** (6/6) | **1.00** (6/6) | 0.83 (5/6) |
| issue-only | 03–08 | **0.44** (8/18) | **0.44** (8/18) | 0.33 (6/18) |
| misleading | 09, 10 | **0.50** (3/6) | **0.50** (3/6) | 0.33 (2/6) |

On luna every cell is 1.00 (2/2) — the model is at ceiling, so luna separates nothing and only
prices the loops.

## The two axes

| | commit | self-correcting |
|---|---|---|
| **eager** | `act_only` | — |
| **slightly deliberate** | `react_thought` | — |
| **deliberate** | — | `reflexion` |

- **eager ↔ deliberate.** `act_only` is the most eager: no reasoning is required, tools are
  called directly. `react_thought` is one notch more deliberate — a forced `thought` argument on
  *every* tool call, so the loop cannot act without stating a reason. `reflexion` is deliberate
  in *structure* (attempt → grounded check → critique → re-attempt) but inside one attempt it is
  exactly as eager as `react_thought`.
- **commit ↔ self-correcting.** `act_only` and `react_thought` commit: one attempt, done.
  `reflexion` self-corrects — but its correction signal is `./run_checks.sh` **plus** the agent's
  own `repro.py`. On the six issue-only tasks the project's checks pass before *and* after the
  fix, so without `repro.py` there would be no signal at all; that is why the evaluator requires
  both, and why `repro.py` is written before the first edit and survives the rollback between
  attempts.

## Which pattern for which kind of task

Argued from feedback quality and error tolerance, not the overall average:

- **Reliable signal (failing-test, 2 tasks).** Every loop reaches ≥0.83. When the project's own
  tests already fail on the buggy code, the expensive machinery has nothing to add — take the
  cheapest loop (`act_only`, 18 s/task).
- **No signal (issue-only, 6 tasks — the majority).** This is where `reflexion` is weakest
  (0.33 vs 0.44). Its evaluator cannot lean on the project's tests, so everything rides on the
  agent producing a valid `repro.py`; in **11 of 30** task-runs at least one attempt had no
  `repro.py` at all, which dooms those attempts by construction. **Do not run a self-correcting
  loop against tasks where the evaluator cannot see a failure** — spend the budget on a better
  model or more samples instead.
- **Misleading signal (2 tasks).** `reflexion` drops to 0.33 against 0.50. Its critique is
  grounded in the *misleading* check output, so each retry inherits the wrong hypothesis; a
  self-correcting loop amplifies a bad signal rather than damping it.
- **Strong model.** At luna's ceiling all three are 1.00, so the only question is price:
  `act_only` does it for 31k tokens and 16 s, `reflexion` for 84k and 56 s — **2.7× the tokens
  and 3.5× the wall-clock for the same result.**

## The act-only ablation

**Removed:** the forced visible `thought` argument on every tool call, and the prompt rule that
demands it.

**Could not remove:** luna's hidden reasoning (the gateway ignores `reasoning_effort`), and
whatever the model writes voluntarily. So this ablation deletes the *visible* reasoning only —
it is not a reasoning-free agent.

**Result:** deleting the visible reasoning did **not** cost success —
`act_only` = `react_thought` = **0.567** on 4o-mini and **1.000** on luna — while using **33%
fewer tokens** (48.2k vs 72.0k), **33% less wall-clock** (18.1 s vs 27.0 s) and costing **33%
less per successful task** ($0.0079 vs $0.0119).

**Does it match the lecture?** No. The claim that ReAct's explicit thought → action →
observation beats acting without it is **not supported by this measurement**. What the data
does support: visible per-call reasoning is *not necessary* on this suite, and it is strictly
more expensive. With n = 3 (4o-mini) and n = 2 (luna) we cannot claim the reverse either — the
honest statement is *no detectable difference in success, a clear difference in cost*.

## Reflexion: self-correction or budget exhaustion?

The sheet's question, answered from `policy_stats.attempts` with the **grader's** verdict
(`row.success` = hidden tests), which is what "solved" means:

| | 4o-mini (30 task-runs) | luna (20) |
|---|---|---|
| solved only on attempt 2 or 3 | **8** | **11** |
| …of which attempt 1 stopped at `max_steps` | **7** | **11** |
| …attempt 1 handed in a fix that failed the hidden tests | **1** | **0** |
| task-runs where an attempt had no `repro.py` | **11** | **0** |
| our evaluator never endorsed the final code, hidden test passed | 7 | 5 |
| final attempt ended at `max_steps` | 24 | 5 |

**18 of the 19 late successes were the first attempt running out of its 10-step slice — not
self-correction.** Exactly **one** task-run out of all 50 was "attempt 1 handed in a fix, it
failed, a retry fixed it", and it is on the weak model. On 4o-mini, 24 of 30 final attempts
ended at `max_steps`: 10 steps is not enough to read the issue, write a repro, find the cause,
edit, verify and submit, so the loop spends its whole budget re-starting rather than correcting.

The evaluator is also stricter than the grader, and that is counted rather than hidden: on
4o-mini `reflexion`'s own checks endorsed only 6 of the 13 runs the hidden test passed (5 of
them on the first attempt, 1 on the third) — in 7 cases the agent's verification never went
green even though the final workspace was correct; on luna the same happens in 5 of 20. Those
runs are a success for the grader and a failure for our own signal, which is the price of
demanding a `repro.py` on tasks where the project's own checks pass either way.

## Selection, one sentence each

- **Reliable tests → cheapest committing loop** (`act_only`): the grounded machinery adds cost
  without adding success.
- **Weak or no test signal → do not self-correct**: 0.33 vs 0.44 on issue-only tasks, at 2.9×
  the cost per successful task.
- **Strong model → `act_only`**: 1.00 in both runs like the others, at a third of the tokens and
  a third of the wall-clock.

**Honest limits.** n = 3 and n = 2; 6 of 10 tasks are at ceiling or floor for 4o-mini so only 12
task-runs can differ; luna's hidden reasoning could not be switched off; and the `repro.py`
requirement is a real cost of *our* grounded evaluator that a different grounding choice would
price differently.
