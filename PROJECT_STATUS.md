# Project status

Phase 7 and local MVP acceptance are complete. The [README](README.md) is ready for portfolio review and includes a walkthrough with screenshots from the packaged app.

## Delivered

- Five standalone AI exercises and a React workspace for streaming prompts, comparing two configurations, working with templates, and inspecting or exporting history.
- FastAPI and SQLite with Alembic migrations, default mock generation, opt-in Ollama and OpenAI adapters, usage provenance, schema validation, and a persisted 20-case benchmark.
- The interactive AI Learning Center, an [evaluation report](docs/EVALUATION_REPORT.md) with measured mock results, and [36 interview questions](docs/INTERVIEW_QUESTIONS.md).
- Local-only Docker Compose, non-root containers, and a GitHub Actions workflow for backend, frontend, and Compose checks.

## Verification and pending work

- Final acceptance passed for 40 backend tests on Python 3.14.4, six frontend tests, production build, Ruff, all standalone exercises, and the packaged mock smoke test. The backend suite also passed on Python 3.12.16 in Phase 6.
- Dependency warnings from Starlette and Vite remain. Successful live Ollama and OpenAI runs remain unverified. See the [acceptance report](docs/ACCEPTANCE.md) and [known limitations](docs/LIMITATIONS.md).
- The public project repository is [SAHILDAS/PromptLab](https://github.com/SAHILDAS/PromptLab). See [GitHub Actions](https://github.com/SAHILDAS/PromptLab/actions) for remote CI status. Commit attribution follows [AGENTS.md](AGENTS.md).
