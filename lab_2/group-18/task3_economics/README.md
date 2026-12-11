# Task 3 · Economics

The cost ledger reprices logged model usage with the course's `pricing.json`. The archived evidence contains 84 Explore trajectories across P0–P3 and 48 Sequence trajectories across M0, M1, M2 and guarded M1. The source commit and run identifiers identify which team records support the comparison. The new benchmark runner compares routing and cascade against Luna and 4o-mini controls and compares same-context with fresh-context retries.

The live experiment `d3db2312e1d5` finished on 10 December 2026 with 72 trajectories, 81 attempts and 740 gateway calls. The archive tables and live bench results use the same pricing file.

| Grading criterion | Evidence |
|---|---|
| Reproducible accounting | [Commands to rebuild the results](#reproduce-the-bench-comparison), [cost reporter](cost_report.py), [bench logs and aggregate](logs/bench-main/) |
| Component breakdown and four-term model | [Per-configuration components](results/configuration_components.md), [Explore trajectory](results/long_trajectory.md), [Bench trajectory](results/long_trajectory_bench.md), [four cost terms by arm](#cost-model-and-audit-parameters) |
| Two measured levers | [Routing and cascade results](#live-bench-results), [matched cases](results/matched_bench_cases.csv), [cascade decisions](results/cascade_decisions.csv) |
| Retry experiment | [Same-context and fresh-context comparison](#retry-measurement) |
| Recommendation and limitations | [Production recommendation](recommendation.md) |

## Reproduce the archived results

Run from the `group-18` directory. Python 3.11+ is sufficient for repricing.

```bash
python task3_economics/build_results.py --team . --output runs/task3-archive-results
```

The source logs and runner aggregates remain in `task1_short_term/` and `task2_long_term/` at Git commit `e731ccf428d4b319770edc0f391391e34f21aad1`. The Explore comparison measures three cost levers on the same seven questions: sliding-window replay, observation shaping and compaction. It uses the approved P3 7,500-token run and one completed set of three repetitions for each policy. The Sequence comparison uses two ordered six-task repetitions per memory configuration. All included archives use Luna with the disk response cache off. The archive comparison uses each suite's own baseline. Explore and Sequence solve different tasks.

| Suite             | Configuration          | Solved | Median s | Model USD / success | Model + compute USD / success | Total estimated USD / success |
| ----------------- | ---------------------- | ------:| --------:| -------------------:| -----------------------------:| -----------------------------:|
| Explore baseline  | P0 full replay         | 15/21  | 8.62     | 0.001353            | 0.001985                      | 18.001985                     |
| Explore           | P1 sliding window      | 15/21  | 7.84     | 0.001381            | 0.002080                      | 18.002080                     |
| Explore           | P2 observation shaping | 12/21  | 17.70    | 0.002208            | 0.003479                      | 25.003479                     |
| Explore           | P3 compaction          | 17/21  | 11.66    | 0.001872            | 0.002773                      | 14.708655                     |
| Sequence baseline | M0                     | 10/12  | 25.845   | 0.002385            | 0.004092                      | 14.004092                     |
| Sequence          | M1                     | 10/12  | 25.830   | 0.001970            | 0.003476                      | 14.003476                     |
| Sequence          | M2                     | 10/12  | 32.969   | 0.002785            | 0.004778                      | 14.004778                     |
| Sequence          | M1 guarded             | 10/12  | 25.650   | 0.002025            | 0.003513                      | 14.003513                     |

`results/historical_comparison.csv` includes the token totals, local and gateway cache statistics, tail latency, and costs per completed and successful task. `results/historical_trajectories.csv` includes the component splits. The component growth and source line numbers for a long Explore trajectory are in `results/long_trajectory.md` and `results/long_trajectory_calls.csv`.

## Reproduce the bench comparison

To rebuild the result files from the committed logs, run from the `group-18` directory with Python 3.11 or newer. This command uses local files.

```bash
python task3_economics/build_results.py --team . --bench task3_economics/logs/bench-main --output task3_economics/results
git diff --exit-code -- task3_economics/results
```

For a new experiment, use Linux or WSL with the course starter available, its provided dependencies installed via `uv sync`, and the UPB Gateway configured in the lab-root `.env`. Run these commands from the lab root:

```bash
chmod +x environment/lumen/run_checks.sh
uv run python -m mini_agent.runner sequence --model fake --limit 1
uv run python -m mini_agent.runner sequence --limit 1 --cache-mode off
uv run python task3_economics/run_experiment.py --output runs/task3-bench-rerun
python task3_economics/build_results.py --team . --bench runs/task3-bench-rerun --output runs/task3-results-rerun
```

Place the Task 3 folder under the lab root to use these commands or pass its own script path. The default experiment uses six Bench tasks (01, 02, 03, 06, 07, 09), two repetitions and three workers. Every arm receives the same tasks at each repetition. The order is shuffled with seed 18. Each attempt receives 16 steps and a 160,000 cumulative prompt-token stop threshold using the starter loop's budget semantics. The baseline, weak and routing arms have one attempt. Cascade and retry arms can spend a second attempt, and their costs include all of that work. The runner records all settings and uses a separate request identity per trajectory and attempt. Result comparisons are paired by task and repetition. Use `--tasks`, `--runs`, `--attempts`, `--jobs`, `--seed`, `--max-steps`, `--max-prompt-tokens`, or `--arms` to change the design. Select a new output directory for each run. Cache mode stays off for every live configuration. The full comparison builder expects all six arms. The standalone reporter accepts smaller completed experiments.

| Arm                 | Decision rule                                                                                                                                                                                                                                                                                                                |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Baseline            | One Luna attempt.                                                                                                                                                                                                                                                                                                            |
| Weak                | One 4o-mini attempt.                                                                                                                                                                                                                                                                                                         |
| Routing             | Start 4o-mini when the public prompt contains the standalone hint that some repository tests fail. Start Luna otherwise. The runner derives and logs that prompt feature before the first call.                                                                                                                              |
| Cascade             | Start 4o-mini. Escalate to a clean Luna attempt if the first agent stops without submitting, leaves no `src/` change, or the public pytest run fails. A passing public check can miss an incorrect patch, especially on issue-only tasks. The decision is made before external scoring. Both attempts enter the cost ledger. |
| Same-context retry  | Keep the prior conversation, scratchpad and working tree. Continue with a generic user message.                                                                                                                                                                                                                              |
| Fresh-context retry | Restore the seeded workspace and start with the original prompt, a fresh conversation, and an empty scratchpad.                                                                                                                                                                                                              |

Both retry arms use the first successful result or the last allowed attempt. The external evaluator's combined hidden and public verdict decides whether another attempt is scheduled. Evaluation uses a disposable copy of the workspace. The continuation message contains only generic instructions. The default schedule is 4o-mini then Luna. With `--attempts 3`, the schedule is 4o-mini, 4o-mini, Luna. The default comparison estimates success within two attempts for that mixed-model schedule with an oracle trigger. A retained workspace can help or hinder continuation, so the design measures retention of work and context together. Replayed history can also exhaust the cumulative prompt budget sooner. Both stop counts are reported.

`bench_comparison.csv` contains costs, success and latency by arm, with final-only and review-every-attempt estimates. If a human must supply the retry verdict, use the review-every-attempt estimate for both retry arms. `bench_model_usage.csv` separates billed usage and spend by model for each arm. `matched_bench_cases.csv` contains paired changes. `cascade_decisions.csv` records visible decisions, external outcomes and the cost of each weak attempt. The per-call and per-attempt logs plus `suite_results.json` support these tables. `--debug-fake` writes separate debugging records.

## Live bench results

| Arm                 | Solved | Attempts | Median s | Model USD / success | Model + compute USD / success | Total estimated USD / success |
| ------------------- | ------:| --------:| --------:| -------------------:| -----------------------------:| -----------------------------:|
| Luna baseline       | 12/12  | 12       | 16.63    | 0.001275            | 0.001954                      | 10.001954                     |
| 4o-mini             | 10/12  | 12       | 13.64    | 0.002456            | 0.003263                      | 14.003263                     |
| Routing             | 11/12  | 12       | 15.00    | 0.002327            | 0.003216                      | 11.821398                     |
| Cascade             | 12/12  | 15       | 17.49    | 0.003009            | 0.004280                      | 10.004280                     |
| Same-context retry  | 12/12  | 15       | 16.43    | 0.003382            | 0.004383                      | 10.004383                     |
| Fresh-context retry | 12/12  | 15       | 16.79    | 0.003520            | 0.004657                      | 10.004657                     |

Routing chose 4o-mini on four cases. Its failure was the second `bench02_validation_index` repetition. The cascade escalated three cases and all three passed on Luna. Both `bench03_negative_amounts` repetitions had no source change, and the second `bench02_validation_index` attempt reached its step cap. All nine weak attempts accepted by the visible gate passed the external checks. The weak tier accounted for $0.030800 of the cascade's $0.036113 model spend, including the three failed attempts. The full experiment's model usage reprices to $0.184387. The gateway supplied a cost header for all 740 calls, totaling $0.183944. The 4o-mini-only control matches its shared-price total exactly. The logs do not establish the reason for the small differences in arms that used Luna. The comparison uses the course's shared rates.

## Retry measurement

| Strategy | Solved on attempt 1 | Recovered on attempt 2 | Solved within 2 | Extra model cost for retries | Extra model + compute for retries | Model + compute per success |
|---|---:|---:|---:|---:|---:|---:|
| Same context | 9/12 (75%) | 3/3 | 12/12 (100%) | $0.006727 | $0.008869 | $0.004383 |
| Fresh context | 9/12 (75%) | 3/3 | 12/12 (100%) | $0.006335 | $0.009675 | $0.004657 |

Across the three second attempts per arm, same-context model spend was 6.2% higher, with 191,531 billed input tokens versus 131,978. Its retry-only model and compute cost was 8.3% lower because the recorded retries took 51.4 seconds in total versus 80.2 seconds. First-attempt and shared costs account for about three quarters of the full 5.9% gap. The retries followed different first-attempt outcomes, and this sample cannot establish how much of the difference came from retaining history. The [highest-input Bench trajectory](results/long_trajectory_bench.md) shows the prompt growth across the attempt boundary. Its first Luna call had 9,770 input tokens and zero prefix-cached tokens.

Both strategies ran on the same six tasks with two repetitions. The external evaluator's combined hidden and public verdict triggered the second attempt. Only the same-context retry received conversation history and the current worktree from attempt one. Both retried both `bench03_negative_amounts` repetitions. Same-context retried the second `bench02_validation_index` repetition, and fresh-context retried the first. Same-context had 5.9% lower model-plus-compute cost per success, with a higher p95 of 77.76 s versus 63.37 s. The step cap stopped three fresh-context attempts and one same-context attempt. There were zero prompt-budget stops. The first `bench01_to_str_none` fresh-context case reached its step cap and passed the external checks, which accounts for 12 verified successes and 11 submissions in that arm. Reviewing every attempt adds $2.50 per success to both estimates. First-attempt variation across independent samples and only three recovery cases per arm limit what this tells us about retaining history.

## Cost model and audit parameters

- **Model calls.** The log supplies billed input, retained gateway cache tokens and output tokens including hidden reasoning. Multiply regular input, cached input and output by their respective course rates. Component-level input is an estimate based on local token shares. Integer largest-remainder allocation preserves the exact billed input and cached token totals. The cached split estimates distribution across components because the gateway only logs one prefix-token count. System, schemas, memory/notes, tool observations, history and output receive separate amounts. History includes the task message, assistant messages and user nudges. A scratchpad read and a compaction summary count as memory/notes.
- **Caches.** Count disk-cache hits and misses per completion, gateway prefix hits and misses per live call and input token, and gateway response-cache header observations separately. Archive and benchmark measurement reports reject fake and local replay records. A report generated explicitly with `--allow-debug` prices those records at zero actual model spend. Shared-price recomputation applies the published input, prefix and output rates to all recorded live usage, including gateway response-cache hits. The M0 archive logs two such hits and M2 logs seven. M0 prices to $0.023851 with shared rates, and the sum of available gateway cost headers is $0.023237. Header coverage is incomplete, so the header sum cannot establish the exact amount charged.
- **Tools and infrastructure.** Estimate at the course dollar rate applied to measured elapsed wall time as a provisioned-worker-time proxy. New bench trajectories include setup, tools, API waiting and external evaluation. Archived trajectories use the starter's agent wall time. M2 adds the duration of its 44 task-boundary model calls from the separate memory logs, assigned using the cumulative counters in `memory/history.jsonl`. Historical wall times do not include external evaluation and may miss local memory-backend overhead. Compare latency only within each suite and measurement setup. Report median, mean and nearest-rank p95.
- **Retries.** Report the incremental model and infrastructure spend after attempt one. Those amounts are already included in the corresponding model and compute totals. The ledger also counts transport retries and context-refused requests. Neither contributes an additional priced completion without a successful response and usage record.
- **Human time.** Model one ten-minute review of the final attempt for every completed task. Add ten minutes of engineer rework for each final failure. Costs use the shared hourly rate. The human time figures are pricing assumptions. Review of intermediate attempts can be priced with `--review all`. `--review none` counts zero review minutes and retains final-failure rework.
- **Denominators.** A completed case has a terminal external result, including a failure or a budget stop. Submitted and successful counts are tracked separately. Total spend on the arm, including failed cases and attempts, is divided by each denominator. Cost per success is empty when zero cases pass.

The table splits each arm's total into four additive terms in USD. The first two columns exclude work after attempt one. Shared setup and evaluation time outside the retry is included in infrastructure. [Bench comparison data](results/bench_comparison.csv)

| Arm | First-attempt model net of caching | First-attempt and shared infrastructure | Additional model + compute for retries | Estimated review + rework | Total estimated |
|---|---:|---:|---:|---:|---:|
| Luna baseline | 0.015301 | 0.008151 | 0.000000 | 120.00 | 120.023452 |
| 4o-mini | 0.024555 | 0.008076 | 0.000000 | 140.00 | 140.032631 |
| Routing | 0.025595 | 0.009783 | 0.000000 | 130.00 | 130.035378 |
| Cascade | 0.030800 | 0.012424 | 0.008138 | 120.00 | 120.051362 |
| Same-context retry | 0.033861 | 0.009863 | 0.008869 | 120.00 | 120.052592 |
| Fresh-context retry | 0.035901 | 0.010307 | 0.009675 | 120.00 | 120.055883 |

The retry term is already included in the CSV's all-attempt model and infrastructure columns. The three first-attempt failures still contribute to total cost, and the 12 final successes give $10.004280 per success. Routing illustrates the two denominators with a final failure. Its $130.035378 total is $10.836281 per completed task across 12 cases and $11.821398 per success across 11 passes.

Use the standalone reporter for a single archived configuration, different review assumptions, or a full audit of Task 3:

```bash
python task3_economics/cost_report.py task2_long_term/logs/M2 \
  --aggregate task2_long_term/results/M2_results.json --pricing pricing.json \
  --review all --output /tmp/task3-m2-all.json
```
