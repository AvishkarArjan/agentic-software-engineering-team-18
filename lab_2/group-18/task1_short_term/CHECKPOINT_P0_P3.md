# Lab 2 Task 1 Checkpoint — P0 through P3

Updated for integration into `lab_2/group-18/` by inspecting the local source,
aggregate result JSON files, and task-level logs. No Gateway request or new Explore
experiment was run. Current deterministic tests were run in the integration clone;
their results are recorded below.

## Implementation status

- **P0 — Full Replay:** provided baseline in `mini_agent/policies.py`; that file
  matches the local project and was not replaced. P0 behavior is covered by a
  regression test in `tests/test_sliding_window_policy.py`; there is no separate
  P0 test module.
- **P1 — Sliding Window:** `task1_short_term/policies.py`, registered as
  `sliding_window`; focused tests are `tests/test_sliding_window_policy.py`.
- **P2 — Observation Shaping:** `task1_short_term/observation_shaping.py`,
  registered as `observation_shaping`; tests are
  `tests/test_observation_shaping_policy.py`.
- **P3 — Compaction:** `task1_short_term/compaction.py`, registered as
  `compaction`; tests are `tests/test_compaction_policy.py`.
- **Shared Agent/runner/environment:** provided files were preserved. The policies
  use the existing policy registration and runner extension interfaces.

## Recorded Explore experiments

Each listed aggregate describes 7 Explore questions × 3 runs, model
`openai.gpt-6-luna`, `memory=none`, `loop=react`, context limit 8,000, cache off.
Values are per recorded experiment and do not establish causal effects.

| Policy/configuration | Aggregate | Success | Prompt / completion tokens | Calls | Mean steps | Wall time |
|---|---|---:|---:|---:|---:|---:|
| P0 Full Replay | `task1_short_term/results/p0_fullreplay_20261202_150350.json` | 15/21 (71.4%) | 254,375 / 10,994 | 95 | 4.76 | 229.0 s |
| P1 Sliding Window, `keep_last=6` | `task1_short_term/results/p1_sliding_window_20261206_163600.json` | 15/21 (71.4%) | 267,150 / 9,638 | 92 | 4.67 | 253.1 s |
| P2 Observation Shaping | `task1_short_term/results/p2_observation_shaping_20261209.json` | 12/21 (57.1%) | 489,174 / 15,495 | 160 | 8.00 | 368.2 s |
| P3 historical, threshold 5,500 | `task1_short_term/results/p3_compaction_20261209.json` | 15/21 (71.4%) | 441,147 / 20,912 | 131 | 5.81 | 370.4 s |
| P3 historical adaptive, threshold 4,300 | `task1_short_term/results/p3_compaction_adaptive_20261209_v2.json` | 16/21 (76.2%) | 260,772 / 11,339 | 94 | 4.62 | 275.2 s |
| **P3 approved baseline**, threshold 7,500; context limit 8,000; retain 2 steps; completion reserve 1,000; safety margin 500 | `task1_short_term/results/p3_compaction_7500_baseline_20261209.json` | 17/21 (81.0%) | 394,045 / 15,811 | 124 | 5.71 | 369.4 s |

The P3 runs are separate configurations and their metrics must not be combined.
The approved 7,500-token run is the baseline; the 5,500 and 4,300 runs are
historical experiments. The approved baseline log records 11 compaction attempts
(7 successes, 4 budget-preflight failures) and 3 context-limit refusals.

## Evidence layout and completeness

Task 1 aggregate results and selected task-level evidence are under
`task1_short_term/results/` and `task1_short_term/logs/`. This scoped location is
an integration decision modeled on the documented Task 4 layout; the checked-in
project instructions do not prescribe a Task 1 evidence directory. Generated
workspace copies are omitted.

- Completed P0, P1, P2, historical P3 5,500, and approved P3 7,500 each have 21
  aggregate rows and 21 task `llm.jsonl`/`result.json` pairs.
- The adaptive P3 aggregate reports 21 rows and finished, and has 21 LLM logs,
  but its run-2 `explore_wrong_docstrings` task has no `result.json`. Its LLM trace
  is retained; that individual result cannot be independently verified from a
  task-level result file.
- The earlier P0 directory `task1_short_term/logs/p0_fullreplay_20261202_144933/`
  is partial historical evidence (one run directory with one task directory,
  one LLM log, and no task result JSONs). It is not the completed P0 measurement.
- P0's completed run includes `task1_short_term/results/P0_REPORT.md` and
  `task1_short_term/results/p0_fullreplay_20261202_150350_runner.log`.
- Only P0 has a runner-level stdout/exit-code log. P1, P2, and P3 do not have
  runner-level logs; their aggregate and task-level records are present as noted
  above.

## Test and validation results in the integration clone

- `python -m pytest -q tests/test_sliding_window_policy.py` — **14 passed**;
  includes the P0 FullReplay regression check. Pytest emitted one temporary
  directory cleanup warning after passing.
- `python -m pytest -q tests/test_observation_shaping_policy.py` — **19 passed**.
- `python -m pytest -q tests/test_compaction_policy.py` — **31 passed**.
- `python -m pytest -q tests/test_sliding_window_policy.py -k 'full_replay or p0'`
  — **1 passed, 13 deselected**.
- `python -m compileall -q task1_short_term tests mini_agent` — passed.
- Aggregate and per-task JSON parsing, evidence completeness, paths, and sensitive
  pattern scans are verified as part of integration review; no Gateway evaluation
  was run.

The prior checkpoint's statements that P3 was unrun and used a 5,500-token current
default are obsolete. Its previously recorded P3 test count of 39 is also not the
count from this clone's current test execution (31 passed).
