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

This folder contains the group's **Task 1 – Context policies** and **Task 4 – Agent types
(optional bonus task)** work. Tasks 2–3 are maintained in the group's other working copies.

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

| Policy/configuration | Success (task-runs) | pass@1 | pass@3 | Peak context size (tokens) | Number of steps (total) | Prompt tokens | Completion tokens | Calls | Wall time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P0 Full Replay | 15/21 (71.4%) | 5/7 (71.4%) | 6/7 (85.7%) | 11,074 | 100 | 254,375 | 10,994 | 95 | 229.0 s |
| P1 Sliding Window (`keep_last=6`) | 15/21 (71.4%) | 5/7 (71.4%) | 5/7 (71.4%) | 10,423 | 98 | 267,150 | 9,638 | 92 | 253.1 s |
| P2 Observation Shaping | 12/21 (57.1%) | 5/7 (71.4%) | 5/7 (71.4%) | 8,532 | 168 | 489,174 | 15,495 | 160 | 368.2 s |
| P3 approved baseline (`token_threshold=7500`, context limit 8000) | 17/21 (81.0%) | 7/7 (100%) | 7/7 (100%) | 11,603 | 120 | 394,045 | 15,811 | 124 | 369.4 s |

The success column counts successful task-runs out of 21. **pass@1** is the
number of the seven questions passed in run 1; **pass@3** is the number passed
at least once across runs 1–3. Peak context size is the maximum
`peak_context_tokens` across the 21 task-runs; Number of steps is their sum.
These are direct calculations from each aggregate JSON's per-question rows.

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

These exact examples were no longer present in the compacted conversation or
scratchpad. The later trace repeats a search of test references and recovers the
first two exact lookup lines; the trace shows the agent checked test coverage
again, but cannot establish that either specific positive example was necessary
to its answer. The concrete input example in item 3 is not retained in the notes
or repeated later, and was not needed to answer which registered names lack
tests. The final task result is successful in the corresponding task result
JSON. Evidence: in the original experiment output, the selected task trace,
result, and scratchpad are at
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
`explore_closed_todos` in 3/3 versus P0's 2/3, while counts are equal on the
other six questions. These individual-question comparisons do not change
overall policy results: across all task-runs P1 and P0 each pass 15/21, P2
passes 12/21, and approved P3 passes 17/21. These comparisons are calculated
from the per-question rows in the P0, P1, P2, and approved P3 aggregate JSONs
listed in the results table.

#### C. Lecture 5 claim: “curation is cheaper and better”

For these recorded runs, P2 Observation Shaping does not support the combined
claim against the other policies. Compared with approved P3, P2 uses more
prompt tokens (489,174 vs. 394,045), has fewer successful task-runs (12/21,
57.1% vs. 17/21, 81.0%), and has nearly the same wall time (368.2 vs. 369.4
seconds). P2 has slightly fewer completion tokens (15,495 vs. 15,811), but
that does not offset its higher prompt-token use or lower success rate. Compared
with P0 and P1, P2 also has substantially higher prompt-token use (489,174 vs.
254,375 and 267,150), higher completion-token use (15,495 vs. 10,994 and
9,638), longer runtime (368.2 vs. 229.0 and 253.1 seconds), and a lower
task-run success rate (57.1% vs. 71.4% for each). Thus, in these measurements,
the data
contradicts “cheaper and better” for P2: it is not cheaper by prompt-token use
or runtime and is not better by observed success rate. Monetary cost is not
inferred here from token counts.

This is an observational comparison, not a causal result. Each policy has one
recorded 7-question × 3-run experiment; model behavior and question difficulty
vary across runs, and the historical P3 configurations are separate experiments,
not replicates. The results therefore do not establish that curation itself
caused the observed differences or generalize beyond these runs.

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

## Task 4 — same task, different loops (bench suite)

Three configurations on the same tool layer, with the same step and token budget per task
(default 30 steps; a multi-attempt loop splits them over its attempts):

| Loop | What it is |
|---|---|
| `react_thought` | **A – ReAct**: thought → action → observation; the thought is a required argument on every tool call (the provided baseline hides the model's reasoning, so it is closer to act-only) |
| `act_only` | **Ablation**: the same loop with the visible reasoning deleted (the argument is optional and the prompt forbids it). It removes the forced visible thought; it cannot remove the hidden reasoning of a model like `openai.gpt-6-luna` |
| `reflexion` | **B – Reflexion**: up to 3 attempts × 10 steps. Whether an attempt failed is decided by the project's own checks (`./run_checks.sh`, executed through the agent's own tool — a test result, not a model opinion). The self-critique of a failed attempt is kept for the next attempt (injected into its system prompt). The hidden tests are never visible to the agent or to any loop |

### Debug (free, no gateway needed)

```bash
.venv/bin/python -m mini_agent.runner bench --loop react_thought --model fake --limit 2 \
    --extra-modules task4_agent_types/loops.py
```

### Measured runs

```bash
# Main comparison: the weak model, so the loops have failures to differ on. 2 runs, cache off.
.venv/bin/python -m mini_agent.runner bench --loop react_thought --model openai.gpt-4o-mini --runs 2 \
    --cache-mode off --extra-modules task4_agent_types/loops.py \
    --out task4_agent_types/results/raw/bench_react_thought_4o-mini.json
.venv/bin/python -m mini_agent.runner bench --loop act_only --model openai.gpt-4o-mini --runs 2 \
    --cache-mode off --extra-modules task4_agent_types/loops.py \
    --out task4_agent_types/results/raw/bench_act_only_4o-mini.json
.venv/bin/python -m mini_agent.runner bench --loop reflexion --model openai.gpt-4o-mini --runs 2 \
    --cache-mode off --loop-options '{"attempts": 3}' --extra-modules task4_agent_types/loops.py \
    --out task4_agent_types/results/raw/bench_reflexion_4o-mini.json

# luna comparison: 2 runs per loop (luna solves almost every bench task; the loops differ on 4o-mini).
# Run 2 is a second invocation with a distinct cache salt, so it is a real run, not a replay:
#   ... the same command plus --cache-salt run2 --out task4_agent_types/results/raw/bench_<loop>_luna_run2.json
.venv/bin/python -m mini_agent.runner bench --loop react_thought --runs 1 --cache-mode off \
    --extra-modules task4_agent_types/loops.py \
    --out task4_agent_types/results/raw/bench_react_thought_luna.json
.venv/bin/python -m mini_agent.runner bench --loop act_only --runs 1 --cache-mode off \
    --extra-modules task4_agent_types/loops.py \
    --out task4_agent_types/results/raw/bench_act_only_luna.json
.venv/bin/python -m mini_agent.runner bench --loop reflexion --runs 1 --cache-mode off \
    --loop-options '{"attempts": 3}' --extra-modules task4_agent_types/loops.py \
    --out task4_agent_types/results/raw/bench_reflexion_luna.json
```

### Table and analysis

```bash
.venv/bin/python task4_agent_types/evaluate.py   # writes task4_agent_types/results/table.{csv,md}
```

Cost is computed from the billed token counts of each run × `pricing.json`
(what the UPB gateway bills):
`(prompt − cached) · input + cached · cached_input + completion · output`, per 1M tokens.

## Submission contents

| Path | Content |
|---|---|
| `task1_short_term/` | Task 1 P1–P3 policy modules, README, and checkpoints; P0 remains in the provided `mini_agent/policies.py` |
| `tests/` | Focused P1, P2, and P3 policy tests; P0 is covered by a P0 regression test in the P1 test module |
| `task1_short_term/results/` | P0–P3 aggregate JSON results, P0 report and runner log; this scoped Task 1 location is an integration decision modeled on Task 4, not a prescribed Task 1 path |
| `task1_short_term/logs/` | Selected P0–P3 task-level `llm.jsonl` and `result.json` evidence; generated workspaces omitted; only P0 has a runner-level log (P1–P3 do not) |
| `task4_agent_types/loops.py` | the three loops (`code`) |
| `task4_agent_types/evaluate.py` | results-table builder |
| `task4_agent_types/results/` | `table.csv`, `table.md`, `ANALYSIS.md`, raw runner results in `raw/` |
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
