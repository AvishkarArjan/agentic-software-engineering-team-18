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

This folder contains the group's **Task 4 – Agent types (optional bonus task)** work.
Tasks 1–3 are maintained in the group's other working copies.

## Setup

```bash
# Python 3.11+; run everything from this folder
uv sync                       # or: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env          # put your personal UPB AI Gateway key into .env (never commit or submit it)
```

The gateway (`ai-gateway.uni-paderborn.de`) only works from the university network or via the
university VPN.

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
