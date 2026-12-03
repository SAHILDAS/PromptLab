# Running the backend

Run the following commands from the repository root using uv and a compatible Python interpreter.

```sh
uv venv --python python3 .venv
uv pip install --python .venv/bin/python -c backend/constraints.txt -r backend/requirements-dev.txt
.venv/bin/alembic -c backend/alembic.ini upgrade head
.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

The default SQLite database is `promptlab.db` in the current working directory. Set `PROMPTLAB_DATABASE_URL` before running both Alembic and Uvicorn to use a different database. The example environment file lists the supported variables. Export overrides in your shell before startup. The default provider needs no credentials.

Open `http://127.0.0.1:8000/docs` for Swagger UI. From another shell, try:

```sh
curl http://127.0.0.1:8000/api/v1/health
curl http://127.0.0.1:8000/api/v1/providers/mock/models
curl -X POST http://127.0.0.1:8000/api/v1/generate \
  -H 'Content-Type: application/json' \
  -d '{"name":"First run","messages":[{"role":"user","content":"Hello PromptLab"}]}'
curl http://127.0.0.1:8000/api/v1/experiments
```

Use the returned experiment ID with `GET /api/v1/experiments/{id}` to reopen it. History accepts `limit` and `offset`. The generation endpoint returns a persisted experiment with HTTP 201, and its run status indicates whether generation succeeded or failed.

If health returns HTTP 503, verify that the database is writable and that the migration ran using the same working directory and database URL as Uvicorn.

## Tests and lint

```sh
.venv/bin/python -m pytest -q backend
.venv/bin/ruff check backend scripts
.venv/bin/ruff format --check backend scripts
```

## Optional provider setup

For Ollama, start your existing local service and set `PROMPTLAB_OLLAMA_MODELS` to a comma-separated list of model IDs already installed in Ollama. You can inspect the local list with `ollama list`. Restart the backend after changing settings. Its default Ollama URL is `http://127.0.0.1:11434`.

For OpenAI, set `PROMPTLAB_OPENAI_MODEL` to a Chat Completions-compatible model ID you have access to, and set `OPENAI_API_KEY` in the backend environment. An OpenAI request may incur charges. Discovery shows the configured models without contacting either service.

Set `PROMPTLAB_PRICING_JSON` to a JSON object keyed by `provider/model` to enable USD estimates for external runs. Each entry takes `input_per_million` and `output_per_million`, using your applicable rates. For example, the following shows the schema with illustrative rates:

```json
{"openai/example-model":{"input_per_million":"0.40","output_per_million":"1.60"}}
```

Estimates use total input and output at the configured rates. This approximation does not account for billing details such as cached-input discounts. Missing usage or rates yields a null estimate. A zero estimate marked `local` describes external API fees and excludes local hardware and electricity. A zero marked `simulated` is for the mock.

## Streaming

After applying the latest Alembic migration, send the same request body to the streaming endpoint:

```sh
curl -N -X POST http://127.0.0.1:8000/api/v1/generate/stream \
  -H 'Content-Type: application/json' \
  -d '{"provider":"mock","model":"mock-echo","messages":[{"role":"user","content":"Hello PromptLab"}]}'
```

The API emits SSE `delta` events, an `error` event for a failed run, and a `done` event with the saved experiment. If persistence fails, the stream emits a database error and has no saved experiment ID. A client can cancel by closing the connection. The server closes its upstream stream and records the cancellation and any partial text it has received. Upstream work or billing may already have occurred.

The `first_text_ms` field records time to first non-empty provider text observed by the backend, including queue time. It is null for mock runs and runs that produce no text. Use `duration_ms` for elapsed backend generation time, including queue time and excluding database writes.

## Frontend workspace

With the migrated backend running, open a second terminal at the repository root. Activate Node.js 24 if needed, then run:

```sh
npm ci --prefix frontend
npm run dev --prefix frontend
```

Open `http://127.0.0.1:5173`. Vite proxies API requests to `http://127.0.0.1:8000` by default. Set `PROMPTLAB_API_URL` before starting Vite to use a different backend during development. The frontend reads no provider credentials.

In **Prompt Playground**, keep the default mock provider, enter a user message, and run it. Switch to **Experiment History** to reopen or export the result. **Model Comparison** can compare two sets of mock parameters even if no live model is configured. **Prompt Templates** supplies eleven built-in templates. Duplicate one to edit its instructions and variables.

```sh
npm test --prefix frontend
npm run build --prefix frontend
```

The build produces `frontend/dist`. A future production host must serve the static assets and route `/api/v1` to the backend, or supply `VITE_API_BASE_URL` at build time with a matching backend CORS origin.

## Structured outputs, evaluation, and learning

Apply the latest migration before opening the new pages. The backend loads the versioned benchmark from the repository's `datasets/` directory. Keep that directory alongside `backend/` if moving the application.

- **Structured Outputs** offers five editable schemas and a custom-schema option. Generate JSON with a configured model or paste a candidate to validate it without inference. Each generation attempt appears in experiment history. Correction retries default to zero in the UI and cannot exceed `PROMPTLAB_STRUCTURED_RETRY_LIMIT`, which defaults to two and accepts zero through three.
- **Evaluation** runs the 20-case synthetic dataset against one or two configurations. Select a saved run to see each original prompt, response, and check, and expand a case to record a manual quality rating. A benchmark can make 20 requests per configuration. OpenAI use requires explicit confirmation.
- **AI Learning Center** includes interactive demonstrations and calls the same backend validator for the structured JSON exercise.

Ollama receives the schema in its native format option. If an installed model or server rejects that option, turn off **Use provider format when available** and retry manually. To opt a compatible OpenAI model into native JSON object mode, set `PROMPTLAB_OPENAI_JSON_MODE=true` and restart the backend. The server still validates JSON against the full local schema. The mock creates deterministic example values from common schema constraints and demonstrates validation without extracting facts from the input.

## Docker Compose

From the repository root, with the Docker daemon running:

```sh
docker compose up --build --wait
```

Open `http://127.0.0.1:8080` for the app. The frontend proxies `/api/v1` on the same origin, and the backend applies migrations before starting. Set `PROMPTLAB_PORT` if port 8080 is already in use:

```sh
PROMPTLAB_PORT=8081 docker compose up --build --wait
```

The named volume `promptlab-data` stores a separate container-managed SQLite database. `docker compose down` stops the stack and retains the volume. Compose reads optional provider values from exported variables or a local `.env`. An Ollama endpoint must be reachable from inside the backend container. A service bound only to the host's loopback address is reachable from the native development setup.

To verify the frontend and API through the proxy, run:

```sh
python3 scripts/smoke_test.py
```

Use `--base-url` if you changed ports. The smoke test writes sample experiments and a simulated benchmark to the selected database. To investigate startup failures, run `docker compose ps` and `docker compose logs backend frontend`.

The GitHub Actions workflow runs backend checks on Python 3.12, frontend checks on Node.js 24, and a Docker Compose smoke test on pushes to `main` and pull requests. To refresh the Python pins after changing dependency ranges:

```sh
uv pip compile --python-version 3.12 --universal --no-header --no-annotate \
  --output-file backend/constraints.txt backend/requirements-dev.txt
```

## Standalone AI exercises

From the repository root, install the exercise dependency with a compatible Python and uv. You can use the backend virtual environment if it is already set up.

```sh
uv venv --python python3 .venv
uv pip install --python .venv/bin/python -c backend/constraints.txt -r experiments/requirements.txt

.venv/bin/python experiments/01_tokenization.py
.venv/bin/python experiments/02_sampling.py
.venv/bin/python experiments/03_raw_llm_api.py
.venv/bin/python experiments/04_prompt_strategies.py
.venv/bin/python experiments/05_structured_outputs.py
```

These default exercises run offline after installing dependencies. To opt into the raw API exercise with an already running local Ollama instance and installed model:

```sh
.venv/bin/python experiments/03_raw_llm_api.py --ollama-model YOUR_INSTALLED_MODEL
```
