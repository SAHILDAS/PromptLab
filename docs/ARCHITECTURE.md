# Architecture

The API validates the conversation and generation settings with Pydantic. The experiment service looks up the selected model through the provider registry, checks its supported settings, merges defaults with overrides, and invokes the adapter. The adapter returns normalized text and usage. The service times the call, records the outcome, then saves the experiment, ordered messages, and run in one database transaction.

A registry keeps provider discovery and selection independent of the HTTP API. Adapters own provider-specific response translation. The repository handles SQLAlchemy queries and persistence. The app factory accepts configuration and a registry, allowing tests to use migrated temporary databases and injected providers.

The mock adapter echoes the final user message with a simulated response prefix. Its whitespace-based usage values are labeled simulated. The mock supports a response length limit, while settings such as temperature are rejected because echo generation has no sampling distribution.

A generation attempt stores the selected provider, model, and effective parameters as they were at execution time. A provider failure is saved with a safe error message, so history captures the attempt. A database failure returns a generic service error. Secrets and provider-specific transport details stay outside the stored experiment model.

```mermaid
erDiagram
    EXPERIMENTS ||--|{ EXPERIMENT_MESSAGES : contains
    EXPERIMENTS ||--|{ EXPERIMENT_RUNS : records
    EXPERIMENTS {
        string id PK
        string name
        datetime created_at
    }
    EXPERIMENT_MESSAGES {
        int id PK
        string experiment_id FK
        int position
        string role
        text content
    }
    EXPERIMENT_RUNS {
        int id PK
        string experiment_id FK
        string provider
        string model
        json parameters
        string status
        text response
        int input_tokens
        int output_tokens
        string usage_source
        float duration_ms
        float first_text_ms
        decimal estimated_cost_usd
        string cost_source
        string error_code
        string error
        int rating
        text notes
    }
    PROMPT_TEMPLATES {
        int id PK
        string name
        string category
        text system_prompt
        text user_prompt
        boolean builtin
    }
    EVALUATION_RECORDS {
        string id PK
        string dataset_id
        datetime created_at
        json result
    }
```

Evaluations store a snapshot of each case's output and metrics, with experiment IDs embedded in the snapshot instead of relational foreign keys. This preserves benchmark evidence even after an individual experiment is deleted. Templates use an independent table because loading a template copies messages into the editor.

## Provider and streaming lifecycle

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI
    participant P as Provider adapter
    participant D as SQLite
    B->>A: POST conversation and settings
    A->>A: Validate roles, model, and overrides
    A->>P: Start generation
    loop Provider text deltas
        P-->>A: Normalized text
        A-->>B: SSE delta
    end
    P-->>A: Final usage or failure
    A->>D: Save experiment, messages, and run
    A-->>B: SSE done with saved result
```

Both generation endpoints consume a shared async event stream. Adapters yield text deltas and final usage. Ollama uses an HTTPX stream of newline-delimited JSON, and OpenAI uses the official Python SDK's Chat Completions stream. Only configured model IDs appear in discovery. OpenAI exposes the completion token limit for configured models, while Ollama exposes its configured sampling controls.

The streaming endpoint forwards text as SSE deltas. A separate ASGI disconnect listener permits cancellation while the adapter is waiting for its first upstream chunk. The service holds a generation slot until it closes the upstream stream, then saves the outcome and optional partial text. The terminal event includes the persisted experiment and normalized metrics. The regular generation endpoint collects the same stream and returns the saved experiment as JSON.

Generation uses a 90-second deadline and up to four concurrent requests per process. Provider transport operations have a 30-second timeout. The adapters classify common errors and use no automatic generation retries, so an ambiguous failure does not trigger an extra potentially billable request. Model-reported usage is kept separate from mock usage. Cost uses configurable rates, and the additive migration leaves timing and cost unknown for earlier rows.

## Workspace and comparison

React owns the conversation draft and active configuration. TanStack Query caches provider capabilities, templates, history, and analytics. The playground uses a streaming POST and aborts it through the browser's AbortController. Rendered responses suppress raw HTML and embedded images. The UI uses a same-origin development proxy for the API.

Comparison validates both configurations before dispatch and reuses the generation service to run them concurrently. Each result saves as an independent experiment, so a returned provider failure remains inspectable alongside a successful result. Reviews update the individual run. The analytics endpoint keeps simulated token counts in a separate bucket from provider-reported counts.

The third migration adds a template library and nullable review fields. Built-in templates are seeded by the migration; users duplicate one to customize it. Template variables are substituted as literal text in the browser when a template is loaded into the playground.

## Structured output and evaluation

The structured output endpoint validates a Draft 2020-12 schema before sending anything to a model. Schema references resolve within the submitted document and the validator performs no network retrieval. The generation service can pass a schema to capable adapters. Ollama uses its schema format option. Configured OpenAI models can opt into JSON object mode. The schema is also included in the prompt for grounding and prompt-only fallback. Local validation reports JSON parsing errors and path-level constraint violations regardless of provider format.

Correction is bounded by the request and the server limit, and happens only after a successful generation returns invalid JSON or fails schema validation. Every attempt uses the normal experiment pipeline. Transport failures stop the sequence without another generation.

The benchmark loads a versioned synthetic dataset and runs one or two configurations through the same pipeline. Each case is stored as an experiment and benchmark results separately snapshot the response, checks, and measured metrics. The API accepts one benchmark at a time per process. Cases execute in order within each configuration. Manual judgments attach to the original experiment run and remain separate from automated check scores.

## Local deployment and test boundaries

Docker Compose runs the FastAPI service and an unprivileged Nginx frontend. The backend applies Alembic migrations, persists SQLite in a named volume, and listens on the private container network. The frontend publishes port 8080 on IPv4 loopback by default and proxies API requests on the same origin. Proxy response buffering is disabled so event-stream deltas can reach the browser as they arrive.

Both containers run as non-root with read-only root filesystems. Temporary state uses tmpfs, and the backend volume is writable. The API accepts loopback hosts and checks browser origins before state-changing requests. Nginx adds content and framing headers. The application remains a local single-user tool. A network deployment would require authentication and transport security.

CI tests the app components independently, then starts the same Compose topology and exercises generation, comparison, template substitution, structured validation, saved evaluations, and analytics through the public-facing local proxy. The restart check demonstrates that a generated experiment survives a backend container restart. Mock usage and latency in this check validate application plumbing.

## Architectural trade-offs

| Decision | Benefit | Boundary |
| --- | --- | --- |
| Modular monolith | Provider, persistence, and evaluation logic share one codebase and deployment. | Background jobs and workload isolation require new runtime components. |
| SQLite with Alembic | Development starts with one local file and versioned migrations. | Shared write-heavy usage would warrant a server database and a different operational model. |
| SSE over a streaming POST | Fits one request followed by incremental, one-way output and browser cancellation. | A disconnected generation is not automatically resumed. |
| Per-configuration experiment records | Partial provider failures remain inspectable, and each result retains its own metrics and review. | Playground comparisons are not persisted as named groups. The evaluation runner does store a group snapshot. |
| Local schema validation | Provides a consistent contract across provider-native and prompt-based output. | Passing validation establishes syntax and field constraints. Grounding still needs separate checks. |
| Deterministic mock adapter | Covers the full integration path offline and makes regressions reproducible. | Simulator timing, token counts, and quality cannot stand in for a real model. |
