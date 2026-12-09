# P0 Full Replay Baseline — Execution Report

## Scope and safety

- Executed P0 Explore Full Replay only; no P1, P2, or P3 experiment was started.
- Preserved the pre-existing directory `logs/p0_fullreplay_20261202_144933/`.
- Chose a fresh output directory and confirmed the run directory, results path, and runner log path did not exist before execution.
- Did not print or include API key contents.
- Did not modify starter implementation files or change the requested experiment configuration.

## Preflight and configuration

- Python: project interpreter `./.venv/bin/python` (Python 3.14.5).
- Dependency checks: all six declared required packages met their minimum versions; `pip check` reported no broken requirements.
- `UPB_AI_GATEWAY_KEY`: present (secret value intentionally omitted).
- `UPB_AI_GATEWAY_BASE_URL`: present.
- `LAB_CHAT_MODEL`: `openai.gpt-6-luna`.
- Explore suite: 7 questions (`explore_legacy_untested`, `explore_unused_stages`, `explore_deprecated_api`, `explore_dead_config`, `explore_closed_todos`, `explore_name_mismatch`, `explore_wrong_docstrings`).
- Runner supports the requested `--cache-mode off`; output records task and aggregate metrics.
- Previous interrupted run process check: no matching runner process was active before launch.

## Exact command

```bash
./.venv/bin/python -m mini_agent.runner explore \
  --policy full_replay --memory none --loop react \
  --model openai.gpt-6-luna --runs 3 \
  --context-limit 8000 --cache-mode off \
  --run-dir logs/p0_fullreplay_20261202_150350 \
  --out results/p0_fullreplay_20261202_150350.json
```

The runner command exited with code 0. The aggregate JSON reports `finished: true`, 7 tasks, 3 runs, and 21 rows. Verification found 3 run directories, 21 task result JSON files, and 21 per-task LLM logs.

## Results

- Successful task-runs: **15 / 21**.
- Failed task-runs: **6 / 21**.
- Success rate: **71.4%** (aggregate JSON value 0.714).
- Total prompt tokens: **254,375**.
- Total completion tokens: **10,994**.
- Gateway-reported cached prompt tokens: **147,847**.
- Local response-cache hits: **0** (cache mode was off).
- Steps: **100 total**, mean **4.76** per task-run.
- Peak context: **11,074 tokens** maximum recorded attempted context; mean of per-task-run peaks **5,402**. The configured limit was 8,000 tokens; over-limit calls were refused before submission.
- Wall-clock: **229.0 seconds** aggregate runner time; summed task-level wall time **227.62 seconds**.
- Model calls: **95**.

### Failed task-runs and recorded reasons

| Run | Task | Outcome |
|---:|---|---|
| 1 | `explore_unused_stages` | Context limit; no answer submitted. |
| 1 | `explore_wrong_docstrings` | Context limit; no answer submitted. |
| 2 | `explore_unused_stages` | Context limit; no answer submitted. |
| 2 | `explore_closed_todos` | Submitted incomplete answer; missed `ISSUE-101`. |
| 2 | `explore_wrong_docstrings` | Context limit; no answer submitted. |
| 3 | `explore_wrong_docstrings` | Context limit; no answer submitted; one tool error was recorded. |

There were five context-limit failures and one incomplete submitted answer. The error is recorded in that task's LLM log; the run result records `tool_errors: 1`.

## Context-budget sample: longest trajectory

Longest by task-level wall time: run 3, `explore_unused_stages` (29.25 seconds, 7 steps). Breakdown comes from its logged message-token counts plus tool-schema token count:

- Beginning (step 1): system 133 + task 63 + tools 867 = **1,063 tokens**.
- End (step 7): system 133 + task 63 + assistant messages 241 + tool observations 6,232 + tools 867 = **7,536 tokens**.

## Output paths

All paths below are relative to the project root.

- Aggregate results JSON: `results/p0_fullreplay_20261202_150350.json`.
- Captured runner output/status, preserved in this submission at
  `task1_short_term/results/p0_fullreplay_20261202_150350_runner.log`.
- This report is preserved at `task1_short_term/results/P0_REPORT.md`.
- Run directories:
  - `task1_short_term/logs/p0_fullreplay_20261202_150350/explore_full_replay_none_react_20261202_150401_run1/`
  - `task1_short_term/logs/p0_fullreplay_20261202_150350/explore_full_replay_none_react_20261202_150401_run2/`
  - `task1_short_term/logs/p0_fullreplay_20261202_150350/explore_full_replay_none_react_20261202_150401_run3/`

The original execution command wrote to root-level `results/` and `logs/` paths;
the files are preserved in the scoped Task 1 evidence location above. The aggregate
JSON retains its original run configuration paths for provenance.

The scoped Task 1 evidence preserved in this submission has seven task directories
per run. Each task directory contains `llm.jsonl` and `result.json`; the submitted
logs do not contain `memory_dump.json` files or workspace artifacts.

## Status

The P0 experiment completed and the output artifacts confirm 21/21 task-run records. Six task-runs failed their success checks as detailed above; these are experiment outcomes, not missing or incomplete execution records. No later-phase experiment was run.
