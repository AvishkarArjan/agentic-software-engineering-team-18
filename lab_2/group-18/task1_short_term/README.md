# Task 1 Context Policies — P0 through P3

P0–P3 implementation and experiment evidence are summarized in the project root
`README.md`. Aggregate JSON files and selected per-task logs are kept in
`task1_short_term/results/` and `task1_short_term/logs/`. That scoped evidence
location is an integration decision modeled on Task 4; the checked-in project
instructions do not prescribe an exact Task 1 evidence path. Generated workspaces
are not included. Only P0 has a runner-level stdout/exit-code log; P1, P2, and P3
do not have runner-level logs.

P0 Full Replay is the provided baseline in `mini_agent/policies.py`; it is not
duplicated in this directory. P1, P2, and P3 are the registered extensions below.
The completed P0, P1, and P2 runs and the approved P3 baseline each have 21
aggregate rows (`finished: true`). P0 has a runner-level stdout/exit-code log;
P1, P2, and P3 have aggregate and per-task records but no runner-level logs.

## Context budget breakdown

`budget_breakdown.py` reads the committed `llm.jsonl` call logs and writes the
token split of one long trajectory (system prompt, task, tool schemas,
conversation history, tool observations, scratchpad/notes) at the first and last
model call:

```bash
# from the group-18 folder
python task1_short_term/budget_breakdown.py                    # -> results/budget_breakdown.csv (P0)
python task1_short_term/budget_breakdown.py \
  --root task1_short_term/logs/p3_compaction_7500_baseline_20261209 \
  --out  task1_short_term/results/budget_breakdown_p3.csv      # -> results/budget_breakdown_p3.csv (P3)
```

The trajectory is selected as the highest `wall_clock_s` in `result.json` under
the given root, so the choice is reproducible (P0: run 3 `explore_unused_stages`,
29.25 s, 1,063 → 7,536 tokens; it reproduces the numbers in
`results/P0_REPORT.md`). The script only parses logs — no gateway calls.

## P1 — Sliding Window

`SlidingWindow` is registered as `sliding_window` when this module is loaded by
the runner. It preserves every `system`, `task`, and `memory` message, plus all
messages belonging to the latest `keep_last` distinct interaction steps. The
default is six steps. It returns messages in their original order and does not
mutate history, summarize, or rewrite messages.

Run it through the existing extension mechanism:

```bash
python -m mini_agent.runner explore \
  --policy sliding_window \
  --extra-modules task1_short_term/policies.py \
  --policy-options '{"keep_last": 6}'
```

`keep_last` must be a positive integer. Every `prepare()` call emits a
`policy_window` log event with `reporting_scope: "this_prepare_call_only"`,
the dropped step IDs, and descriptors for all dropped messages. This is
per-model-call reporting: an older message can be reported again on the next
call if it remains outside the window. The policy's `stats()` reports
`total_dropped_messages_across_calls` (including these repeated drops),
`unique_dropped_steps` (unique numeric step IDs for this policy instance), and
the dropped steps/messages from the most recent call.

Step groups are indivisible: assistant tool-call messages and their tool
results, along with observation/nudge messages tagged with that step, are all
kept or all dropped together.

## P2 — Observation Shaping

P2 is a separate policy named `observation_shaping`, implemented in
`task1_short_term/observation_shaping.py`. It keeps every message in the same
order and preserves each message's role, kind, step, and tool-call identifiers.
Only recognized successful `tool`/`observation` JSON contents are shaped in the
outgoing view. The original agent history is not mutated. System, task,
assistant, user-nudge, errors, malformed JSON, and observations whose tool name
cannot be mapped unambiguously are passed through unchanged.

Select P2 through the runner extension mechanism:

```bash
python -m mini_agent.runner explore \
  --policy observation_shaping \
  --extra-modules task1_short_term/observation_shaping.py \
  --policy-options '{"search_max_matches": 40, "search_match_max_chars": 160, "list_files_max_paths": 40, "read_file_max_chars": 1200, "run_command_max_chars": 2000}'
```

All caps are positive integers and can be independently overridden through
`--policy-options`:

| Option | Default | Applies to |
|---|---:|---|
| `search_max_matches` | 40 | Retained `search_code.output.matches` |
| `search_match_max_chars` | 160 | Optional text of each recognizable `path:line: text` search match; the path and line prefix remain protected, so this is a soft cap when the prefix itself is longer |
| `list_files_max_paths` | 40 | Retained `list_files.output.files` |
| `read_file_max_chars` | 1,200 | `read_file.output.content`, retaining complete numbered lines where possible and the numbered prefix if one line itself exceeds the cap |
| `run_command_max_chars` | 2,000 | `run_command.output.output`, at a line boundary where possible |

P2 keeps the existing JSON result shape and adds policy metadata when shortening
content: list outputs retain their total `count`; search results retain
`total_matches`; read-file outputs retain `path`, `start_line`, and any
continuation `note`; command outputs retain `exit_code`. Fields such as
`matches_omitted_by_policy`, `files_omitted_by_policy`,
`content_omitted_chars`, and `output_omitted_chars`, plus explicit
`[P2 omitted ...]` markers, describe omissions. The top-level `truncated` flag
is set when shaping truncates a successful result. Protected metadata is never
removed merely to force a strict serialized-size limit, so a very long path,
line prefix, or other protected field can leave a result above its payload cap.

### Exact read deduplication

Within one `prepare()` call, successful `read_file` observations are considered
duplicates only when path, validated requested start/end range metadata,
returned range metadata, continuation note, and full file content match
exactly. If the request range cannot be decoded safely, the result is not
deduplicated. Errors, malformed results, different paths, ranges, or content
are never deduplicated. The later tool-result message remains in the
conversation with its original role, kind, step, and `tool_call_id`; only its
content is replaced by a JSON-preserving reference containing the earlier
observation's step, message index, tool-call ID, and path. The first observation
remains the reference target, so references do not form ambiguous chains.

### Savings and tests

Each `prepare()` emits a `policy_observation_shaping` event with original and
shaped observation characters/tokens, per-call savings, shaped-observation and
duplicate counts, and omission counts. `stats()` exposes the last call and
cumulative sums. Since the same history can be prepared before multiple model
calls, cumulative savings are explicitly **sums across prepare calls, not unique
observations or unique tokens saved**. Token counts use the project's
`count_tokens()` approximation (cl100k_base when available, otherwise a
character-based fallback); actual gateway tokenization may differ.

Run the deterministic P2 tests without Gateway requests:

```bash
./.venv/bin/python -m pytest -q tests/test_observation_shaping_policy.py
```

The test module includes a runner smoke test using the local `fake` model and
temporary run/result directories.

### Recorded full P2 experiment

The recorded 7-question × 3-run Explore experiment used these settings and wrote
the artifacts named below. This is documentation of the existing run, not an
instruction to rerun or overwrite it.

```bash
./.venv/bin/python -m mini_agent.runner explore \
  --policy observation_shaping \
  --extra-modules task1_short_term/observation_shaping.py \
  --policy-options '{"search_max_matches": 40, "search_match_max_chars": 160, "list_files_max_paths": 40, "read_file_max_chars": 1200, "run_command_max_chars": 2000}' \
  --memory none --loop react \
  --model openai.gpt-6-luna --runs 3 \
  --context-limit 8000 --cache-mode off \
  --run-dir logs/p2_observation_shaping_20261209 \
  --out results/p2_observation_shaping_20261209.json
```

## P3 — Single-stage compaction

P3 is registered as `compaction` by `task1_short_term/compaction.py` and uses
the existing `ContextPolicy` seam. It does not edit Agent history, the runner,
or shared policy code. Each `prepare()` returns a new outgoing view; the source
history remains unchanged whether compaction succeeds or fails.

The experiment defaults are a **7,500-token trigger**, an **8,000-token Agent
context limit**, the **latest two complete interaction steps**, a **1,000-token
summary completion reserve**, and a **500-token safety margin**. Options are
configurable through `--policy-options`; the default trigger is not lowered to
make an individual request fit.

```bash
python -m mini_agent.runner explore \
  --policy compaction \
  --extra-modules task1_short_term/compaction.py \
  --policy-options '{"token_threshold": 7500, "keep_recent_steps": 2, "summary_max_tokens": 1000, "context_limit": 8000, "summary_completion_reserve": 1000, "summary_safety_margin": 500}'
```

The policy trigger estimate is the outgoing message token estimate plus a
900-token allowance for tool schemas (the current local schema estimate is 867).
The runner performs the authoritative check using its actual schemas and stops
without sending a request if the total exceeds its configured context limit.
Token counting is approximate and may differ from provider tokenization.

### Summary request and compaction behavior

The approved P3 run's `explore_unused_stages` task includes a successful
compaction at prepare step 14. The original run's Scratchpad (`notes.md`, not
included in the scoped Task 1 logs) recorded:

> Tests commonly assert that `get_stage("<name>")` returns the expected
> transform class.
>
> Several transform registrations use aliases rather than names suggested by
> their file names: `clip_max_score` → `clip_alt_score`;
> `default_fill_count` → `default_alt_count`.

Source: `logs/p3_compaction_7500_baseline_20261209/explore_compaction_none_react_20261209_151437_run1/explore_unused_stages/notes.md`
in the original experiment output; the matching successful event is in the
selected task trace at
`task1_short_term/logs/p3_compaction_7500_baseline_20261209/explore_compaction_none_react_20261209_151437_run1/explore_unused_stages/llm.jsonl`.

At/above the threshold, the separate summary request contains exactly two
messages: summary instructions and a JSON payload of **only the older complete
interaction groups selected for removal**. System prompt, task, and memory are
not included in that side request; they are retained unchanged in the outgoing
Agent context. The most recent two complete steps are excluded from the summary
input and likewise preserved unchanged. Older assistant tool calls and all
matching results are validated and serialized together as one step group.

If a later compaction is needed in the same policy instance, only a prior
summary whose exact text this instance wrote is treated as its own replaceable
summary; it is preserved in the outgoing view until the replacement has passed
preflight, generation, and scratchpad verification. Other `summary` messages
are treated as ordinary conversation history.

The policy estimates the constructed instruction-plus-payload request using
the exact serialized message content (including roles/framing and JSON data).
With the completion reserve and safety margin, the summary input budget is:

```text
8,000 context limit - 1,000 completion reserve - 500 safety margin
= 6,500 input tokens
```

For example, at a 7,500 Agent trigger, suppose stable system/task/memory
messages use 300 tokens, older groups use 5,133, and the latest two steps use
1,200. The message estimate is 6,633; with the estimated 867 tool-schema
tokens, the Agent context reaches 7,500. The summary request does **not** send
all 6,633 message tokens: it sends the 5,133 old-history tokens plus the
instructions and JSON formatting. If that exact request estimates at 5,483
tokens, adding the reserve and margin gives 6,983, within 8,000. The policy
computes this estimate from the actual constructed request; 350 tokens of
instruction/formatting overhead in this illustration is not a fixed allowance.

If older groups plus instructions exceed 6,500 tokens, compaction fails
closed: the 7,500 threshold is unchanged, no summary request is sent, original
history is returned, and a failure event records the estimate and reason. The
runner may then refuse the original Agent context if its authoritative count
exceeds 8,000. After successful summary generation, the policy checks the
proposed final outgoing view plus the tool-schema allowance against 8,000
before writing the scratchpad.

Summary output must contain exactly these non-empty sections, in order:
`Current State`, `Next Steps`, and `Important Learnings`. The policy uses the
existing task notes callbacks conservatively: an empty notes file can be
claimed; non-empty content can be replaced only when it exactly matches the
summary previously committed by this policy instance. For a successful write,
the policy reads the file back, validates that it matches the generated
canonical summary, and inserts that verified content into the outgoing view.
This is not an atomic compare-and-write operation; the read/check/write sequence
can race with another writer. Also, an externally cleared notes file after the
policy previously owned notes is not distinguished from an initially empty file,
and a failed read-back can leave the write in place. These are implementation
caveats; fail-closed history behavior does not imply scratchpad rollback.

Every attempted compaction emits a `policy_compaction` event with success or
failure, reason, input/output and Agent-context token estimates, retained and
removed step IDs, and final budget status. `stats()` reports cumulative attempt,
success, and failure counts and the latest event. Failures in grouping,
budget preflight, generation, validation, notes ownership, write/read-back, or
final-budget validation preserve source history. A previously failed identical
history is not retried repeatedly on each `prepare()` call.

Run P3 deterministic fake-model/fake-notes tests without Gateway access:

```bash
./.venv/bin/python -m pytest -q tests/test_compaction_policy.py
```

### Recorded P3 experiments

Three distinct P3 configurations are preserved. Do not combine their results.

| Configuration | Aggregate result | Logs | Status |
|---|---|---|---|
| Historical threshold 5,500 (`keep_recent_steps=2`, summary max 1,000) | `results/p3_compaction_20261209.json` | `logs/p3_compaction_20261209/` | 21 rows, finished; 15/21 successful (71.4%). Earlier configuration, not the approved baseline. |
| Historical adaptive threshold 4,300 (summary max 700; other options recorded in JSON) | `results/p3_compaction_adaptive_20261209_v2.json` | `logs/p3_compaction_adaptive_20261209_v2/` | Aggregate reports 21 rows and finished; 16/21 successful (76.2%). One task-level `result.json` is absent from the logs, so the matching LLM trace is retained but that task result cannot be independently verified from its per-task result file. |
| **Approved baseline:** threshold 7,500, context limit 8,000, retain 2 steps, completion reserve 1,000, safety margin 500 | `results/p3_compaction_7500_baseline_20261209.json` | `logs/p3_compaction_7500_baseline_20261209/` | 21 rows, finished; 17/21 successful (81.0%). This is the approved baseline, not a replacement for the historical runs. |

The approved baseline's aggregate records 394,045 prompt tokens, 15,811
completion tokens, 124 calls, and 369.4 seconds. Its logs record 11 compaction
attempts (7 successes, 4 budget-preflight failures) and 3 context-limit refusals.
These values describe this run only; they do not establish that the 7,500 trigger
will always compact successfully.

The exact approved baseline configuration is recorded in the result JSON. To
reproduce the invocation (only with separate authorization, and using new output
paths), the options were:

```bash
python -m mini_agent.runner explore \
  --policy compaction \
  --extra-modules task1_short_term/compaction.py \
  --policy-options '{"token_threshold":7500,"keep_recent_steps":2,"summary_max_tokens":1000,"context_limit":8000,"summary_completion_reserve":1000,"summary_safety_margin":500}' \
  --memory none --loop react --model openai.gpt-6-luna --runs 3 \
  --context-limit 8000 --cache-mode off \
  --run-dir <new-unique-log-directory> --out <new-unique-result-file>
```

P0's completed baseline result and logs are documented in the project root README
and in `task1_short_term/results/P0_REPORT.md`. The earlier partial P0 log directory
is kept distinct from the complete P0 run.

The P3 implementation was audited read-only before this baseline. In addition to
the notes ownership/read-back caveats above, a failure in the policy logging
callback can escape the normal fallback path. These known limitations are not
fixed by this integration; the baseline measures the implementation as run.
