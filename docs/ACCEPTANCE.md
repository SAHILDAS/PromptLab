# MVP acceptance

Final local review completed December 3, 2026. Verification used the packaged Compose app and its mock provider.

| Requirement | Evidence |
| --- | --- |
| Run locally without API keys or a dedicated GPU | Both containers started on localhost with the default mock provider. The HTTP smoke test completed without configured live providers. |
| Submit prompts and configure generation | Chrome streamed a user message to completion. Backend and frontend tests cover effective settings and rejection of unsupported parameters. |
| Compare two configurations | The HTTP smoke test executed the same prompt at two output budgets and checked both saved results. A backend test covers one provider failing independently. |
| Inspect token usage and execution metrics | The playground screenshot shows usage provenance, timing, and estimated cost. The smoke test confirmed benchmark runs appeared in Usage Analytics. |
| Save and reopen experiments | The smoke test retrieved the streamed result by ID. The Phase 6 Compose check also verified the record survived recreation of both containers. |
| Use predefined and custom templates | Backend tests exercised discovery, variables, creation, editing, and deletion. The smoke test substituted a variable and executed the resulting prompt. |
| Validate structured output | Chrome displayed a mock record that passed validation. Backend tests covered invalid JSON, missing fields, wrong types, and correction limits. |
| Run a benchmark | The smoke test executed and reopened a saved 20-case evaluation. Chrome captured the completed comparison of two mock output limits. |
| Pass core tests and build the frontend | Final checks passed for 40 backend tests on Python 3.14.4, six frontend tests, Ruff, the Vite production build, and all five standalone exercises. The backend suite also passed on Python 3.12.16 in Phase 6. |
| Document setup and learning material | The README, running guide, API reference, architecture diagrams, AI concepts guide, learning notes, evaluation report, and 36 interview questions are included. |
| Keep credentials out of the repository | A pattern scan of candidate project files found no apparent credentials. The app reads optional provider credentials from the local environment. |
| Document remaining limitations | See [Known limitations](LIMITATIONS.md). |

The Vite build emitted warnings about dependency annotations and Starlette emitted a test-client deprecation warning. Live Ollama and OpenAI calls remain unverified. For the current remote CI result, see [GitHub Actions](https://github.com/SAHILDAS/PromptLab/actions). The screenshots capture separate demo runs. Their timing values can differ from the [recorded evaluation report](EVALUATION_REPORT.md).
