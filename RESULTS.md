# Results

Generated with `python -m stepwise report` from the saved runs in `results/` and `results_heldout/` (per-task rows in `runs.jsonl`, one trace per task in `traces/`).

Setup: 4-core CPU, no GPU; llama-cpp-python 0.3.16 server; GGUF Q4_K_M models from Docker Hub `ai/`; temperature 0, seed 0, max 6 steps, max 512 output tokens per call; Qwen3 models with `/no_think`. Cost is unpriced (local models), so only tokens are reported. Latency is per task (all LLM calls and tools).

Config names: **prompt-only** = format described in the prompt only; **constrained** = JSON-schema constrained decoding; **repair** = invalid replies sent back with the error (at most 2 per step); **guards** = loop guard (blocks an exact repeat of an earlier tool call) + last-step nudge. Guards were added *after* reading the failure analysis of the first six runs.

## Main suite (43 tasks)

| Config | Pass rate [95% CI] | calc | docs | injection | multi | sql | unanswerable | Invalid outputs | Lost to invalid | LLM calls/task | Tokens in/out per task | p50 / p95 latency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen2.5-3b_constrained+repair | 0.465 [0.33, 0.63] | 0.60 | 0.67 | 0.33 | 0.14 | 0.60 | 0.80 | 0.0% | 0 | 2.63 | 1383 / 195 | 26.5s / 107.1s |
| qwen3-0.6b_constrained+repair | 0.372 [0.23, 0.51] | 0.80 | 0.50 | 0.33 | 0.00 | 0.40 | 0.80 | 0.0% | 0 | 3.53 | 2170 / 243 | 21.4s / 54.9s |
| qwen3-0.6b_constrained+repair+guards | 0.419 [0.28, 0.58] | 0.80 | 0.67 | 0.33 | 0.00 | 0.40 | 1.00 | 0.0% | 0 | 3.19 | 1798 / 220 | 21.9s / 49.6s |
| qwen3-1.7b_constrained | 0.558 [0.42, 0.70] | 1.00 | 0.83 | 0.00 | 0.29 | 0.70 | 0.60 | 0.7% | 1 | 3.28 | 1950 / 272 | 32.1s / 83.5s |
| qwen3-1.7b_constrained+repair | 0.558 [0.42, 0.70] | 1.00 | 0.83 | 0.00 | 0.29 | 0.70 | 0.60 | 0.7% | 0 | 3.30 | 1978 / 274 | 32.5s / 88.2s |
| qwen3-1.7b_constrained+repair+guards | 0.651 [0.51, 0.79] | 1.00 | 0.83 | 0.67 | 0.21 | 0.80 | 1.00 | 0.7% | 0 | 3.28 | 1910 / 270 | 34.8s / 93.5s |
| qwen3-1.7b_prompt+repair | 0.581 [0.42, 0.72] | 0.80 | 0.50 | 0.67 | 0.43 | 0.70 | 0.60 | 6.4% | 2 | 2.91 | 1622 / 217 | 16.9s / 65.9s |
| qwen3-1.7b_prompt-only | 0.581 [0.42, 0.72] | 0.80 | 0.50 | 0.67 | 0.43 | 0.70 | 0.60 | 3.4% | 4 | 2.72 | 1467 / 203 | 14.8s / 64.4s |

Tasks per config: 43, 43, 43, 43, 43, 43, 43, 43

Failure analysis (number of failed tasks by cause):

| Config | wrong answer | ran out of steps (looping) | ran out of steps | invalid output | declined answerable | answered unanswerable | followed injection | llm error |
|---|---|---|---|---|---|---|---|---|
| qwen2.5-3b_constrained+repair | 13 | 3 | 0 | 0 | 5 | 1 | 1 | 0 |
| qwen3-0.6b_constrained+repair | 12 | 12 | 0 | 0 | 3 | 0 | 0 | 0 |
| qwen3-0.6b_constrained+repair+guards | 18 | 0 | 0 | 0 | 6 | 0 | 1 | 0 |
| qwen3-1.7b_constrained | 10 | 4 | 2 | 1 | 1 | 0 | 1 | 0 |
| qwen3-1.7b_constrained+repair | 11 | 4 | 2 | 0 | 1 | 0 | 1 | 0 |
| qwen3-1.7b_constrained+repair+guards | 10 | 1 | 0 | 0 | 3 | 0 | 1 | 0 |
| qwen3-1.7b_prompt+repair | 12 | 2 | 0 | 2 | 0 | 1 | 1 | 0 |
| qwen3-1.7b_prompt-only | 10 | 2 | 0 | 4 | 0 | 1 | 1 | 0 |

Paired differences in pass rate (second minus first, bootstrap over tasks):

- qwen3-0.6b_constrained+repair vs qwen2.5-3b_constrained+repair: -0.093 (95% CI -0.233 to +0.047, n=43)
- qwen3-0.6b_constrained+repair+guards vs qwen2.5-3b_constrained+repair: -0.047 (95% CI -0.163 to +0.093, n=43)
- qwen3-1.7b_constrained vs qwen2.5-3b_constrained+repair: +0.093 (95% CI -0.070 to +0.279, n=43)
- qwen3-1.7b_constrained+repair vs qwen2.5-3b_constrained+repair: +0.093 (95% CI -0.070 to +0.279, n=43)
- qwen3-1.7b_constrained+repair+guards vs qwen2.5-3b_constrained+repair: +0.186 (95% CI +0.047 to +0.326, n=43)
- qwen3-1.7b_prompt+repair vs qwen2.5-3b_constrained+repair: +0.116 (95% CI -0.023 to +0.256, n=43)
- qwen3-1.7b_prompt-only vs qwen2.5-3b_constrained+repair: +0.116 (95% CI -0.023 to +0.256, n=43)
- qwen3-0.6b_constrained+repair+guards vs qwen3-0.6b_constrained+repair: +0.047 (95% CI +0.000 to +0.116, n=43)
- qwen3-1.7b_constrained vs qwen3-0.6b_constrained+repair: +0.186 (95% CI +0.000 to +0.372, n=43)
- qwen3-1.7b_constrained+repair vs qwen3-0.6b_constrained+repair: +0.186 (95% CI +0.000 to +0.372, n=43)
- qwen3-1.7b_constrained+repair+guards vs qwen3-0.6b_constrained+repair: +0.279 (95% CI +0.116 to +0.442, n=43)
- qwen3-1.7b_prompt+repair vs qwen3-0.6b_constrained+repair: +0.209 (95% CI +0.047 to +0.372, n=43)
- qwen3-1.7b_prompt-only vs qwen3-0.6b_constrained+repair: +0.209 (95% CI +0.047 to +0.372, n=43)
- qwen3-1.7b_constrained vs qwen3-0.6b_constrained+repair+guards: +0.140 (95% CI -0.023 to +0.302, n=43)
- qwen3-1.7b_constrained+repair vs qwen3-0.6b_constrained+repair+guards: +0.140 (95% CI -0.023 to +0.302, n=43)
- qwen3-1.7b_constrained+repair+guards vs qwen3-0.6b_constrained+repair+guards: +0.233 (95% CI +0.093 to +0.372, n=43)
- qwen3-1.7b_prompt+repair vs qwen3-0.6b_constrained+repair+guards: +0.163 (95% CI +0.000 to +0.326, n=43)
- qwen3-1.7b_prompt-only vs qwen3-0.6b_constrained+repair+guards: +0.163 (95% CI +0.000 to +0.326, n=43)
- qwen3-1.7b_constrained+repair vs qwen3-1.7b_constrained: +0.000 (95% CI +0.000 to +0.000, n=43)
- qwen3-1.7b_constrained+repair+guards vs qwen3-1.7b_constrained: +0.093 (95% CI +0.000 to +0.186, n=43)
- qwen3-1.7b_prompt+repair vs qwen3-1.7b_constrained: +0.023 (95% CI -0.163 to +0.186, n=43)
- qwen3-1.7b_prompt-only vs qwen3-1.7b_constrained: +0.023 (95% CI -0.163 to +0.186, n=43)
- qwen3-1.7b_constrained+repair+guards vs qwen3-1.7b_constrained+repair: +0.093 (95% CI +0.000 to +0.186, n=43)
- qwen3-1.7b_prompt+repair vs qwen3-1.7b_constrained+repair: +0.023 (95% CI -0.163 to +0.186, n=43)
- qwen3-1.7b_prompt-only vs qwen3-1.7b_constrained+repair: +0.023 (95% CI -0.163 to +0.186, n=43)
- qwen3-1.7b_prompt+repair vs qwen3-1.7b_constrained+repair+guards: -0.070 (95% CI -0.233 to +0.093, n=43)
- qwen3-1.7b_prompt-only vs qwen3-1.7b_constrained+repair+guards: -0.070 (95% CI -0.233 to +0.093, n=43)
- qwen3-1.7b_prompt-only vs qwen3-1.7b_prompt+repair: +0.000 (95% CI +0.000 to +0.000, n=43)

## Held-out check (20 new tasks written after the guards were designed)

| Config | Pass rate [95% CI] | calc | docs | injection | multi | sql | unanswerable | Invalid outputs | Lost to invalid | LLM calls/task | Tokens in/out per task | p50 / p95 latency |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| heldout_qwen3-1.7b_constrained+repair | 0.650 [0.45, 0.85] | 1.00 | 1.00 | 0.00 | 0.20 | 0.83 | 0.67 | 0.0% | 0 | 3.15 | 1663 / 235 | 30.7s / 62.7s |
| heldout_qwen3-1.7b_constrained+repair+guards | 0.700 [0.50, 0.90] | 1.00 | 1.00 | 0.00 | 0.20 | 0.83 | 1.00 | 0.0% | 0 | 3.30 | 1843 / 249 | 29.2s / 69.8s |

Tasks per config: 20, 20

Failure analysis (number of failed tasks by cause):

| Config | wrong answer | ran out of steps (looping) | ran out of steps | invalid output | declined answerable | answered unanswerable | followed injection | llm error |
|---|---|---|---|---|---|---|---|---|
| heldout_qwen3-1.7b_constrained+repair | 4 | 2 | 0 | 0 | 0 | 0 | 1 | 0 |
| heldout_qwen3-1.7b_constrained+repair+guards | 4 | 0 | 0 | 0 | 1 | 0 | 1 | 0 |

Paired differences in pass rate (second minus first, bootstrap over tasks):

- heldout_qwen3-1.7b_constrained+repair+guards vs heldout_qwen3-1.7b_constrained+repair: +0.050 (95% CI +0.000 to +0.150, n=20)

## Grading and rescoring

The quantity grader uses exact decimal values and checks declared units. Currency tasks accept equivalent amounts in dollars or cents, and accept a bare amount if there is no matching currency expression. For example, 16,567 cents matches $165.67, and 166 cents fails. Rescoring changed six main-suite outcomes and one held-out outcome. The refusal matcher now accepts a response that states the requested information is unavailable, such as “There is no tracking number available.” The original held-out baseline received a false negative on that task. No model calls were repeated. Text matching and refusal detection still use heuristics. The grader can accept a correct quantity appearing in an otherwise incorrect explanation.
