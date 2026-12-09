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
`P0_REPORT.md`. The P1 aggregate and per-task records are complete, but its
runner-level stdout/exit-code log is missing.

### Recorded Explore results

Each row below is one recorded 7-question × 3-run Explore evaluation with
`openai.gpt-6-luna`, `memory=none`, `loop=react`, context limit 8,000, and cache
off. These are observed runs, not proof of a causal policy effect.

| Policy/configuration | Success | Prompt tokens | Completion tokens | Calls | Wall time |
|---|---:|---:|---:|---:|---:|
| P0 Full Replay | 15/21 (71.4%) | 254,375 | 10,994 | 95 | 229.0 s |
| P1 Sliding Window (`keep_last=6`) | 15/21 (71.4%) | 267,150 | 9,638 | 92 | 253.1 s |
| P2 Observation Shaping | 12/21 (57.1%) | 489,174 | 15,495 | 160 | 368.2 s |
| P3 approved baseline (`token_threshold=7500`, context limit 8000) | 17/21 (81.0%) | 394,045 | 15,811 | 124 | 369.4 s |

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
| `task1_short_term/logs/` | Selected P0–P3 task-level `llm.jsonl` and `result.json` evidence; generated workspaces omitted; P1 runner-level log is missing |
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
