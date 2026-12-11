# Long trajectory

The P0 trajectory with the largest cumulative billed input was run 3, `explore_unused_stages`. It used 7 paid calls and ended `submitted`, with success = true. Input totaled 35,065 tokens and output totaled 2,640 tokens. Its model cost was $0.002581.

| Component | Call 1 tokens | Final call tokens | Total tokens | Model cost (USD) |
|---|---:|---:|---:|---:|
| System prompt | 80 | 128 | 822 | 0.000043755 |
| Tool schemas | 523 | 835 | 5,364 | 0.000284905 |
| Memory and notes | 0 | 0 | 0 | 0.000000000 |
| Tool observations | 0 | 6,003 | 27,744 | 0.000893610 |
| Replayed history | 38 | 293 | 1,135 | 0.000038605 |
| Output | 28 | 890 | 2,640 | 0.001320000 |

Input grew from 641 billed tokens in call 1 to 7,259 in call 7. The observation share grew from 0 to 6,003 allocated tokens. The observation share's largest single increase was +3,133 allocated tokens at call 3 (`step3`). Total billed input changed by +3,304 tokens in that call. Bill-based component estimates may vary even for locally unchanged prompt text because the per-call scaling ratio varies. See `long_trajectory_calls.csv` for component time series and original JSONL line numbers.

The log contains 0 refused call(s). A refused request contributes no gateway usage. Its local context estimate remains in the source log.
