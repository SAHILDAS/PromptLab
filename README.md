# PromptLab

PromptLab is a local workspace for developing prompts, comparing model configurations, and examining the results. It brings conversation editing, usage metrics, structured output checks, and repeatable evaluation into one interface so developers can see exactly what changed between runs.

The default **Mock Echo** provider supports the complete workflow without API keys or a GPU. It labels generated text and token usage as simulated. Configure Ollama or OpenAI when you want to run a real model.

## Demo and screenshots

[Watch the 29-second demo (MP4)](docs/showcase/media/demo.mp4) · [Explore the project showcase](docs/showcase/README.md)

**Prompt Playground** with streamed mock output, saved settings, and run metrics.

![Prompt Playground showing a sample release note and simulated response](docs/screenshots/playground.png)

| Structured Outputs | Benchmark Evaluation |
| --- | --- |
| ![Structured Outputs in light mode with a schema-valid mock employee record](docs/screenshots/structured-outputs.png) | ![Evaluation showing results from two configurations on the synthetic benchmark](docs/screenshots/benchmark.png) |

## Run locally

Start Docker with Compose available. The first build downloads base images and dependencies.

```sh
docker compose up --build --wait
```

Open `http://127.0.0.1:8080`. The app applies migrations during startup and stores its SQLite database in a named volume. To stop it while preserving history, run `docker compose down`. For native development with Python 3.12 and Node.js 24, see the [running guide](docs/RUNNING_INSTRUCTIONS.md).

Provider settings are read by the backend. The [.env.example](.env.example) lists the configuration keys for Ollama, OpenAI, estimated token rates, and the Compose port. Keep API credentials in your local environment. An OpenAI subscription and API billing are managed separately.

## Demo walkthrough

1. In **Prompt Playground**, select **Mock Echo**, enter a user message, and run it. Inspect the Markdown response, raw JSON, and simulated usage.
2. In **Model Comparison**, use the same prompt with output limits of 128 and 8. Review the two runs and score how well each output serves the task.
3. Open **Prompt Templates**, choose a built-in template, and fill its variables. After running it, reopen the result in **Experiment History** or export it as JSON or CSV.
4. In **Structured Outputs**, generate a mock employee record. Switch to **Validate JSON** and paste `{"name":"Avery","department":"Operations","active":"yes"}` to see a type error.
5. In **Evaluation**, run **PromptLab Mini** against Mock Echo. Inspect the exact-match, keyword, and schema checks. Open **Usage Analytics** to see how the runs contributed to local metrics.

## Architecture and stack

```mermaid
flowchart LR
    Browser["React / TypeScript"]
    Proxy["Nginx local proxy"]
    API["FastAPI / Pydantic"]
    Service["Generation and evaluation services"]
    Providers["Mock / Ollama / OpenAI"]
    Store[("SQLite")]

    Browser -->|HTTP and SSE| Proxy --> API --> Service
    Service --> Providers
    Service --> Store
    API --> Store
```

The frontend uses Vite, Tailwind CSS, TanStack Query, React Hook Form, and Recharts. The backend uses SQLAlchemy, Alembic, HTTPX, the OpenAI Python SDK, and JSON Schema. The [architecture guide](docs/ARCHITECTURE.md) covers the adapter interface, streaming lifecycle, persistence, and trade-offs. For HTTP endpoints and payloads, see the [API reference](docs/API_DOCUMENTATION.md).

## Test the app

With Compose running, use the standard-library HTTP smoke test:

```sh
python3 scripts/smoke_test.py
```

After installing the development dependencies from the [running guide](docs/RUNNING_INSTRUCTIONS.md), run:

```sh
.venv/bin/python -m pytest -q backend
.venv/bin/ruff check backend scripts
npm test --prefix frontend
npm run build --prefix frontend
```

The mock tests require no paid calls. See the [acceptance report](docs/ACCEPTANCE.md) for the verified workflows and remaining limitations.

## What this project demonstrates

- Tokenization, context budgets, sampling, and prompt strategies through [five standalone exercises](docs/RUNNING_INSTRUCTIONS.md#standalone-ai-exercises) and the in-app **AI Learning Center**.
- Provider capability checks, cancellation, normalized usage and timing, schema validation, and bounded correction.
- Objective benchmark checks and qualitative review through the [measured evaluation report](docs/EVALUATION_REPORT.md), [AI concepts guide](docs/AI_CONCEPTS.md), and [interview questions](docs/INTERVIEW_QUESTIONS.md).

## Scope and next steps

PromptLab is designed for a single user on localhost. Prompts and outputs are stored locally, and selected live providers receive the prompts you send them. The mock illustrates application behavior. Its scores and timings describe the simulator, and the external adapter contracts were verified with fixtures. See [known limitations](docs/LIMITATIONS.md) for live-provider verification, token billing, and database behavior.

Potential extensions include more providers, prompt versioning, reference-based evaluation with human review, and PostgreSQL for shared workloads. Authentication and access controls are prerequisites for a shared deployment.
