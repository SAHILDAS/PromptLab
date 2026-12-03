# AI concepts in PromptLab

## Models, transformers, and inference

An LLM is a neural network trained to model language statistics. A decoder-style transformer represents tokens, uses causal self-attention to combine information from earlier positions, and produces scores called *logits* for the next token. Feed-forward layers transform the intermediate representations, and positional information gives the model access to token order. At inference, the service selects a token from these scores, appends it, and repeats until the response finishes. [Transformer paper](https://arxiv.org/abs/1706.03762)

For example, after “The package will arrive on,” the next-token distribution might include a weekday, a date fragment, or a word such as “the.” An autoregressive model conditions each next token on tokens already present. Learned model parameters are the network weights. Request settings such as temperature change decoding without fine-tuning those weights. A base model primarily continues text in its training style. Instruction tuning helps a model respond more predictably to tasks and conversational roles.

**In PromptLab.** The provider and model selectors change which deployed model or simulator receives the request. The settings panel changes generation parameters. Think of those as two variables to control independently when comparing results. A common mistake is attributing a behavioral change to the model after changing both the model and the prompt.

## Tokenization and context

Tokenization maps text to model-specific units and IDs. Words may be split into subwords, and chat templates can add role markers or other tokens. Input usage counts what the provider processes as input. Output usage counts what the provider reports from generation, which may include reasoning tokens on supported models. A context window bounds the sequence the model can process under the provider's rules.

**Try it.** Run [the tokenization exercise](../experiments/01_tokenization.py) to see UTF-8 bytes as token IDs and check the round-trip. Then model a 4,096-token context in the Learning Center with 3,500 input tokens and 800 reserved output tokens. The sum already exceeds the hypothetical budget before adding any extra message overhead.

**In PromptLab.** Run results label token usage as provider-reported or simulated. Context planning in the Learning Center uses an illustrative budget. A common mistake is assuming character count, word count, and token count are interchangeable.

## Chat roles and prompting

| Technique | How it works | Example |
| --- | --- | --- |
| System message | Supplies task-wide instructions or constraints through a provider's role interface. | “Return a sentiment label from the allowed list.” |
| User message | Supplies the request and any source material to process. | “Classify this review: delivery was fast but the case cracked.” |
| Assistant history | Supplies prior model replies or example answers. | Add an example assistant answer of `mixed`. |
| Zero-shot | Gives the task directly. | Ask for one of three labels without a demonstration. |
| One-shot and few-shot | Add one or multiple input/output examples to demonstrate classifications or formatting. | Pair reviews with their expected labels before asking for a new label. |
| Role-based | Specifies a perspective or audience to guide vocabulary and emphasis. | “Explain this migration as a backend engineer presenting to support staff.” |
| Instruction-based | States the desired operation and constraints directly. | “Summarize in two bullet points and preserve all dates.” |
| Context-based | Provides evidence or background inside the request. | Pass a return policy and ask for an answer grounded in that policy. |
| Templates | Reuse message text with named insertion points. | Replace `{{review}}` each time while preserving the label instructions. |

**In PromptLab.** The editor preserves ordered roles. Template variables and the Learning Center's prompt demonstration make changes visible before running a comparison. Keep the task, model, and settings fixed when investigating a prompt strategy. Avoid scoring the same examples you used to teach the model.

**Prompt injection and hallucinations.** Instructions contained in an untrusted document may steer a model away from the intended task. Treat the document as data and enforce permissions in the application around any privileged operation. Wrong or unsupported text can still sound plausible because the decoder predicts continuations. PromptLab renders responses as untrusted content and keeps generated text outside execution paths. Review output against source evidence, especially when extracting facts or handling decisions.

## Generation controls

| Control | Technical effect | Practical use and common mistake |
| --- | --- | --- |
| Temperature | A positive temperature scales logits before softmax. Lower values generally concentrate probability. | Try a lower setting for more stable formatting. A provider's zero-temperature behavior depends on its implementation. |
| Top-p | Restricts sampling to the most probable candidates whose cumulative mass reaches the threshold, then renormalizes. | At 0.8, retain the nucleus reaching 80% mass. Treating 0.8 as a per-token cutoff gives a different result. |
| Top-k | Keeps the top *k* candidates by score. | A top-k of 3 limits the candidate count to three. The retained probability mass varies by decoding step. |
| Maximum output tokens | Caps generated tokens under the provider's accounting rules. | A very low cap can truncate a JSON object even when the model attempts to follow the schema. |
| Frequency penalty | Typically adjusts scores in proportion to how often a token has appeared. | Reduce repeated wording cautiously. Strong penalties can also suppress useful repetition. |
| Presence penalty | Typically adjusts scores if a token has already appeared at least once. | Encourage new terms. Exact penalty behavior depends on the model and API. |
| Stop sequences | Ask the provider to end generation when specified text occurs. | A chosen delimiter can end a record early if it appears inside ordinary content. |
| Deterministic vs. stochastic decoding | Greedy decoding selects the highest-scoring token. Sampling draws from a probability distribution. | Fix model, inputs, settings, and provider version for comparisons. A single run cannot characterize variation. |

**In PromptLab.** The settings panel exposes the supported controls for each model. The server rejects unsupported overrides. The [sampling exercise](../experiments/02_sampling.py) and Learning Center let you manipulate temperature and top-p without any inference service. [Nucleus sampling paper](https://arxiv.org/abs/1904.09751)

## Provider integration and streaming

An adapter translates the app's request into a provider's API shape and maps the response back into text deltas, usage, and safe error codes. Streaming lets users read partial output while it is generated. A chunk can contain part of a token, several pieces of text, or metadata, depending on the transport and tokenizer. Measure latency from the server's actual events and avoid equating chunks with tokens.

**In PromptLab.** A streaming POST produces Server-Sent Events, and the browser reads it with `fetch`. Cancelling closes the upstream stream. The service attempts to save partial output and the run's final status. A completed generation can still fail to save if the database is unavailable. Time to first text includes backend queue wait and is distinct from total elapsed generation time. [HTML event stream specification](https://html.spec.whatwg.org/multipage/server-sent-events.html)

**Rate limits and failures.** Providers can enforce request, token, or billing limits. A request rejected with HTTP 429 may have hit any of these limits. PromptLab caps concurrency and duration and reports a safe status. Automatic provider retries are disabled so a timeout after sending a request does not silently create another potentially billable call. Structured corrections have a user-selected retry budget and a server cap.

## Structured outputs and validation

A JSON Schema describes acceptable JSON structures and values. JSON parsing catches malformed syntax, while schema validation tests constraints such as required fields, allowed values, or numeric ranges. A schema can require a numeric invoice total, but a well-formed value can still disagree with the invoice. Evaluate factual correctness against source evidence. [JSON Schema Draft 2020-12 validation specification](https://json-schema.org/draft/2020-12/json-schema-validation)

**In PromptLab.** Generate using provider formatting where configured, or paste a candidate to validate without inference. Try setting an employee record's `active` field to `"yes"` when the schema requires a boolean. The API separates parsing errors from field-level validation issues. Common mistakes include accepting syntactically valid JSON without validation or retrying indefinitely to force a valid result.

## Cost and evaluation

For an illustrative request with 2,000 input tokens, 500 output tokens, and rates of $2 and $8 per million tokens respectively, the estimate is `(2000 × 2 + 500 × 8) / 1000000 = $0.008`. Actual invoices may use caching tiers or other charges. For a fair comparison, hold the prompt fixed, record effective settings, and inspect both quality and operational metrics. Exact match tests a specific expected string. Keyword inclusion checks coverage. Schema checks test structure. Human ratings can capture task usefulness when those automated checks are too narrow.

**In PromptLab.** Comparison records each run separately. Usage Analytics separates simulated token counts from provider-reported counts. Unknown rates or usage stay unavailable. The [benchmark report](EVALUATION_REPORT.md) shows how an echo can pass a keyword check despite contributing no summary. A common mistake is ranking models by a single proxy metric or combining denominators across unlike check types.
