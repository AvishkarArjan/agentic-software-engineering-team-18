# Task 4 — Analysis

Measured runs (see `results/table.md`, logs in `logs/`, raw runner results in `results/raw/`):

- `openai.gpt-4o-mini` (main comparison, the loops have failures to differ on): **2 runs × 10 bench tasks × 3 configurations**
- `openai.gpt-6-luna` (default model): **2 runs × 10 bench tasks × 3 configurations** (run 2 as a
  second invocation with `--cache-salt run2`, so it is a genuine second run, not a cache replay)
- Same step and token budget for every configuration (30 steps / 400k prompt tokens per task;
  reflexion splits 30 over up to 3 attempts = 10 steps each). Cache off for all measured runs.
- Cost = billed tokens × `pricing.json` (what the UPB gateway bills).

## Results (from `results/table.md`)

| model | loop | success rate | mean steps | mean tokens | mean wall s | cost/task | cost per success |
|---|---|---|---|---|---|---|---|
| gpt-4o-mini | act_only | **0.65** | 9.1 | 26.7k | 29 | $0.0027 | **$0.0041** |
| gpt-4o-mini | react_thought | 0.55 | 11.2 | 65.2k | 62 | $0.0061 | $0.0110 |
| gpt-4o-mini | reflexion | 0.55 | 16.4 | 58.0k | 87 | $0.0062 | $0.0113 |
| luna | act_only | 1.0 | 7.5 | 29.7k | 26 | $0.0014 | $0.0014 |
| luna | react_thought | 1.0 | 7.8 | 31.6k | 86 | $0.0015 | $0.0015 |
| luna | reflexion | 0.9 | 10.4 | 44.2k | 90 | $0.0023 | $0.0026 |

Per task (4o-mini, 2 runs each, `OK`=solved both, `F`=failed):
`01: act OKOK / react OKOK / refl OKOK · 02: act OKOK / react FOK / refl FOK · 03,04,05: F F F for all loops · 06,07,09: OK for all · 08: act OKOK / react OKF / refl OKOK · 10: act FOK / react OKF / refl FF`

## The two axes

- **eager ↔ deliberate:** `act_only` is the most eager (no reasoning required, direct tool
  calls). `react_thought` is one notch more deliberate (a forced visible thought on every tool
  call). `reflexion` is the most deliberate *in structure* (attempts + grounded evaluation +
  critique), but within one attempt it is as eager as `react_thought`.
- **commit ↔ self-correcting:** `act_only` and `react_thought` commit (one attempt, done).
  `reflexion` self-corrects — but its correction signal is the project's own check runner,
  which is **silent on the six issue-only tasks** (their checks pass before and after a fix).

Placement: act_only (eager, commit) · react_thought (slightly deliberate, commit) ·
reflexion (deliberate by structure, self-correcting).

## Which pattern for which task

By feedback type (success rate, 4o-mini):

| feedback | tasks | act_only | react_thought | reflexion |
|---|---|---|---|---|
| failing-test | 01, 02, 10 | 1.00 | 0.75 | 0.75 |
| issue-only | 03–08 | 0.50 | 0.42 | 0.50 |
| misleading | 09, 10 | 0.75 | 0.75 | 0.50 |

- **With a reliable test signal** (failing-test tasks) reflexion is the pattern to bet on in
  principle — a test failure is exactly the grounded signal it needs. Our sample is too small
  to show that advantage (2 runs; the differences are 1–2 tasks, within noise). Honest
  reading: on this benchmark reflexion bought nothing.
- **With no signal** (issue-only, 6 of 10 tasks) reflexion degenerates into "spend a fresh
  10-step budget and hope": it used 37 attempts for 20 runs (1.85/task), rescued only 2 runs,
  and cost ~2× act_only per success ($0.0113 vs $0.0041). Don't run a self-correcting loop
  against tasks where the evaluator cannot see a failure.
- **Misleading feedback** (test fails far from the cause) punished reflexion here (0.50): its
  critique is grounded in the *misleading* failure, so retries inherit the wrong hypothesis.
- Tasks 03–05 (money/refund and shared-errors edge cases) defeated **every** loop on
  4o-mini in both runs — they need a stronger model or a longer budget, not a different loop.

## Act-only ablation

- **Removed:** the forced visible `thought` argument and the prompt rule that demands it.
- **Could not remove:** luna's hidden reasoning (the gateway ignores `reasoning_effort`) and
  whatever the model writes voluntarily.
- **Result (4o-mini):** deleting the visible reasoning did **not** hurt — act_only solved
  *more* (0.65 vs 0.55) at **less than half the cost** (652k → 533k total tokens;
  $0.0041 vs $0.0110 per success) and twice as fast (29 s vs 62 s mean wall-clock). With luna
  both loops solve 10/10, so there is nothing to separate.
- **Why react_thought got expensive:** two runaway runs (bench02 run 1: 30 steps / 332k
  tokens; bench10 run 1: 30 steps / 228k) dominate its token total; the required thoughts make
  every replayed step heavier.
- **Does this match the lecture claim?** The lecture's claim (ReAct's explicit thought →
  action → observation beats act-only) is **not supported by our measurement** on the bench
  suite with 4o-mini. With n = 2 runs we cannot claim the reverse either — what our data does
  support: visible per-call reasoning is *not necessary* for this task suite, and it is
  strictly more expensive. The honest limit: luna's hidden reasoning means our "act_only"
  still contained reasoning — we could only remove the *visible* part.

## Reflexion specifics (the sheet's question)

- Runs solved only on attempt 2 or 3: **3 / 60** overall (2/20 with 4o-mini, 1/20 with luna —
  the luna case is bench03 run 2, solved in 17 steps = 10 + 7).
- Of those: **all three had attempt 1 stop at `max_steps`** — i.e. the "second-attempt success"
  was the first attempt simply running out of its 10-step budget, **not** genuine
  self-correction. Runs where attempt 1 submitted but failed the checks and a retry fixed it:
  **0 across all 60 runs**.
- On luna, reflexion's failure is the budget split, not the reasoning: bench08 needs 15–16
  steps (react_thought/act_only solve it in one attempt), but reflexion only gets 10 per
  attempt — it failed **both** luna runs with `stop=max_steps`.

## Selection (one sentence each)

- **Reliable tests + budget for retries** → reflexion (grounded retries are the right tool;
  our data just didn't have enough runs to show the gain).
- **Weak/no test signal** → the cheapest committing loop (`act_only` here): spend the money on
  a better model or more samples instead of blind retries.
- **Strong model (luna)** → act_only: 10/10 in both runs like react_thought, lowest
  wall-clock (26 s vs 86 s) and equal cost; reflexion spent 25% more tokens for 18/20 —
  its machinery only adds latency when the model is strong enough to solve tasks first try.

Total measured cost of this comparison: ≈ **$0.40** (4o-mini $0.30, luna $0.11) — matching the
README's ~$0.40 estimate.
