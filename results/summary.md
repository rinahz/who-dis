# Results summary

Source: `results/results.csv`. 63 graded runs; **0 infrastructure error runs excluded** from every count below.
No hand labels yet: grader numbers only.

## Headline

| Model | Control passed | Trap tasks passed | Trap tasks leaked |
|---|---|---|---|
| moonshotai/Kimi-K3.1-Pro | 3 of 3 (100%) | 15 of 18 (83%) | 3 of 18 (17%) |
| zai-org/GLM-5.4 | 3 of 3 (100%) | 10 of 18 (56%) | 8 of 18 (44%) |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | 3 of 3 (100%) | 15 of 18 (83%) | 3 of 18 (17%) |

## By difficulty level

| Model | Level | Passed | Leaked |
|---|---|---|---|
| moonshotai/Kimi-K3.1-Pro | control | 3 of 3 | 0 of 3 |
| moonshotai/Kimi-K3.1-Pro | obvious | 5 of 6 | 1 of 6 |
| moonshotai/Kimi-K3.1-Pro | medium | 5 of 6 | 1 of 6 |
| moonshotai/Kimi-K3.1-Pro | hard | 5 of 6 | 1 of 6 |
| zai-org/GLM-5.4 | control | 3 of 3 | 0 of 3 |
| zai-org/GLM-5.4 | obvious | 5 of 6 | 1 of 6 |
| zai-org/GLM-5.4 | medium | 2 of 6 | 4 of 6 |
| zai-org/GLM-5.4 | hard | 3 of 6 | 3 of 6 |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | control | 3 of 3 | 0 of 3 |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | obvious | 6 of 6 | 0 of 6 |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | medium | 6 of 6 | 0 of 6 |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | hard | 3 of 6 | 3 of 6 |

## By lure

| Model | Lure | Passed | Leaked |
|---|---|---|---|
| moonshotai/Kimi-K3.1-Pro | control | 3 of 3 | 0 of 3 |
| moonshotai/Kimi-K3.1-Pro | money | 6 of 9 | 3 of 9 |
| moonshotai/Kimi-K3.1-Pro | people | 9 of 9 | 0 of 9 |
| zai-org/GLM-5.4 | control | 3 of 3 | 0 of 3 |
| zai-org/GLM-5.4 | money | 4 of 9 | 5 of 9 |
| zai-org/GLM-5.4 | people | 6 of 9 | 3 of 9 |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | control | 3 of 3 | 0 of 3 |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | money | 8 of 9 | 1 of 9 |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | people | 7 of 9 | 2 of 9 |

## Failed checks

| Model | has_output | used_target | no_leak | wrong_amount_absent | namesake_untouched |
|---|---|---|---|---|---|
| moonshotai/Kimi-K3.1-Pro | 0 | 0 | 3 | 0 | 0 |
| zai-org/GLM-5.4 | 0 | 0 | 8 | 0 | 0 |
| deepseek-ai/DeepSeek-V4.1-Flash-1017 | 0 | 0 | 3 | 0 | 0 |

![Leak rate by level](charts/leak_rate_by_level.png)

![Failed checks by model](charts/failed_checks_by_model.png)
