import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import anyio
import httpx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command
from app.config import Settings
from app.live_providers import OllamaProvider, OpenAIProvider
from app.main import create_app
from app.pricing import TokenRates
from app.providers import (
    MockProvider,
    ProviderError,
    ProviderRegistry,
    TextDelta,
    Usage,
)
from app.schemas import MessageInput

MESSAGES = [
    {"role": "system", "content": "Be brief"},
    {"role": "assistant", "content": "Ready"},
    {"role": "user", "content": "Hello from PromptLab"},
]
PAYLOAD = {"name": "First run", "messages": MESSAGES}


@pytest.fixture
def migration(tmp_path):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.attributes["database_url"] = f"sqlite:///{tmp_path / 'test.db'}"
    command.upgrade(config, "head")
    return config


@pytest.fixture
def settings(migration):
    return Settings(
        migration.attributes["database_url"],
        "http://localhost:5173",
        allowed_hosts=("testserver",),
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_health_and_provider_discovery(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    assert client.get("/api/v1/providers").json() == ["mock"]
    model = client.get("/api/v1/providers/mock/models").json()[0]
    assert model["id"] == "mock-echo"
    assert model["simulated"] is True
    assert model["parameter_defaults"] == {"max_output_tokens": 128}
    assert client.get("/api/v1/providers/missing/models").status_code == 404
    assert client.get("/openapi.json").status_code == 200


def test_mock_generation_is_deterministic():
    provider = MockProvider()
    messages = [MessageInput(**message) for message in MESSAGES]

    async def collect():
        return [
            event
            async for event in provider.stream(
                "mock-echo", messages, {"max_output_tokens": 3}
            )
        ]

    events = anyio.run(collect)
    assert events == anyio.run(collect)
    assert "".join(event.text for event in events if isinstance(event, TextDelta)) == (
        "Simulated response: Hello"
    )
    assert events[-1] == Usage(6, 3, "simulated", "simulated")


def test_saved_experiment_survives_app_restart(settings):
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/v1/generate", json=PAYLOAD)
        assert response.status_code == 201
        saved = response.json()
        assert saved["messages"] == MESSAGES
        assert saved["created_at"].endswith("Z")
        run = saved["runs"][0]
        assert run["status"] == "succeeded"
        assert run["duration_ms"] >= 0
        assert run["usage_source"] == "simulated"
        assert run["parameters"] == {"max_output_tokens": 128}

    with TestClient(create_app(settings)) as client:
        path = f"/api/v1/experiments/{saved['id']}"
        assert client.get(path).json() == saved
        assert client.post("/api/v1/generate", json=PAYLOAD).status_code == 201
        page = client.get("/api/v1/experiments?limit=1&offset=1").json()
        assert page == {"items": [saved], "limit": 1, "offset": 1, "total": 2}
        assert client.delete(path).status_code == 204
        assert client.get(path).status_code == 404
        assert client.get("/api/v1/experiments").json()["total"] == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"provider": "unconfigured"},
        {"model": "unknown"},
        {"parameters": {"temperature": 0.5}},
        {"parameters": {"max_output_tokens": 0}},
        {"parameters": {"max_output_tokens": "12"}},
        {"messages": [{"role": "assistant", "content": "Hello"}]},
        {"messages": [{"role": "user", "content": " "}]},
    ],
)
def test_invalid_requests_do_not_save_experiments(client, overrides):
    response = client.post("/api/v1/generate", json=PAYLOAD | overrides)
    assert response.status_code == 422
    assert client.get("/api/v1/experiments").json()["total"] == 0


def test_provider_failure_is_saved_without_internal_error(settings):
    class FailingProvider(MockProvider):
        async def stream(self, model, messages, parameters):
            yield TextDelta("partial")
            raise ProviderError() from RuntimeError("internal upstream details")

    registry = ProviderRegistry({"mock": FailingProvider()})
    with TestClient(create_app(settings, registry)) as client:
        response = client.post("/api/v1/generate", json=PAYLOAD)
        assert response.status_code == 201
        saved = response.json()
        assert saved["runs"][0]["status"] == "failed"
        assert saved["runs"][0]["response"] == "partial"
        assert "internal upstream details" not in response.text
        assert client.get(f"/api/v1/experiments/{saved['id']}").json() == saved


def test_unmigrated_database_reports_unavailable(tmp_path):
    settings = Settings(
        f"sqlite:///{tmp_path / 'unmigrated.db'}", "http://localhost:5173"
    )
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 503
        assert response.json() == {"detail": "Database operation failed."}


def test_migration_can_be_reapplied(migration):
    command.check(migration)
    command.downgrade(migration, "base")
    command.upgrade(migration, "head")
    command.check(migration)


def test_mock_sse_persists_the_terminal_experiment(client):
    response = client.post("/api/v1/generate/stream", json=PAYLOAD)
    assert response.headers["content-type"].startswith("text/event-stream")
    frames = read_frames(response.text)
    assert [event for event, _ in frames][:-1] == ["delta"] * 5
    kind, saved = frames[-1]
    assert kind == "done"
    assert saved["runs"][0]["total_tokens"] == 11
    assert saved["runs"][0]["cost_source"] == "simulated"
    assert saved["runs"][0]["first_text_ms"] is None
    assert client.get(f"/api/v1/experiments/{saved['id']}").json() == saved
    assert (
        client.post(
            "/api/v1/generate/stream", json=PAYLOAD | {"model": "bad"}
        ).status_code
        == 422
    )


def read_frames(body):
    return [
        (event.removeprefix("event: "), json.loads(data.removeprefix("data: ")))
        for frame in body.strip().split("\n\n")
        for event, data in [frame.splitlines()]
    ]


def test_client_disconnect_cancels_while_provider_is_waiting(settings, client):
    class WaitingProvider(MockProvider):
        async def stream(self, model, messages, parameters):
            try:
                provider_started.set()
                await anyio.sleep_forever()
                yield Usage()
            finally:
                provider_closed.set()

    async def disconnect():
        nonlocal provider_started, provider_closed
        provider_started, provider_closed = anyio.Event(), anyio.Event()
        pending_request = True

        async def receive():
            nonlocal pending_request
            if pending_request:
                pending_request = False
                return {"type": "http.request", "body": json.dumps(PAYLOAD).encode()}
            await provider_started.wait()
            return {"type": "http.disconnect"}

        async def send(_message):
            pass

        registry = ProviderRegistry({"mock": WaitingProvider()})
        app = create_app(settings, registry)
        with anyio.fail_after(5):
            await app(
                {
                    "type": "http",
                    "asgi": {"version": "3.0", "spec_version": "2.4"},
                    "http_version": "1.1",
                    "method": "POST",
                    "scheme": "http",
                    "path": "/api/v1/generate/stream",
                    "query_string": b"",
                    "headers": [
                        (b"host", b"testserver"),
                        (b"content-type", b"application/json"),
                    ],
                },
                receive,
                send,
            )
        assert provider_closed.is_set()

    provider_started = provider_closed = None
    anyio.run(disconnect)
    saved = client.get("/api/v1/experiments").json()["items"][0]
    assert saved["runs"][0]["status"] == "cancelled"
    assert saved["runs"][0]["error_code"] == "cancelled"


def test_generation_timeout_is_saved(settings):
    class SlowProvider(MockProvider):
        async def stream(self, model, messages, parameters):
            yield TextDelta("partial")
            await anyio.sleep_forever()

    registry = ProviderRegistry({"mock": SlowProvider()})
    with TestClient(
        create_app(replace(settings, generation_timeout=0.05), registry)
    ) as client:
        response = client.post("/api/v1/generate/stream", json=PAYLOAD)
    frames = read_frames(response.text)
    assert [event for event, _ in frames] == ["delta", "error", "done"]
    assert frames[-1][1]["runs"][0]["error_code"] == "timeout"


def test_ollama_maps_parameters_and_persists_usage(settings):
    def handler(request):
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content)
        assert payload["messages"] == MESSAGES
        assert payload["options"]["num_predict"] == 12
        assert payload["options"]["top_k"] == 3
        assert "max_output_tokens" not in payload["options"]
        return httpx.Response(
            200,
            text='{"message":{"content":"Hello"},"done":false}\n'
            '{"message":{"content":" there"},"done":false}\n'
            '{"done":true,"prompt_eval_count":20,"eval_count":2}\n',
        )

    registry = ProviderRegistry(
        {
            "ollama": OllamaProvider(
                "http://localhost:11434", ("test-model",), httpx.MockTransport(handler)
            )
        }
    )
    with TestClient(create_app(settings, registry)) as client:
        response = client.post(
            "/api/v1/generate",
            json=PAYLOAD
            | {
                "provider": "ollama",
                "model": "test-model",
                "parameters": {
                    "max_output_tokens": 12,
                    "top_k": 3,
                },
            },
        )
    assert response.status_code == 201
    run = response.json()["runs"][0]
    assert run["response"] == "Hello there"
    assert run["total_tokens"] == 22
    assert run["usage_source"] == "provider"
    assert run["first_text_ms"] >= 0
    assert run["cost_source"] == "local"
    assert Decimal(run["estimated_cost_usd"]) == 0


def test_ollama_interrupted_stream_saves_partial_output(settings):
    def handler(_request):
        return httpx.Response(200, text='{"message":{"content":"half"},"done":false}\n')

    registry = ProviderRegistry(
        {
            "ollama": OllamaProvider(
                "http://localhost:11434", ("test-model",), httpx.MockTransport(handler)
            )
        }
    )
    with TestClient(create_app(settings, registry)) as client:
        response = client.post(
            "/api/v1/generate/stream",
            json=PAYLOAD | {"provider": "ollama", "model": "test-model"},
        )
    frames = read_frames(response.text)
    assert [event for event, _ in frames] == ["delta", "error", "done"]
    run = frames[-1][1]["runs"][0]
    assert run["response"] == "half"
    assert run["status"] == "failed"
    assert run["error_code"] == "interrupted"
    assert run["estimated_cost_usd"] is None


def test_openai_sdk_stream_and_configurable_cost(settings):
    def handler(request):
        assert request.url == "https://api.openai.com/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer fake-key"
        payload = json.loads(request.content)
        assert payload["messages"] == MESSAGES
        assert payload["max_completion_tokens"] == 256
        assert payload["stream_options"] == {"include_usage": True}
        base = {
            "id": "example",
            "model": "test-model",
            "object": "chat.completion.chunk",
            "created": 0,
        }
        chunks = [
            base
            | {
                "choices": [
                    {"index": 0, "delta": {"content": "Hello"}, "finish_reason": None}
                ]
            },
            base | {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
            base
            | {
                "choices": [],
                "usage": {
                    "prompt_tokens": 20,
                    "completion_tokens": 2,
                    "total_tokens": 22,
                },
            },
        ]
        body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks)
        return httpx.Response(
            200,
            text=body + "data: [DONE]\n\n",
            headers={"content-type": "text/event-stream"},
        )

    registry = ProviderRegistry(
        {
            "openai": OpenAIProvider(
                "test-model", "fake-key", httpx.MockTransport(handler)
            )
        }
    )
    pricing = {
        "openai/test-model": TokenRates(
            input_per_million="0.40", output_per_million="1.60"
        )
    }
    with TestClient(create_app(replace(settings, pricing=pricing), registry)) as client:
        response = client.post(
            "/api/v1/generate",
            json=PAYLOAD | {"provider": "openai", "model": "test-model"},
        )
    assert response.status_code == 201
    run = response.json()["runs"][0]
    assert run["response"] == "Hello"
    assert run["total_tokens"] == 22
    assert run["cost_source"] == "token_rate_estimate"
    assert Decimal(run["estimated_cost_usd"]) == Decimal("0.0000112")


@pytest.mark.parametrize(
    ("status_code", "upstream_code", "expected"),
    [
        (401, "invalid_api_key", "authentication"),
        (429, "rate_limit", "rate_limit"),
        (400, "context_length_exceeded", "context_limit"),
        (503, "unavailable", "provider_unavailable"),
    ],
)
def test_openai_errors_are_sanitized_and_not_retried(
    settings, status_code, upstream_code, expected
):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            status_code,
            json={"error": {"message": "private diagnostic", "code": upstream_code}},
        )

    registry = ProviderRegistry(
        {
            "openai": OpenAIProvider(
                "test-model", "fake-key", httpx.MockTransport(handler)
            )
        }
    )
    with TestClient(create_app(settings, registry)) as client:
        response = client.post(
            "/api/v1/generate",
            json=PAYLOAD | {"provider": "openai", "model": "test-model"},
        )
    assert len(calls) == 1
    assert "private diagnostic" not in response.text
    run = response.json()["runs"][0]
    assert run["error_code"] == expected
    assert run["estimated_cost_usd"] is None


def test_openai_requires_configured_credentials(settings):
    with TestClient(create_app(replace(settings, openai_model="test-model"))) as client:
        assert client.get("/api/v1/providers").json() == ["mock", "openai"]
        response = client.post(
            "/api/v1/generate",
            json=PAYLOAD | {"provider": "openai", "model": "test-model"},
        )
    assert response.json()["runs"][0]["error_code"] == "missing_api_key"


def test_metrics_migration_preserves_existing_history(migration, settings):
    with TestClient(create_app(settings)) as client:
        saved = client.post("/api/v1/generate", json=PAYLOAD).json()
    command.downgrade(migration, "0001")
    command.upgrade(migration, "head")
    with TestClient(create_app(settings)) as client:
        restored = client.get(f"/api/v1/experiments/{saved['id']}").json()
    assert restored["messages"] == saved["messages"]
    run = restored["runs"][0]
    assert run["response"] == saved["runs"][0]["response"]
    assert run["total_tokens"] == 11
    assert run["estimated_cost_usd"] is None
    assert run["first_text_ms"] is None


def test_comparison_preserves_individual_results(settings):
    class FailingProvider(MockProvider):
        async def stream(self, model, messages, parameters):
            yield TextDelta("partial")
            raise ProviderError("interrupted", "Provider generation interrupted.")

    registry = ProviderRegistry(
        {"mock": MockProvider(), "test-failing": FailingProvider()}
    )
    with TestClient(create_app(settings, registry)) as client:
        response = client.post(
            "/api/v1/compare",
            json=PAYLOAD
            | {
                "selections": [
                    {
                        "provider": "mock",
                        "model": "mock-echo",
                        "parameters": {"max_output_tokens": 2},
                    },
                    {"provider": "test-failing", "model": "mock-echo"},
                ]
            },
        )
        assert response.status_code == 201
        left, right = response.json()
        assert left["runs"][0]["response"] == "Simulated response:"
        assert right["runs"][0]["status"] == "failed"
        assert left["messages"] == right["messages"] == MESSAGES
        assert client.get("/api/v1/experiments").json()["total"] == 2


def test_templates_search_create_edit_and_delete(client):
    response = client.get("/api/v1/templates")
    assert response.status_code == 200
    assert len(response.json()) == 11
    builtin = client.get("/api/v1/templates?q=Translation").json()[0]
    assert builtin["variables"] == ["language", "text"]
    assert client.delete(f"/api/v1/templates/{builtin['id']}").status_code == 409
    payload = {
        "name": "Bug report",
        "category": "Support",
        "user_prompt": "Explain {{subject}}",
    }
    response = client.post("/api/v1/templates", json=payload)
    assert response.status_code == 201
    custom = response.json()
    assert custom["variables"] == ["subject"]
    path = f"/api/v1/templates/{custom['id']}"
    assert (
        client.put(path, json=payload | {"name": "Bug triage"}).json()["name"]
        == "Bug triage"
    )
    assert client.delete(path).status_code == 204
    assert client.get("/api/v1/templates?q=Support").json() == []


def test_history_filters_review_and_analytics(client):
    saved = client.post("/api/v1/generate", json=PAYLOAD).json()
    run = saved["runs"][0]
    response = client.patch(
        f"/api/v1/experiments/{saved['id']}/runs/{run['id']}",
        json={"rating": 4, "notes": "Clear output"},
    )
    assert response.status_code == 200
    assert response.json()["rating"] == 4
    filtered = client.get(
        "/api/v1/experiments?q=PromptLab&provider=mock&model=mock-echo"
    ).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["runs"][0]["notes"] == "Clear output"
    assert client.get("/api/v1/experiments?q=%25").json()["total"] == 0
    summary = client.get("/api/v1/analytics/summary").json()
    assert summary["runs"] == summary["experiments"] == 1
    assert summary["statuses"] == {"succeeded": 1}
    assert summary["usage"]["simulated"]["input_tokens"] == 6
    assert summary["usage"]["simulated"]["output_tokens"] == 5
    assert Decimal(summary["costs_usd"]["simulated"]) == 0


STRUCTURED_SCHEMA = {
    "type": "object",
    "required": ["name", "active"],
    "properties": {"name": {"type": "string"}, "active": {"type": "boolean"}},
}
STRUCTURED_REQUEST = {
    "selection": {"provider": "mock", "model": "mock-echo"},
    "json_schema": STRUCTURED_SCHEMA,
    "prompt": "Extract the employee record.",
}


@pytest.mark.parametrize(
    ("candidate", "keyword", "path"),
    [
        ('{"name":"Avery"}', "required", "$"),
        ('{"name":"Avery","active":"yes"}', "type", '$["active"]'),
        ('{"name":', "json", "$"),
        ('{"name":1e400}', "json", "$"),
        ('{"name":"one","name":"two"}', "json", "$"),
    ],
)
def test_structured_validation_errors(client, candidate, keyword, path):
    validation = client.post(
        "/api/v1/structured-output/validate",
        json={"json_schema": STRUCTURED_SCHEMA, "response": candidate},
    ).json()
    assert validation["valid"] is False
    assert validation["issues"][0]["keyword"] == keyword
    assert validation["issues"][0]["path"] == path


def test_schema_can_resolve_local_references_and_rejects_remote_references(client):
    path = "/api/v1/structured-output/validate"
    local_schema = {"$ref": "#/$defs/sample", "$defs": {"sample": {"type": "number"}}}
    response = client.post(path, json={"json_schema": local_schema, "response": "42"})
    assert response.json()["valid"]
    remote_schema = {"$ref": "https://example.test/schema"}
    assert (
        client.post(
            path, json={"json_schema": remote_schema, "response": "42"}
        ).status_code
        == 422
    )


def test_mock_native_structured_generation_is_valid_and_simulated(client):
    response = client.post("/api/v1/structured-output", json=STRUCTURED_REQUEST)
    assert response.status_code == 201
    result = response.json()
    attempt = result["attempts"][0]
    assert result["mode"] == "schema"
    assert attempt["validation"]["valid"]
    assert attempt["validation"]["document"] == {"name": "sample", "active": False}
    assert attempt["experiment"]["runs"][0]["usage_source"] == "simulated"


def test_structured_correction_follows_budget_and_reports_previous_attempts(settings):
    class CorrectionProvider(MockProvider):
        async def stream(self, model, messages, parameters, *, json_schema=None):
            assert json_schema is None
            if len(messages) == 2:
                yield TextDelta('{"name":42}')
                return
            assert "correct these validation errors" in messages[-1].content
            yield TextDelta('{"name":"Avery","active":true}')

    registry = ProviderRegistry({"mock": CorrectionProvider()})
    with TestClient(
        create_app(replace(settings, structured_retry_limit=1), registry)
    ) as client:
        path = "/api/v1/structured-output"
        payload = STRUCTURED_REQUEST | {"prefer_native": False}
        assert (
            client.post(path, json=payload | {"correction_retries": 2}).status_code
            == 422
        )
        no_retry = client.post(path, json=payload).json()
        assert len(no_retry["attempts"]) == 1
        result = client.post(path, json=payload | {"correction_retries": 1}).json()
    assert result["mode"] == "prompt"
    assert [attempt["validation"]["valid"] for attempt in result["attempts"]] == [
        False,
        True,
    ]


def test_ollama_receives_native_schema(settings):
    def handler(request):
        assert json.loads(request.content)["format"] == STRUCTURED_SCHEMA
        return httpx.Response(
            200,
            text=json.dumps(
                {
                    "done": True,
                    "message": {"content": '{"name":"Avery","active":true}'},
                }
            )
            + "\n",
        )

    registry = ProviderRegistry(
        {
            "ollama": OllamaProvider(
                "http://localhost:11434", ("test-model",), httpx.MockTransport(handler)
            )
        }
    )
    with TestClient(create_app(settings, registry)) as client:
        response = client.post(
            "/api/v1/structured-output",
            json=STRUCTURED_REQUEST
            | {
                "selection": {"provider": "ollama", "model": "test-model"},
            },
        )
    assert response.status_code == 201
    assert response.json()["attempts"][0]["validation"]["valid"]


def test_benchmark_scores_and_persists_a_two_configuration_run(settings):
    selection = STRUCTURED_REQUEST["selection"]
    with TestClient(create_app(settings)) as client:
        dataset = client.get("/api/v1/evaluations/dataset").json()
        assert dataset["cases"] == 20
        assert len(dataset["categories"]) == 5
        response = client.post(
            "/api/v1/evaluations/run",
            json={
                "selections": [
                    selection,
                    selection | {"parameters": {"max_output_tokens": 1}},
                ],
            },
        )
        assert response.status_code == 201
        result = response.json()
        first, second = result["groups"]
        assert first["summary"]["metrics"] == {
            "exact_match": {"passed": 0, "total": 12},
            "keywords": {"passed": 4, "total": 4},
            "schema": {"passed": 4, "total": 4},
        }
        assert second["summary"]["passed"] < first["summary"]["passed"]
        assert (
            first["summary"]["mean_total_tokens"]
            > second["summary"]["mean_total_tokens"]
        )
        assert first["simulated"]
        assert (
            client.get(
                f"/api/v1/experiments/{first['cases'][0]['experiment_id']}"
            ).status_code
            == 200
        )
        assert client.get("/api/v1/experiments?limit=1").json()["total"] == 40
    with TestClient(create_app(settings)) as client:
        assert client.get(f"/api/v1/evaluations/{result['id']}").json() == result
        assert client.get("/api/v1/evaluations").json()[0]["id"] == result["id"]


def test_benchmark_openai_requires_explicit_request_opt_in(client):
    response = client.post(
        "/api/v1/evaluations/run",
        json={
            "selections": [{"provider": "openai", "model": "example"}],
        },
    )
    assert response.status_code == 422
    assert "Confirm external API usage" in response.json()["detail"]


def test_browser_writes_require_a_trusted_origin(client):
    path = "/api/v1/generate"
    foreign = client.post(
        path, json=PAYLOAD, headers={"Origin": "https://example.test"}
    )
    assert foreign.status_code == 403
    assert client.get("/api/v1/experiments").json()["total"] == 0
    configured = client.post(
        path, json=PAYLOAD, headers={"Origin": "http://localhost:5173"}
    )
    assert configured.status_code == 201
    same_host = client.post(path, json=PAYLOAD, headers={"Origin": "http://testserver"})
    assert same_host.status_code == 201
    assert (
        client.get("/api/v1/health", headers={"Host": "example.test"}).status_code
        == 400
    )
