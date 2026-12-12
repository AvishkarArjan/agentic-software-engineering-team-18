# Group 18 — Lab 2: What the Agent Keeps, and What It Costs

Agentic Software Engineering · WS 2026/27 · Paderborn University

## Members

| Name | Matriculation Number |
|---|---|
| Parastoo Nasiri | 4117674 |
| Annie Dcruz | 4038408 |
| Sophika Sathish Kumar | 4054633 |
| Parsa Zahedi | 4107873 |
| Avishkar Arjan | 4108203 |

This folder contains the group's **Task 1 – Context policies**, **Task 2 – Long-term memory**, **Task 3 – Economics**, and **Task 4 – Agent types (optional bonus task)** work.

## Setup

```bash
# Python 3.11+; run everything from this folder
uv sync                       # or: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env          # put your personal UPB AI Gateway key into .env (never commit or submit it)
```

The gateway (`ai-gateway.uni-paderborn.de`) only works from the university network or via the
university VPN.

## Task 1 — context policies (P0–P3)

The provided `mini_agent/policies.py` contains the unchanged P0 Full Replay baseline.
The additional policies are registered through the existing `ContextPolicy` seam and
loaded with `--extra-modules`:

| Policy | Implementation | Focused tests | Explore result |
|---|---|---|---|
| P0 Full Replay | `mini_agent/policies.py` (provided baseline) | P0 behavior is also covered by the regression test in `tests/test_sliding_window_policy.py`; there is no separate P0 test module | `task1_short_term/results/p0_fullreplay_20261202_150350.json` |
| P1 Sliding Window | `task1_short_term/policies.py` | `tests/test_sliding_window_policy.py` | `task1_short_term/results/p1_sliding_window_20261206_163600.json` |
| P2 Observation Shaping | `task1_short_term/observation_shaping.py` | `tests/test_observation_shaping_policy.py` | `task1_short_term/results/p2_observation_shaping_20261209.json` |
| P3 Compaction | `task1_short_term/compaction.py` | `tests/test_compaction_policy.py` | Approved baseline: `task1_short_term/results/p3_compaction_7500_baseline_20261209.json` |

P0–P3 task-level logs and the per-run result records are under
`task1_short_term/logs/`, alongside the matching aggregate JSON files in
`task1_short_term/results/`. This scoped Task 1 evidence location is an integration
decision modeled on the documented Task 4 layout; the project instructions do not
specify an exact Task 1 evidence directory. Generated workspace copies are omitted.
The earlier incomplete P0 logs are retained separately as historical evidence and
are not the completed P0 measurement. The completed P0 run has a runner log and
`P0_REPORT.md`. P0 is the only policy with a runner-level stdout/exit-code log;
P1, P2, and P3 do not have runner-level logs.

### Recorded Explore results

Each row below is one recorded 7-question × 3-run Explore evaluation with
`openai.gpt-6-luna`, `memory=none`, `loop=react`, context limit 8,000, and cache
off. These are observed runs, not proof of a causal policy effect.

| Policy/configuration | Success rate (task-runs) | pass@1 | pass@3 | Peak context size (tokens) | Number of steps (total) | Prompt tokens | Completion tokens | Calls | Wall time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P0 Full Replay | 15/21 (71.4%) | 15/21 (71.4%) | 6/7 (85.7%) | 11,074 | 100 | 254,375 | 10,994 | 95 | 229.0 s |
| P1 Sliding Window (`keep_last=6`) | 15/21 (71.4%) | 15/21 (71.4%) | 5/7 (71.4%) | 10,423 | 98 | 267,150 | 9,638 | 92 | 253.1 s |
| P2 Observation Shaping | 12/21 (57.1%) | 12/21 (57.1%) | 5/7 (71.4%) | 8,532 | 168 | 489,174 | 15,495 | 160 | 368.2 s |
| P3 approved baseline (`token_threshold=7500`, context limit 8000) | 17/21 (81.0%) | 17/21 (81.0%) | 7/7 (100%) | 11,603 | 120 | 394,045 | 15,811 | 124 | 369.4 s |

The success column counts successful task-runs out of 21. **pass@1** is the
success rate averaged over the three runs (successful task-runs out of 21);
**pass@3** is the share of questions solved in at least one of the three runs
(questions out of 7), so the gap between them shows how much a policy's result
depends on the run. Peak context size is the maximum
`peak_context_tokens` across the 21 task-runs; Number of steps is their sum.
These are direct calculations from each aggregate JSON's per-question rows.

### Context budget breakdown (csv)

`results/budget_breakdown.csv` splits one long trajectory's context into its
components at the **first** and the **last** model call, as required by the lab
sheet. The trajectory is picked automatically: the script takes the task with the
highest `wall_clock_s` in the P0 completed run (run 3, `explore_unused_stages`,
29.25 s).

| Component | Start (step 1) | End (step 7) |
|---|---:|---:|
| system prompt | 133 | 133 |
| task prompt | 63 | 63 |
| tool schemas | 867 | 867 |
| conversation history (assistant) | 0 | 241 |
| tool observations | 0 | 6,232 |
| scratchpad / notes | 0 | 0 |
| **total** | **1,063** | **7,536** |

Observations grow from 0 to 82% of the context — the transcript, not the
instructions, is what eventually hits the 8,000-token limit. The trajectory wrote
no notes, so the scratchpad row is 0 here. `results/budget_breakdown_p3.csv` is
the same split for the approved P3 compaction baseline's longest trajectory
(75.28 s, `explore_unused_stages`), where the scratchpad row is 266 tokens at the
end because the summary is kept as a message.

Reproduce both from the committed logs (no gateway needed):

```bash
python task1_short_term/budget_breakdown.py                    # -> results/budget_breakdown.csv
python task1_short_term/budget_breakdown.py \
  --root task1_short_term/logs/p3_compaction_7500_baseline_20261209 \
  --out  task1_short_term/results/budget_breakdown_p3.csv
```

The numbers are the same ones already reported in
`task1_short_term/results/P0_REPORT.md` ("Context-budget sample").

### Task 1 analysis

#### A. Information loss in a P3 compaction

In the approved P3 run for `explore_unused_stages`, the `llm.jsonl` event at
`prepare_step=14` records a successful compaction that removed steps 7–11 and
retained steps 12–13. The associated `notes.md` kept high-level findings and
candidate registry names, but not the following concrete details from the
removed tool observations:

1. `tests/unit/test_clip_max_amount.py` imports and instantiates
   `ClipMaxAmount`, and checks `get_stage("clip_max_amount")`.
2. `tests/unit/test_filter_eq_amount.py` imports and instantiates
   `FilterEqAmount`, and checks `get_stage("filter_eq_amount")`.
3. `tests/integration/test_pipeline_end_to_end.py` constructs `Pipeline()` and
   runs it on `[{'value': 3, 'score': -2}]`.

The first two examples were in older search observations removed by the
successful compaction at prepare step 14. The later trace searches test
references again and recovers those lookup lines; it does not establish whether
either positive example was necessary to the final answer. The exact input in
item 3 was present in the test-file read at step 5 and was read again in steps
6–8. The successful compaction at prepare step 9 removed steps 3–6 but retained
steps 7–8, which still contained the exact input. The successful compaction at
prepare step 14 then removed steps 7–11, so that is when the input-bearing reads
left active conversation history. The later trace does not repeat that exact
input. It appears unrelated to the requested list of untested registry names,
but the trace cannot establish whether it influenced the agent before removal.
The final task result is
successful in the corresponding task result JSON. Evidence: in the original
experiment output, the selected task trace, result, and scratchpad are at
`logs/p3_compaction_7500_baseline_20261209/explore_compaction_none_react_20261209_151437_run1/explore_unused_stages/`;
the selected `llm.jsonl` trace and `result.json` are also included under
`task1_short_term/logs/p3_compaction_7500_baseline_20261209/` (the scratchpad
file itself is not included in the scoped Task 1 logs).

#### B. Individual-question comparison of P1, P2, and P3

P2 does not exceed the approved P3 baseline on any question's count of passing
runs: P3 matches P2 on `explore_dead_config`, `explore_deprecated_api`, and
`explore_legacy_untested`, and has more passing runs on `explore_closed_todos`,
`explore_name_mismatch`, `explore_unused_stages`, and
`explore_wrong_docstrings`. The same is true versus the historical adaptive
4,300-threshold P3 on per-question pass counts. Against the separate historical
P3 5,500-threshold configuration, one paired run favors P2:
`explore_closed_todos` run 3 passes under P2 and fails under P3; both
configurations pass that question in 2/3 runs. This is a single run-level
difference, not a higher per-question success count.

P1 does outperform P2 on individual questions: it passes
`explore_closed_todos` in 3/3 runs versus P2's 2/3, and
`explore_name_mismatch` in 3/3 versus 1/3. It does not outperform the approved
P3 on the per-question pass counts. Against P0, P1 passes
`explore_closed_todos` in 3/3 versus P0's 2/3. P1 and P0 have equal pass counts
on five questions; P1 is lower on `explore_unused_stages` (0/3 versus 1/3).
These individual-question comparisons do not change
overall policy results: across all task-runs P1 and P0 each pass 15/21, P2
passes 12/21, and approved P3 passes 17/21. These comparisons are calculated
from the per-question rows in the P0, P1, P2, and approved P3 aggregate JSONs
listed in the results table. Against the historical P3 5,500-threshold
configuration—not the approved 7,500-token baseline—P1 also outperforms P3 on
`explore_closed_todos` (3/3 vs. 2/3); compared with the separate historical
adaptive P3 4,300-threshold configuration, P1 has no individual-question
pass-count advantage on any of the seven questions.

#### C. Lecture 5: context curation, token use, and the “cheaper and better” claim

Lecture 5 frames each model call as sharing a finite context budget among
instructions, tool schemas, selected repository information, conversation
history, and the response. Curation decides what occupies that budget: keeping
less low-value material can leave room for useful evidence and avoid context
pollution, but it is not lossless compression. A sliding window can discard
older turns, observation shaping can shorten or restructure tool results, and
compaction can replace older history with a summary. Each approach trades
retained detail for a smaller or differently composed context; a removed fact
may have to be found again or may no longer be available. Token use is a useful
measurement of what was sent and generated, but it is not by itself a measure of
end-to-end monetary cost. This follows Lecture 5's fixed, shared context budget
and zero-sum curation framing (slide 37), its warning that curation is not
lossless compression (slide 40), and its compaction discussion about what may
be lost when old history is summarized (slide 39).

The four recorded policies do not show a consistent token-saving or
“cheaper-and-better” result for context reduction. P0 Full Replay recorded
254,375 prompt tokens, 10,994 completion tokens, 15/21 successful task-runs
(71.4%), and 229.0 seconds. P1 Sliding Window recorded 267,150 prompt tokens,
9,638 completion tokens, the same 15/21 success (71.4%), and 253.1 seconds.
Thus, in these runs, the window policy used 12,775 more prompt tokens than P0,
although it generated fewer completion tokens; it did not improve overall
task-run success and took longer. P2 Observation Shaping recorded 489,174
prompt tokens, 15,495 completion tokens, 12/21 success (57.1%), and 368.2
seconds. It had the highest prompt-token total and the second-highest
completion-token total, as well as lower success than P0 and P1. Approved P3
Compaction recorded 394,045 prompt tokens, 15,811 completion tokens, 17/21
success (81.0%), and 369.4 seconds: its prompt total was below P2's but above
P0's and P1's; it had the highest completion-token total, the highest observed
task-run success, and a wall time close to P2's.

These measurements illustrate different trade-offs, not a controlled ranking of
curation methods. P0 retains the full history; it has the lowest measured
prompt-token total and shorter runtime here, but lower success than approved
P3. P1 limits retained history and has the lowest completion-token total, but
did not reduce total prompt tokens relative to P0 in this experiment. P2 shapes
observations, yet its measured token totals and success do not show a benefit
in this set of runs. P3 compaction can preserve a summary while removing older
interactions; the case study above demonstrates that concrete details can leave
active history, even though the approved P3 aggregate had the highest overall
success. That outcome does not prove compaction caused the success difference,
or that every removed detail was useful or harmful.

Wall time also does not support a blanket claim that context curation was
faster or slower: P2 was slower than P0 and P1, but 1.2 seconds faster than
approved P3 (368.2 vs. 369.4 seconds). Similarly, token totals do not directly
establish dollars saved. That would require applicable input/output and cached-
token billing rates, per-call billing details, and any costs of running the
curation or compaction step. These are single recorded 7-question × 3-run
experiments, not controlled replications; differences in task trajectories and
model behavior mean they cannot establish that a policy caused the measured
outcomes or that the results generalize. They therefore neither demonstrate a
general cost reduction from curation nor refute Lecture 5's results from other
studies: they show that, for these runs, the policy changes did not yield a
uniform improvement in measured token totals, wall time, and task-run success.

P3 also has two earlier, distinct experiments: the 5,500-threshold result
`p3_compaction_20261209.json` and the adaptive 4,300-threshold result
`p3_compaction_adaptive_20261209_v2.json`. They are historical configurations,
not replicates of or substitutes for the approved 7,500-token baseline; do not
combine their metrics. All three P3 result files and their corresponding logs are
kept separately under the Task 1 evidence paths.

Evidence caveats: the adaptive P3 aggregate reports 21 rows and finished, but one
task-level `result.json` is absent (its `llm.jsonl` trace is retained). The earlier
partial P0 logs are historical and are not the completed P0 measurement. P3's
read-only audit identified notes ownership/read-back edge cases and the possibility
that a logging callback failure escapes the fallback path; this baseline records
the implementation as run and does not claim those issues are fixed.

Run the deterministic tests without Gateway access:

```bash
python -m pytest -q tests/test_sliding_window_policy.py
python -m pytest -q tests/test_observation_shaping_policy.py
python -m pytest -q tests/test_compaction_policy.py
```

The original experiment commands and policy options are recorded in the aggregate
JSON `config` fields. The P1 and P2 commands are also documented in
`task1_short_term/README.md`; the approved P3 command and options are recorded there.

## Task 2 — long-term memory (M0–M2)

The implementation compares M0 (no persistent memory), M1
(deterministic long-term memory), and M2 (model-mediated
long-term memory) across six sequential tasks with two
independent runs per configuration using
`openai.gpt-6-luna`.

An additional guarded M1 configuration evaluates a
source-based mitigation against memory poisoning.
The evaluation compares task success, agent steps,
token consumption, memory growth, repository convention
changes, and memory poisoning.

All four configurations achieved 10/12 successful
task-runs, with M1 recording approximately 24.1%
lower token consumption than M0.

The implementation, experimental logs, memory dumps,
results, learning curves, and reproduction instructions
are available in `task2_long_term/`. Further details
and analysis are documented in
[Task 2 README](task2_long_term/README.md).

## Task 3 — economics

The [Task 3 README](task3_economics/README.md) documents how to reproduce the cost breakdown, routing and cascade comparisons, and retry measurements. Rebuild the results from the committed logs with Python 3.11 or newer from this directory.

```bash
python task3_economics/build_results.py --team . --bench task3_economics/logs/bench-main --output runs/task3-reproduced
```

See the [long trajectory breakdown](task3_economics/results/long_trajectory.md) and [production recommendation](task3_economics/recommendation.md).

## Task 4 — same task, different loops (bench suite)

Three configurations on the same tool layer, with the same step and token budget per task
(default 30 steps; a multi-attempt loop splits them over its attempts):

| Loop | What it is |
|---|---|
| `react_thought` | **A – ReAct**: thought → action → observation; the thought is a required argument on every tool call (the provided baseline hides the model's reasoning, so it is closer to act-only) |
| `act_only` | **Ablation**: the same loop with the visible reasoning deleted (the argument is optional and the prompt forbids it). It removes the forced visible thought; it cannot remove the hidden reasoning of a model like `openai.gpt-6-luna` |
| `reflexion` | **B – Reflexion**: up to 3 attempts × 10 steps, sharing one budget. Whether an attempt failed is decided by **two grounded signals, both executable by the agent itself**: the project's own checks (`./run_checks.sh`) **and** the agent's own `repro.py`. The checks alone are not enough — six of the ten bench tasks are *issue-only*, where the project's tests pass before **and** after the fix, so a wrong fix would otherwise count as success. `repro.py` must fail on the buggy code and pass after the fix; it survives the workspace rollback between attempts. The self-critique of a failed attempt is kept for the next attempt (injected into its system prompt). The hidden tests are never visible to the agent or to any loop |

### Debug (free, no gateway needed)

```bash
.venv/bin/python -m mini_agent.runner bench --loop react_thought --model fake --limit 2 \
    --extra-modules task4_agent_types/loops.py
```

### Measured runs — one command

```bash
bash -ic 'task4_agent_types/run_all.sh'
```

It runs the whole measurement and builds the table. **150 task-runs** (4o-mini × 3 runs = 90,
luna × 2 runs = 60) in 6 parallel processes, cache off, logs under `task4_agent_types/logs/`,
raw rows under `task4_agent_types/results/raw/`:

| model | runs per loop | why |
|---|---|---|
| `openai.gpt-4o-mini` | **3** | the main comparison — the weak model is where the loops have failures to differ on; 3 runs give a per-run spread to compare the differences against |
| `openai.gpt-6-luna` | **2** | the ceiling — luna solves almost every bench task, so the loops only differ on 4o-mini |

Wall clock ≈ 1 h (wave 1 ≈ 33 min, wave 2 ≈ 28 min — `reflexion` sets the pace at ~60–85 s/task
against 12–15 s/task for the committing loops), cost ≈ $0.50. Single configurations can be run
by hand, e.g.

```bash
.venv/bin/python -m mini_agent.runner bench --loop reflexion --model openai.gpt-4o-mini --runs 3 \
    --cache-mode off --extra-modules task4_agent_types/loops.py \
    --run-dir task4_agent_types/logs \
    --out task4_agent_types/results/raw/bench_reflexion_4o-mini.json
```

### Table and analysis

```bash
.venv/bin/python task4_agent_types/evaluate.py
#   results/table.md, table.csv   – one row per model × loop: success rate (+ spread between runs),
#                                   steps, tokens, wall-clock, cost per task and per successful task,
#                                   success split by feedback type, reflexion attempt statistics
#   results/per_task.csv          – one row per task × model × loop, the tasks that actually separate
#                                   the loops; the feedback column comes straight from tasks.json
```

Cost is computed from the billed token counts of each run × `pricing.json`
(what the UPB gateway bills):
`(prompt − cached) · input + cached · cached_input + completion · output`, per 1M tokens.

## Submission contents

| Path | Content |
|---|---|
| `task1_short_term/` | Task 1 P1–P3 policy modules, README, and checkpoints; P0 remains in the provided `mini_agent/policies.py` |
| `tests/` | Focused P1, P2, and P3 policy tests; P0 is covered by a P0 regression test in the P1 test module |
| `task1_short_term/results/` | P0–P3 aggregate JSON results, `budget_breakdown.csv` / `budget_breakdown_p3.csv` (context-budget split, start vs. end of one long trajectory), P0 report and runner log; this scoped Task 1 location is an integration decision modeled on Task 4, not a prescribed Task 1 path |
| `task1_short_term/logs/` | Selected P0–P3 task-level `llm.jsonl` and `result.json` evidence; generated workspaces omitted; only P0 has a runner-level log (P1–P3 do not) |
| `task2_long_term/` | Long-term memory implementation, controlled tests, analysis scripts and README |
| `task2_long_term/results/` | Experimental JSON results, CSV measurements and learning curves |
| `task2_long_term/logs/` | M0, M1, M2 and guarded M1 experimental logs; generated workspace copies omitted |
| `task2_long_term/memory_dump/` | Final memory stores from M1, M2 and guarded M1 runs |
| `task3_economics/` | Cost reporter, benchmark runner, aggregate and per-attempt logs, reproduced tables, and recommendation |
| `task4_agent_types/loops.py` | the three loops (`code`) |
| `task4_agent_types/evaluate.py` | results-table builder |
| `task4_agent_types/results/` | `table.csv`, `table.md`, `per_task.csv`, `ANALYSIS.md`, raw runner results in `raw/` |
| `task4_agent_types/logs/` | the run directories (`llm.jsonl`, `result.json`, `notes.md`) the numbers are based on; workspace copies are recreated fresh by the runner and are not submitted |
| `mini_agent/`, `common/`, `environment/`, … | the provided material, unchanged, so the folder runs as-is |

`runs/`, `results/` (runner outputs), `.venv/`, `.llm_cache/` and `.env` are not submitted
(`.gitignore`).

## Rules kept

- No agent frameworks; plain Python on the provided seams (`LOOPS` registry, `--extra-modules`).
- `mini_agent/`, `common/`, `environment/` are unmodified.
- The hidden tests are never read or executed by the agent or by any loop; the Reflexion
  evaluator only uses the project's own check runner, which the agent itself could run.
- The issue-only bench tasks give that evaluator no signal (their own checks pass before and
  after a fix) — reported as such in the analysis.

## AI usage statement

AI coding assistants were used to help understand the lab material and to draft the loop code
and evaluation tooling. All submitted content was reviewed by the team, and every member can
explain every part of the submission.
