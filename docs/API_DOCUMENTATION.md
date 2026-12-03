# HTTP API

The local Compose app serves the API from `http://127.0.0.1:8080/api/v1`. Native development serves it from `http://127.0.0.1:8000/api/v1`, with interactive OpenAPI documentation at `http://127.0.0.1:8000/docs`.

| Method | Path under `/api/v1` | Purpose |
| --- | --- | --- |
| GET | `/health` | Check API and database readiness |
| GET | `/providers`, `/providers/{provider_id}/models` | List configured providers and model capabilities |
| POST | `/generate`, `/generate/stream` | Execute and save a run, optionally consuming SSE |
| POST | `/compare` | Execute two configurations against the same messages |
| GET | `/experiments`, `/experiments/{id}` | List or open saved experiments |
| PATCH | `/experiments/{id}/runs/{run_id}` | Set a manual rating or notes |
| DELETE | `/experiments/{id}` | Delete the experiment and its runs |
| GET, POST | `/templates` | List or create templates |
| PUT, DELETE | `/templates/{id}` | Update or delete a custom template |
| GET | `/analytics/summary` | Read metrics grouped by source, model, provider, and day |
| GET | `/structured-output/config` | Get the configured retry cap |
| POST | `/structured-output`, `/structured-output/validate` | Generate structured data or validate supplied JSON |
| GET | `/evaluations/dataset`, `/evaluations`, `/evaluations/{id}` | Read the dataset summary and saved benchmarks |
| POST | `/evaluations/run` | Run the benchmark against one or two configurations |

## Generation example

```sh
curl --fail-with-body http://127.0.0.1:8080/api/v1/generate \
  -H 'Content-Type: application/json' \
  -d '{"name":"Demo","provider":"mock","model":"mock-echo","parameters":{"max_output_tokens":32},"messages":[{"role":"user","content":"Summarize this release note."}]}'
```

Use `POST /generate/stream` with the same body and `curl -N` for streaming. `delta` events carry text, `error` events contain a safe code and message, and `done` carries the saved experiment. If the database write fails, an error can arrive without a saved result. When a client disconnects, the service closes the upstream stream and attempts to save any received partial text.

Generation endpoints return a saved experiment with a per-run status of `succeeded`, `failed`, or `cancelled`. Inspect the status even when creation returns HTTP 201. Invalid payloads or unsupported parameters return 422, an unknown record returns 404, a database failure returns 503, and a concurrent benchmark returns 409. Usage, time to first text, and estimated cost can be null. Cost values are decimal USD strings.

History accepts `limit`, `offset`, `q`, `provider`, and `model`. The comparison request takes `messages` and exactly two `selections`, each with a provider, model, and optional parameters. Benchmark requests also use `selections` and require `allow_external: true` when selecting OpenAI.
