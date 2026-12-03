"""Inspect a chat request and response with a mock or a local Ollama model."""

import argparse
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"


def call_ollama(payload: dict) -> dict:
    request = Request(
        OLLAMA_CHAT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama-model", help="Opt in to an already installed local model.")
    args = parser.parse_args()
    payload = {
        "model": args.ollama_model or "mock-chat",
        "messages": [
            {"role": "system", "content": "Answer in one sentence."},
            {"role": "user", "content": "Why do leaves look green?"},
        ],
        "stream": False,
        "options": {"num_predict": 64},
    }
    print("Request:", json.dumps(payload, indent=2))
    try:
        if args.ollama_model:
            response = call_ollama(payload)
        else:
            print("Simulated response and token counts")
            response = {
                "message": {"role": "assistant", "content": "Chlorophyll reflects green light."},
                "prompt_eval_count": 19,
                "eval_count": 8,
            }
        answer = response["message"]["content"]
        if not isinstance(answer, str):
            raise TypeError("Expected text in message.content.")
    except HTTPError as error:
        parser.exit(1, f"Ollama returned HTTP {error.code}. Check the model name and server.\n")
    except (URLError, TimeoutError):
        parser.exit(1, "Could not reach local Ollama or finish within the timeout.\n")
    except (ValueError, KeyError, TypeError):
        parser.exit(1, "Ollama returned an unexpected response.\n")

    print("Response:", json.dumps(response, indent=2))
    input_tokens = response.get("prompt_eval_count")
    output_tokens = response.get("eval_count")
    print(f"Input tokens: {input_tokens if input_tokens is not None else 'unavailable'}")
    print(f"Output tokens: {output_tokens if output_tokens is not None else 'unavailable'}")
    if isinstance(input_tokens, int) and isinstance(output_tokens, int):
        print(f"Total tokens: {input_tokens + output_tokens}")


if __name__ == "__main__":
    main()
