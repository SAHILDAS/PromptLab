# PromptLab

PromptLab is a local workspace for testing prompts, comparing model responses, and saving the results. A prompt that worked yesterday is easy to lose across chat tabs. PromptLab keeps the prompt, model, settings, and response together so you can revisit the experiment and see what changed.

**[Watch the demo (MP4)](media/demo.mp4)**

![PromptLab landing dashboard with a structured output example and shortcuts into the workspace](media/landing.png)

## What you can do

- **Run a prompt.** Edit a conversation, stream a response, and review latency and token usage.
- **Compare configurations.** Run the same task against two configurations and review the responses side by side.
- **Validate structured outputs.** Use a JSON Schema to check model output or validate JSON you provide.
- **Evaluate and revisit.** Run a synthetic benchmark, reopen saved experiments, or start from a template.

## Demo walkthrough

1. Open **Help & Guide** and load the release-notes example.
2. Run the prompt with **Mock Echo** and inspect the saved response and usage.
3. Generate a mock employee record and validate it against a JSON Schema.
4. Compare two output budgets against the 20-case synthetic benchmark.

The demo uses the offline mock provider with synthetic inputs. The response, token counts, and benchmark results show how the workflow behaves under simulation.

| Prompt Playground | Evaluation |
| --- | --- |
| ![Prompt editor showing a release-notes example and its simulated response](media/playground.png) | ![Two mock benchmark configurations with per-case outcomes](media/benchmark.png) |

## Architecture

```mermaid
flowchart LR
    UI["React and TypeScript"]
    API["FastAPI"]
    Providers["Model adapters"]
    Store[("SQLite experiment history")]

    UI -->|HTTP and streamed responses| API
    API --> Providers
    API --> Store
```

The local app runs with Docker Compose. It defaults to mock responses and can be configured to use Ollama or OpenAI. See the [project README](../../README.md) for source setup, tests, and the full architecture guide.

## Future possibilities

Prompt version history would make it easier to compare changes across experiments. Custom datasets and reference answers could deepen evaluation. More model adapters and shared team workspaces could support broader comparisons and collaboration.
