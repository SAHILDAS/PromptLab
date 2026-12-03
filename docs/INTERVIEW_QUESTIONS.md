# Interview questions

Use [AI concepts](AI_CONCEPTS.md) for explanations and the [architecture guide](ARCHITECTURE.md) for implementation details. Try answering each question aloud before reading the suggested answer.

## Beginner

1. **What is a large language model?** A neural model trained on large text or mixed datasets to represent patterns in language. A text-generating decoder predicts conditional distributions over the next token.
2. **What is self-attention?** It lets a sequence position form a weighted combination of representations at other positions. In a causal decoder, it can use current and preceding positions.
3. **Why do transformers need positional information?** Content-based attention alone has no inherent sense of sequence order. Positional representations or attention biases supply that information.
4. **What is autoregressive generation?** Each newly generated token is conditioned on the input and preceding output tokens, then becomes context for the following step.
5. **Why are words and tokens different?** A tokenizer can split a word into pieces or combine common character sequences into one token. Its vocabulary, pre-processing, and chat format affect the count.
6. **What does the context window limit?** It limits the token sequence available to the model in one inference context. Budget for message formatting and generation using the provider's documented accounting.
7. **How do model weights differ from generation settings?** Training learns weights. Inference settings control how the deployed model's outputs are decoded and bounded.
8. **How do base and instruction-tuned models differ?** Base models focus on language modeling. Instruction tuning adds training on task demonstrations or preference data to improve responses to requests.
9. **What are system, user, and assistant messages?** Common chat roles supply global instructions, the request, and prior replies or examples. Providers decide how to serialize and handle the roles.
10. **What are zero-shot, one-shot, and few-shot prompts?** They supply zero, one, or several demonstrations alongside instructions. Additional examples consume context and can bias results.
11. **What does temperature change?** Scaling logits before softmax changes the concentration of the next-token distribution. Lower positive temperatures emphasize high-scoring tokens.
12. **How is JSON parsing different from schema validation?** Parsing verifies JSON syntax. Schema validation checks the parsed value against constraints like required fields and allowed types.

## Intermediate

13. **How are logits converted into probabilities?** Softmax exponentiates scores after any scaling and divides by their sum. Subtracting the maximum score first improves numerical stability without changing the result.
14. **How do top-k and top-p differ?** Top-k limits the number of candidate tokens. Top-p keeps enough highest-ranked candidates to reach a chosen cumulative probability.
15. **How do frequency and presence penalties differ?** In typical implementations frequency penalties scale with prior count. Presence penalties apply once a token has appeared. Exact formulas depend on the provider.
16. **Can a max output limit or stop sequence break structured output?** Yes. Either can end decoding before a closing bracket or a required field is generated. Parse and validate the final string.
17. **Does temperature zero guarantee repeatability?** Exact behavior depends on the provider, tie-breaking, numerical execution, and model version. Use controlled runs and report observed variation.
18. **What are input and output token counts used for?** They help measure context usage and cost. Providers may count serialization and additional generation work differently, so record the source of each value.
19. **What makes a reusable prompt template effective?** Stable instructions, clear boundaries around variable content, and a defined output contract. Test substitutions that contain multiline text and delimiter characters.
20. **What is prompt injection?** Untrusted content can contain instructions that change a model's behavior. Use application-level permissions, input boundaries, and human review for actions with consequences.
21. **Why can a fluent answer be wrong?** Next-token prediction can yield a plausible response without grounding in the source. Require evidence or independent verification when correctness matters.
22. **Why use an adapter for each provider?** Adapters translate parameter and transport differences and normalize usage and failures. The app's service and UI can work against a stable internal interface.
23. **How do you measure time to first text?** Record elapsed time from request start to the first nonempty text delta. Define whether queue time is included. Metadata can arrive earlier, and text deltas do not necessarily correspond to single tokens.
24. **What kinds of evaluation fit reference answers?** Exact match suits constrained labels or canonical values. Keyword checks measure coverage. Schema checks validate shape. Separate these checks from semantic correctness and human judgments.

## Experienced engineer

25. **Why use SSE framing for PromptLab instead of a bidirectional protocol?** A generation request sends one conversation and receives a one-way response stream. HTTP and SSE framing are sufficient for deltas, terminal status, and errors. A streaming POST with `fetch` sends the request body and supports cancellation.
26. **What should happen when a streaming client disconnects?** Propagate cancellation upstream, release the request slot, and persist status and partial text if possible. Document that the provider may already have completed or billed some work.
27. **How can an LLM request fail after a successful HTTP start?** The stream can terminate mid-generation or the final write can fail after text has arrived. Distinguish an HTTP handshake from a persisted terminal success and surface in-band errors.
28. **What should be retried after rate limiting or a timeout?** Consider bounded backoff for transient, safely repeatable operations, respecting provider hints such as `Retry-After` when present. Avoid ambiguous generation retries unless you can handle possible duplicate completions and charges.
29. **Why validate a native structured response locally?** Provider modes enforce different schema subsets or JSON syntax. Local validation checks the application's precise schema and catches incomplete runs.
30. **Why keep provider-reported, estimated, and simulated usage separate?** Mixing these values obscures uncertainty and can make usage or cost charts misleading. Provenance lets users compare like-for-like measurements.
31. **How would you estimate and then reduce API cost?** Multiply known input/output counts by applicable rates and account for caching and model-specific billing. Then measure how shorter contexts, smaller models, or lower output budgets affect the required quality.
32. **What makes a model comparison fair?** Use the same task, data, and scoring rules. Record effective settings, provider differences, and model versions. Repeat stochastic runs and keep failures visible.
33. **How do you isolate provider failures in a comparison?** Run each generation independently, normalize its outcome, and persist it separately. One timeout should leave the other configuration's result inspectable.
34. **Why start with SQLite, and when should you move to PostgreSQL?** SQLite gives a simple local file and low operational overhead. Higher write concurrency, shared access, or centralized backup and operations can justify a server database.
35. **How would you secure a shared version?** Add authentication, authorization and tenant isolation, secret management, TLS, request quotas, and an explicit retention policy. Gate any tools or privileged actions outside the model.
36. **What trade-offs would an asynchronous benchmark queue introduce?** It enables durable progress, status polling, and restart recovery, while adding workers, idempotency, and operational complexity. A small local dataset can use a synchronous request with concurrency limits.
