# Changelog

## 0.1.0 (2026-12-20)

First release.

- Four-node LangGraph agent: retrieve, answer, check, handoff.
- BM25 search over Markdown help articles split by heading, with 15 made-up demo articles.
- Structured answers with citations, checked in code against the retrieved articles.
- Handoff tickets in SQLite, a chat page and a staff ticket page.
- OpenAI, Anthropic and a fake LLM for tests, CI and the demo.
- Guardrails: masking of emails and phone numbers, human-request detection, length and rate limits.
- A 25-question eval that runs in CI.
