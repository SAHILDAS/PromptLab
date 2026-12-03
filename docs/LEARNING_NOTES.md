# Phase 1 learning notes

Observed on Ubuntu with Python 3.14.4 and Pydantic 2.14.4.

| Exercise | Observed result | Interpretation |
|---|---|---|
| Byte tokenization | English, Spanish, Mandarin Chinese, and Bengali samples produced 13, 12, 18, and 38 byte tokens. All inputs decoded back to their original values. | A token count depends on representation. These counts reflect the chosen examples and UTF-8 byte vocabulary. |
| Sampling | The top token received 861 of 1,000 seeded draws at temperature 0.5 and 438 at 2.0. At temperature 1.0 and top-p 0.8, only two of four candidates remained. | Higher temperature flattened this distribution. Top-p applied a cumulative cutoff before renormalizing. |
| Raw API | The fixture reported 19 input and 8 output tokens. A local request with Ollama unavailable exited with a clear connection error. | The default counts are simulated. Live inference awaits a running server and an installed model. |
| Prompt strategies | The zero-shot fixture failed exact match and the other three passed. | The replies were written to illustrate scoring. Comparing real strategies requires a live model and held-out cases. |
| Structured output | Missing confidence and a string confidence failed validation. The third reply passed after two corrections. | Keep parse and validation failures visible and cap the correction budget. |

A follow-up experiment can compare multilingual counts with the tokenizer for an actual supported model. Pair prompt strategy runs with the same model and settings, and check whether changes in benchmark scores warrant a closer manual review.

## Phase 4 comparison and metrics

Hold the conversation fixed when comparing configurations. Change one generation setting at a time if you want to understand its effect. In the mock provider, different output limits illustrate truncation and its effect on reported usage. The results describe the simulator's behavior.

A short response can be useful, incomplete, or both. Use manual ratings and notes to record whether a response followed the instructions, preserved facts, and produced the requested format. Time to first text describes how quickly a streaming run becomes visible. Total duration describes the time until completion. The analytics view retains simulated token counts separately from provider-reported counts.

## Phase 5 validation and evaluation

JSON parsing establishes syntactic validity. Schema validation can check field presence, types, and constraints such as allowed values. A structurally valid object can still contain the wrong information for the task, so benchmarks should test semantic requirements separately when an objective reference is available.

The benchmark uses exact equality after trimming for label, extraction, and reasoning tasks. Keyword checks are useful for coverage and can pass when a response merely echoes its prompt. The schema checks measure shape and constraints. See the [evaluation report](EVALUATION_REPORT.md) for the measured mock results and their limits.
