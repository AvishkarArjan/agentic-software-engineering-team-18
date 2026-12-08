| model | loop | runs | n | success_rate | mean_steps | mean_tokens | mean_wall_s | cost_usd_total | cost_per_task | cost_per_success | success_rate_failing_test | success_rate_issue_only | success_rate_misleading | refl_solved_attempt2plus | refl_attempt1_max_steps | refl_attempt1_submitted_failed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| default | act_only | 2 | 20 | 1.0 | 7.5 | 29674 | 26.2 | 0.029 | 0.0014 | 0.0014 | 1 | 1 | 1 | 0 | 0 | 0 |
| default | react_thought | 2 | 20 | 1.0 | 7.8 | 31636 | 85.9 | 0.0309 | 0.0015 | 0.0015 | 1 | 1 | 1 | 0 | 0 | 0 |
| default | reflexion | 2 | 20 | 0.9 | 10.4 | 44246 | 90.4 | 0.0462 | 0.0023 | 0.0026 | 1 | 0.83 | 1 | 1 | 1 | 0 |
| openai.gpt-4o-mini | act_only | 2 | 20 | 0.65 | 9.1 | 26658 | 29.2 | 0.0534 | 0.0027 | 0.0041 | 1 | 0.5 | 0.75 | 0 | 0 | 0 |
| openai.gpt-4o-mini | react_thought | 2 | 20 | 0.55 | 11.2 | 65232 | 62.0 | 0.121 | 0.0061 | 0.011 | 0.75 | 0.42 | 0.75 | 0 | 0 | 0 |
| openai.gpt-4o-mini | reflexion | 2 | 20 | 0.55 | 16.4 | 58035 | 87.0 | 0.1245 | 0.0062 | 0.0113 | 0.75 | 0.5 | 0.5 | 2 | 2 | 0 |

0 fake-model rows skipped (not measurements).
