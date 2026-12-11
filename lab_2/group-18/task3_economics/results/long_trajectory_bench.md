# Highest-input Bench trajectory

`retry_same`, `bench02_validation_index`, run 2, used 23 calls over 2 attempts. The final success flag was `true`. It had the largest cumulative billed input in Bench at 150,172 tokens, including 127,821 prefix-cached tokens. Model calls cost $0.009765055 at the course rates.

| Component | Call 1 tokens | Final call tokens | Total tokens | Model cost (USD) |
|---|---:|---:|---:|---:|
| System prompt | 79 | 136 | 2,828 | 0.000199120 |
| Tool schemas | 519 | 883 | 18,449 | 0.001300030 |
| Memory and notes | 0 | 0 | 0 | 0.000000000 |
| Tool observations | 0 | 10,566 | 102,062 | 0.005003785 |
| Replayed history | 36 | 2,486 | 26,833 | 0.001361620 |
| Output | 15 | 76 | 3,360 | 0.001900500 |

Tool observations grew most at call 20, with +1,670 allocated tokens. Total input grew from 634 tokens in call 1 to 14,071 in call 23.

Call 17 was the most expensive in this trajectory at $0.001330750. Attempt 2 used `openai.gpt-6-luna` with 9,770 input tokens, including 0 prefix-cached tokens. [Original call](../logs/bench-main/retry_same/run-02/bench02_validation_index/attempt-02/llm.jsonl#L1) · [Per-call component data](long_trajectory_bench_calls.csv)
