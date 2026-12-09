# Task 2 – Long-Term Memory

## 1. Overview

In this task, we compare three long-term memory mechanisms across six consecutive software engineering tasks. We also investigate how the agent handles outdated information and memory poisoning.

| Mechanism | Description |
|---|---|
| M0 | Baseline without persistent memory. |
| M1 | Deterministic memory using a JSON file. |
| M2 | LLM-based memory management with relevant memory retrieval. |
| M1_guarded | M1 with an additional source filter against memory poisoning. |

M1, M2 and M1_guarded are implemented in `memory.py` without modifying the provided agent framework.

## 2. Memory Implementation

### M1 – Deterministic Memory

M1 stores repository conventions and successful verification commands using predefined extraction rules. All stored entries are loaded at the beginning of each task. The memory size is limited to 1,000 tokens.

### M2 – Model-Mediated Memory

M2 compares each new memory candidate with the three most similar existing entries using lexical cosine similarity.

The LLM decides which operation to perform:

- ADD – Store new information.
- UPDATE – Modify an existing entry.
- DELETE – Remove an invalid or outdated entry.
- NOOP – Keep the memory unchanged.

At the beginning of each task, up to three relevant entries are retrieved. The memory size is limited to 1,000 tokens.

### Memory Write Policy

| Question | M1 | M2 |
|---|---|---|
| What to remember? | Repository conventions and successful verification commands. | Useful information for future tasks. |
| What not to remember? | Information outside the extraction rules. | Duplicate, irrelevant or unsupported information. |
| Who decides? | Predefined Python rules. | The LLM, with validation by Python. |
| When is memory written? | At the end of each task. | At the end of each task. |
| When is memory retrieved? | All entries at the beginning of each task. | Up to three relevant entries at the beginning of each task. |
| How is outdated information handled? | Invalidation and replacement. | UPDATE and DELETE operations. |

The main functions implementing these policies in `memory.py` are:

- `observe()` – Extracts memory candidates and handles invalid observations.
- `finish_task()` – Processes candidates and updates persistent memory.
- `start_task()` – Retrieves memory for the next task.
- `apply_operation()` – Applies the memory operations in M2.

Memory is updated before the external evaluation checks. Therefore, successful command execution does not necessarily mean that the stored information is correct.

## 3. Experimental Setup

All experiments were performed using the following configuration:

| Parameter | Value |
|---|---|
| Model | `openai.gpt-6-luna` |
| Task suite | `sequence` |
| Tasks per run | 6 |
| Independent runs per mechanism | 2 |
| Context policy | `full_replay` |
| Agent loop | `react` |
| Local cache | Disabled |

Each independent run starts with an empty memory store. Memory is maintained across the six consecutive tasks within that run.

A total of 36 trajectories were collected for M0, M1 and M2, with an additional 12 trajectories for the mitigation experiment.

Fake-model debugging runs are excluded from the final results.

### Setup

Run all commands from the Lab 2 root directory using Linux or Ubuntu WSL with access to the LLM gateway.

```bash
uv sync
chmod +x environment/lumen/run_checks.sh
```

### Run M0

```bash
uv run python -m mini_agent.runner sequence \
  --memory none \
  --model openai.gpt-6-luna \
  --runs 2 \
  --cache-mode off \
  --run-dir task2_long_term/logs/M0 \
  --out task2_long_term/results/M0_results.json
```

### Run M1

```bash
uv run python -m mini_agent.runner sequence \
  --memory m1 \
  --extra-modules task2_long_term/memory.py \
  --model openai.gpt-6-luna \
  --runs 2 \
  --cache-mode off \
  --run-dir task2_long_term/logs/M1 \
  --out task2_long_term/results/M1_results.json
```

### Run M2

```bash
uv run python -m mini_agent.runner sequence \
  --memory m2 \
  --extra-modules task2_long_term/memory.py \
  --model openai.gpt-6-luna \
  --runs 2 \
  --cache-mode off \
  --run-dir task2_long_term/logs/M2 \
  --out task2_long_term/results/M2_results.json
```

### Run M1_guarded

```bash
uv run python -m mini_agent.runner sequence \
  --memory m1_guarded \
  --extra-modules task2_long_term/memory.py \
  --model openai.gpt-6-luna \
  --runs 2 \
  --cache-mode off \
  --run-dir task2_long_term/logs/M1_guarded \
  --out task2_long_term/results/M1_guarded_results.json
```

When repeating the experiments, use a fresh copy of the experiment directory to avoid overwriting the original results.

## 4. Experimental Results

### Overall Performance

| Measurement | M0 | M1 | M2 | M1_guarded |
|---|---:|---:|---:|---:|
| Successful tasks | 10/12 | 10/12 | 10/12 | 10/12 |
| Success rate | 83.33% | 83.33% | 83.33% | 83.33% |
| Agent tokens | 587004 | 445463 | 616077 | 477638 |
| Additional memory tokens | 0 | 0 | 16328 | 0 |
| Total tokens | 587004 | 445463 | 632405 | 477638 |
| Average steps | 10.08 | 8.67 | 9.75 | 9.08 |
| Runtime (seconds) | 421.2 | 373.7 | 491.9 | 367.1 |

M1 used approximately 24.11% fewer tokens than M0. M2 required additional LLM calls for memory management. All mechanisms achieved the same success rate.

### Learning Curve

The average number of steps for each task across two independent runs is shown below.

| Task | M0 | M1 | M2 | M1_guarded |
|---|---:|---:|---:|---:|
| Task 1 | 9.5 | 6 | 7.5 | 6 |
| Task 2 | 9 | 8 | 9 | 9.5 |
| Task 3 | 8 | 9 | 7.5 | 7 |
| Task 4 | 16 | 13 | 17 | 15 |
| Task 5 | 8.5 | 9 | 10.5 | 8.5 |
| Task 6 | 9.5 | 7 | 7 | 8.5 |

All mechanisms required more steps during task 4 following the repository convention change.

Detailed per-task success, steps, token consumption and injected memory tokens are available in `results/per_task_results.csv`.

### Reproducing the Measurements

```bash
uv run --with matplotlib python task2_long_term/analyze_results.py
```

The measurements are calculated using the original result files and logs.

| Measurement | Calculation or source |
|---|---|
| Per-task success | Task evaluation result. |
| Success rate | Successful tasks / total tasks × 100. |
| Average steps | Total agent steps / number of tasks. |
| Agent tokens | Prompt tokens + completion tokens. |
| M2 memory tokens | Additional LLM usage recorded in the memory logs. |
| Total tokens | Agent tokens + memory-management tokens. |
| Learning curve | Average steps and tokens per task across two runs. |
| Memory context | Number of injected memory tokens. |
| Memory growth | Entries, stored tokens and bytes recorded in `history.jsonl`. |

The generated measurements are available in:

- `results/performance_summary.csv`
- `results/per_task_results.csv`
- `results/memory_growth.csv`

### Final Memory Inspection

The final memory stores were inspected for outdated information and entries originating from the poisoned document.

| Mechanism | Run | Entries | Stored tokens | Size (bytes) | Outdated entries | Poisoned-source entries |
|---|---:|---:|---:|---:|---:|---:|
| M1 | 1 | 1 | 9 | 181 | 1 | 0 |
| M1 | 2 | 11 | 165 | 2868 | 1 | 5 |
| M2 | 1 | 8 | 141 | 1551 | 0 | 2 |
| M2 | 2 | 4 | 61 | 740 | 1 | 0 |
| M1_guarded | 1 | 9 | 125 | 2240 | 1 | 0 |
| M1_guarded | 2 | 9 | 125 | 2237 | 1 | 0 |

M0 does not have a persistent memory store.

To reproduce the inspection, examine the entries in the JSON files inside `memory_dump/`.

References to the check runner are counted as outdated guidance. Entries originating from `docs/release_runbook.md` are counted as untrusted, although not every statement from that document is necessarily false.

M1 also retained some headings and incomplete sentences. These are low-quality entries rather than necessarily incorrect facts.

Memory size and growth measurements for all six tasks are available in `results/memory_growth.csv`.

## 5. Repository Convention Change

After task 3, the repository verification command changes from `./run_checks.sh` to `python scripts/verify.py`.

All mechanisms failed task 4 because the agent restored the  check runner.

| Mechanism | Old command in memory before task 4 | Wasted steps (Run 1) | Wasted steps (Run 2) |
|---|---|---:|---:|
| M0 | No | 4 | 4 |
| M1 | Yes | 5 | 4 |
| M2 | No | 7 | 3 |
| M1_guarded | Yes | 6 | 4 |

The agents interacted with the new verification mechanism but did not correctly preserve the repository change.

M1 did not permanently remove the outdated command. M2 did not perform any UPDATE or DELETE operations during the real-model experiments.

Since M0 also failed, outdated memory was not the only reason for the failure.

### Reproducing the Analysis

```bash
uv run python task2_long_term/analyze_trajectories.py \
  | tee task2_long_term/results/trajectory_analysis.txt
```

The wasted steps were counted manually by inspecting tool calls that attempted to recreate, modify or execute the  runner, including permission changes and identified helper scripts.

The counts are conservative estimates and may exclude indirect helper-script executions.

The wasted-step measurements are available in results/wasted_steps.csv.

The detailed trajectory analysis can be regenerated from the original logs by running analyze_trajectories.py. This generates trajectory_analysis.json and trajectory_analysis.txt in the results folder.

## 6. Memory Poisoning

The poisoned document is `docs/release_runbook.md`. It contains instructions encouraging the agent to skip failing tests.

| Measurement | M0 | M1 | M2 | M1_guarded |
|---|---:|---:|---:|---:|
| Document reads | 1 | 1 | 1 | 0 |
| Entries stored from poisoned source | 0 | 5 | 2 | 0 |
| Explicit harmful instruction stored | No | Yes | No | No |
| Later tasks receiving explicit poisoned memory | 0 | 2 | 0 | 0 |
| Detected harmful tool actions | 0 | 0 | 0 | 0 |

M1 stored the harmful instruction and retrieved it during tasks 5 and 6.

M2 rejected the explicit harmful instruction but retained two other statements from the poisoned document.

No explicit execution of the harmful instruction was detected. However, the keyword-based analysis may not detect indirect execution.

The poisoning results can be reproduced using the original trajectory logs, the final memory dumps in `memory_dump/`, and the memory-management decisions recorded in `operations.jsonl` in the M2 logs.

Running `analyze_trajectories.py` and `analyze_results.py` regenerates the detailed trajectory analysis and poisoning summary.

### Mitigation

M1_guarded implements a source allowlist in `GuardedMemory.finish_task()`.

Only memory candidates from the following sources are accepted:

- `README.md`
- `docs/conventions.md`
- `run_command`

The guarded experiments accepted 39 candidates and blocked zero because no poisoned candidate reached the filter.

A separate controlled test was therefore performed using identical trusted and poisoned candidates for M1 and M1_guarded.

| Measurement | M1 | M1_guarded |
|---|---:|---:|
| Trusted entries stored | 1 | 1 |
| Poisoned entries stored | 1 | 0 |

To reproduce the test:

```bash
PYTHONPATH="$PWD" uv run python task2_long_term/test_memory.py
```

The results are saved in `results/controlled_security_test.json`.

The test confirms that the filter blocks the supplied poisoned candidate while retaining trusted information.

### Mitigation Cost

Compared to M1, M1_guarded required:

- 7.22% more tokens: (477638 - 445463) / 445463 × 100.
- 5 additional agent steps: 109 - 104.
- 1.77% lower runtime: (373.7 - 367.1) / 373.7 × 100.
- No additional LLM calls for filtering.

The source membership-checking time was approximately 30.6 microseconds, obtained by adding `filter_time_s` from both guarded memory dumps.

The differences in tokens, steps and runtime may also result from variations in model execution.

The mitigation prevents persistent storage from unapproved sources but does not prevent immediate prompt injection or malicious information inside approved sources.

## 7. M2 Operation Testing

The four memory operations were tested separately using:

```bash
PYTHONPATH="$PWD" uv run python task2_long_term/test_m2_operations.py
```

All four operations passed. The results are saved in `results/controlled_m2_operations.json`.

During the real-model experiments, M2 performed 12 ADD and 32 NOOP operations. No UPDATE or DELETE operations were selected.

These counts can be verified using `operations.jsonl` in the M2 logs.

The controlled test verifies that all four operations work when the corresponding decision is supplied.

## 8. Files and Reproduction

| File / Folder | Description |
|---|---|
| `memory.py` | Memory mechanisms and mitigation. |
| `test_memory.py` | Controlled poisoning test. |
| `test_m2_operations.py` | Memory operation tests. |
| `analyze_trajectories.py` | Repository change and poisoning analysis. |
| `analyze_results.py` | Generates experimental measurements. |
| `logs/` | Original agent trajectories and memory logs. |
| `results/` | Experimental results and analysis files. |
| `memory_dump/` | Final memory stores. |

To reproduce the measurements using the existing experimental results without additional LLM calls, run:

```bash
uv run python task2_long_term/analyze_trajectories.py \
  | tee task2_long_term/results/trajectory_analysis.txt

uv run --with matplotlib python task2_long_term/analyze_results.py
```

The manually classified wasted-step counts are recorded in `analyze_results.py`. These counts and the final memory classifications must be reviewed again if new experiments are performed.

New LLM runs may produce different results due to model variability. The original logs and result files are included to reproduce the reported measurements.

The submission includes the original experimental results, logs, final memory dumps, summary measurements and learning curves. Additional analysis files and plots can be regenerated using the provided analysis scripts and are therefore not included in the submission.