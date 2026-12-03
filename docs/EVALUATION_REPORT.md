# PromptLab Mini benchmark report

## Method

On December 3, 2026, the local evaluation API ran [PromptLab Mini v1](../datasets/promptlab-mini-v1.json) against two configurations of `mock-echo` on Ubuntu 26.04.1 LTS with Python 3.14.4, SQLite, and an AMD Ryzen 5 7430U. The two configurations used the same 20 synthetic cases and differed only in their output-token limit.

The dataset contains four cases each for summarization, classification, extraction, reasoning, and structured outputs. The 12 classification, extraction, and reasoning cases use exact match after trimming. The four summarization cases use case-insensitive keyword inclusion. The four structured cases use JSON Schema validation. The API records generation failures separately from responses that fail a check.

## Measured results

| Mock output limit | Cases passed | Exact match | Keyword inclusion | Schema validity | Failed requests | Mean elapsed generation | Mean simulated total tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| 128 | 8/20 | 0/12 | 4/4 | 4/4 | 0/20 | 0.49 ms | 41.45 |
| 8 | 0/20 | 0/12 | 0/4 | 0/4 | 0/20 | 0.41 ms | 31.40 |

The mock echoes text prompts and produces schema-shaped fixtures for structured cases. At the higher limit, echoing source text preserved the requested keywords, while example JSON satisfied the schema. Neither check measured summarization quality or factual extraction. At the lower limit, simulated truncation removed required keywords and cut off structured output before it parsed.

The timings describe one local simulator run. They include backend queue time, exclude database writes, and provide no live model latency comparison. Token counts are simulated. Ollama and OpenAI were not called. To evaluate real task quality, add reference assertions for structured field values, test held-out cases, and review borderline results manually.

## Follow-up measurements

For a live-provider comparison, use the same held-out prompts, record the exact model versions and settings, and add factual reference checks for the extracted fields. Use multiple runs to distinguish latency and output variance from one-off observations. Report token provenance and price estimates separately from provider invoices.
