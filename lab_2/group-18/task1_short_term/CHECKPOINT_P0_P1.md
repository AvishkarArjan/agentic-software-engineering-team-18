# Lab 2 Task 1 Checkpoint — P0 and P1

Updated for the Task 1 integration branch from the saved aggregate results and
task-level evidence. No new Explore or Gateway experiment was run.

## Status

- **P0 — Full Replay:** provided implementation remains in
  `mini_agent/policies.py`. The completed P0 result is
  `task1_short_term/results/p0_fullreplay_20261202_150350.json` with 21 rows,
  `finished: true`, and 15/21 successful checks (71.4%). Its matching task logs
  are under `task1_short_term/logs/p0_fullreplay_20261202_150350/`.
- **P1 — Sliding Window:** implementation is
  `task1_short_term/policies.py`, registered through `--extra-modules`; focused
  tests are `tests/test_sliding_window_policy.py`. The saved result has 21 rows,
  `finished: true`, and 15/21 successful checks (71.4%).
- P0 behavior is covered by a FullReplay regression test in the P1 test module;
  there is no separate P0 test module.
- Shared `mini_agent/agent.py`, runner, tools, and environment remain provided
  project files and were not changed for these policies.

## Recorded experiment settings

Both aggregates record Explore, 7 questions × 3 runs, model
`openai.gpt-6-luna`, `memory=none`, `loop=react`, context limit 8,000, and cache
off.

| Policy | Options | Prompt tokens | Completion tokens | Calls | Mean steps | Wall time |
|---|---|---:|---:|---:|---:|---:|
| P0 Full Replay | `{}` | 254,375 | 10,994 | 95 | 4.76 | 229.0 s |
| P1 Sliding Window | `{"keep_last":6}` | 267,150 | 9,638 | 92 | 4.67 | 253.1 s |

These are the observed values in the saved aggregate files and are not a causal
comparison or prediction of other runs.

## Evidence and limitations

- P0 complete aggregate: `task1_short_term/results/p0_fullreplay_20261202_150350.json`.
- P0 complete task logs: `task1_short_term/logs/p0_fullreplay_20261202_150350/`.
- P0 runner output/exit-code log and report:
  `task1_short_term/results/p0_fullreplay_20261202_150350_runner.log` and
  `task1_short_term/results/P0_REPORT.md`.
- Earlier P0 evidence at `task1_short_term/logs/p0_fullreplay_20261202_144933/`
  is partial and is not the completed 21-row measurement.
- P1 complete aggregate:
  `task1_short_term/results/p1_sliding_window_20261206_163600.json`.
- P1 task-level logs:
  `task1_short_term/logs/p1_sliding_window_20261206_163600/`.
- P0 is the only policy with a runner-level stdout/exit-code log. P1's aggregate
  and task-level records are present, but it has no runner-level log.

The scoped `task1_short_term/results/` and `task1_short_term/logs/` location is an
integration decision modeled on the documented Task 4 layout; project
documentation does not specify an exact Task 1 evidence directory. Runner
workspace copies are omitted.

## Tests run in this integration clone

- `python -m pytest -q tests/test_sliding_window_policy.py` — 14 passed; one
  temporary-directory cleanup warning was emitted after the tests passed.
- `python -m pytest -q tests/test_sliding_window_policy.py -k 'full_replay or p0'`
  — 1 passed, 13 deselected.
- `python -m compileall -q task1_short_term tests mini_agent` — passed.
