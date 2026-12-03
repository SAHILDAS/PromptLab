"""Exercise the deployed mock workflows over HTTP using disposable test prompts."""

import argparse
import json
from urllib.request import Request, urlopen
from uuid import uuid4


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def check_stack(base_url: str) -> str:
    api = base_url.rstrip("/") + "/api/v1"
    selection = {"provider": "mock", "model": "mock-echo"}
    marker = f"Smoke {uuid4().hex[:8]}"
    messages = [{"role": "user", "content": marker}]

    def send(path: str, method: str = "GET", body: dict | None = None):
        return urlopen(
            Request(
                api + path,
                data=json.dumps(body).encode() if body is not None else None,
                headers={"Content-Type": "application/json"}
                if body is not None
                else {},
                method=method,
            ),
            timeout=35,
        )

    def read(path: str, method: str = "GET", body: dict | None = None):
        with send(path, method, body) as response:
            return json.load(response)

    with urlopen(base_url, timeout=10) as index:
        require("PromptLab" in index.read().decode(), "Frontend index was not served.")
    require(read("/health") == {"status": "ok"}, "The API is not ready.")
    require("mock" in read("/providers"), "Mock provider is missing.")

    with send(
        "/generate/stream", "POST", selection | {"name": marker, "messages": messages}
    ) as stream:
        require(
            stream.headers.get_content_type() == "text/event-stream",
            "Expected server-sent events.",
        )
        event_name = ""
        text = []
        saved = None
        for raw_line in stream:
            line = raw_line.decode().rstrip("\r\n")
            if line.startswith("event: "):
                event_name = line[7:]
            elif line.startswith("data: "):
                value = json.loads(line[6:])
                if event_name == "delta":
                    text.append(value["text"])
                elif event_name == "done":
                    saved = value

    require(saved is not None, "Stream did not complete with a saved experiment.")
    require("".join(text).endswith(marker), "Unexpected streamed response.")
    experiment_id = saved["id"]
    require(
        read(f"/experiments/{experiment_id}") == saved,
        "Saved experiment did not reopen.",
    )

    comparison = read(
        "/compare",
        "POST",
        {
            "name": f"{marker} comparison",
            "messages": messages,
            "selections": [
                selection,
                selection | {"parameters": {"max_output_tokens": 1}},
            ],
        },
    )
    require(
        len(comparison) == 2
        and all(item["runs"][0]["status"] == "succeeded" for item in comparison),
        "Both comparison runs should succeed.",
    )
    require(
        comparison[0]["runs"][0]["response"] != comparison[1]["runs"][0]["response"],
        "The two output budgets should produce different responses.",
    )

    template = read(
        "/templates",
        "POST",
        {
            "name": marker,
            "category": "Smoke",
            "user_prompt": "Explain {{topic}}",
        },
    )
    try:
        require(
            template["variables"] == ["topic"], "Template variable discovery failed."
        )
        execution = read(
            "/generate",
            "POST",
            selection
            | {
                "messages": [
                    {
                        "role": "user",
                        "content": template["user_prompt"].replace(
                            "{{topic}}", "SQLite"
                        ),
                    }
                ]
            },
        )
        require(
            "SQLite" in execution["runs"][0]["response"],
            "Template-based generation failed.",
        )
    finally:
        with send(f"/templates/{template['id']}", "DELETE") as response:
            require(response.status == 204, "Temporary template could not be removed.")

    structured = read(
        "/structured-output",
        "POST",
        {
            "selection": selection,
            "prompt": "Return an active record.",
            "json_schema": {
                "type": "object",
                "properties": {"active": {"type": "boolean"}},
                "required": ["active"],
            },
        },
    )
    require(
        structured["attempts"][0]["validation"]["valid"], "Mock JSON failed validation."
    )

    before = read("/analytics/summary")
    benchmark = read("/evaluations/run", "POST", {"selections": [selection]})
    require(
        benchmark["groups"][0]["summary"]["cases"] == 20,
        "Expected all benchmark cases to run.",
    )
    require(
        read(f"/evaluations/{benchmark['id']}") == benchmark,
        "Saved benchmark did not reopen.",
    )
    after = read("/analytics/summary")
    require(
        after["runs"] >= before["runs"] + 20,
        "Benchmark runs were missing from analytics.",
    )
    require(after["usage"]["simulated"]["runs"] >= 20, "Simulated usage was missing.")
    return experiment_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    experiment_id = check_stack(args.base_url)
    print(
        "Smoke test passed: streaming, persistence, comparison, templates, JSON, evaluation, analytics."
    )
    print(f"Saved experiment: {experiment_id}")


if __name__ == "__main__":
    main()
