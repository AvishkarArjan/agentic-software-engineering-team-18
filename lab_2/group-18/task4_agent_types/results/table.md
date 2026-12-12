| model | loop | runs | n | success_rate | success_rate_sd | mean_steps | mean_tokens | mean_wall_s | cost_usd_total | cost_per_task | cost_per_success | success_rate_failing_test | success_rate_issue_only | success_rate_misleading | refl_solved_attempt2plus | refl_attempt1_max_steps | refl_attempt1_submitted_failed | refl_repro_missing | refl_never_green |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| openai.gpt-4o-mini | act_only | 3 | 30 | 0.567 | 0.047 | 11.1 | 48237 | 18.1 | 0.1338 | 0.0045 | 0.0079 | 1.0 | 0.444 | 0.5 | 0 | 0 | 0 | 0 | 0 |
| openai.gpt-4o-mini | react_thought | 3 | 30 | 0.567 | 0.047 | 12.2 | 71998 | 27.0 | 0.202 | 0.0067 | 0.0119 | 1.0 | 0.444 | 0.5 | 0 | 0 | 0 | 0 | 0 |
| openai.gpt-4o-mini | reflexion | 3 | 30 | 0.433 | 0.047 | 26.4 | 91863 | 64.1 | 0.294 | 0.0098 | 0.0226 | 0.833 | 0.333 | 0.333 | 8 | 7 | 1 | 11 | 7 |
| openai.gpt-6-luna | act_only | 2 | 20 | 1.0 | 0.0 | 7.5 | 31025 | 16.0 | 0.0301 | 0.0015 | 0.0015 | 1.0 | 1.0 | 1.0 | 0 | 0 | 0 | 0 | 0 |
| openai.gpt-6-luna | react_thought | 2 | 20 | 1.0 | 0.0 | 7.8 | 33674 | 18.1 | 0.0335 | 0.0017 | 0.0017 | 1.0 | 1.0 | 1.0 | 0 | 0 | 0 | 0 | 0 |
| openai.gpt-6-luna | reflexion | 2 | 20 | 1.0 | 0.0 | 18.9 | 84177 | 55.6 | 0.0854 | 0.0043 | 0.0043 | 1.0 | 1.0 | 1.0 | 11 | 11 | 0 | 0 | 5 |

0 fake-model rows skipped (not measurements).
