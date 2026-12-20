# Changelog

## 0.2.0 (2026-12-20)

### Added

- Typing dots in the chat while the agent works, then the checked answer appears word by word.
  People who turn on reduced motion get the answer at once.
- Optional staff password (`HELPDESK_STAFF_PASSWORD`) for the staff page and ticket API. `serve`
  warns when the server is reachable from other machines without one.
- A third reply outcome, `noted`, for a message that only gives an email address.

### Fixed

- An email sent after a ticket was opened ("my email is ...") is now added to that ticket. Before,
  it was treated as a new question and the ticket stayed without an email.
- The rate limit could be skipped by starting a new chat for every message. There is now also a
  limit of 30 messages a minute per IP address.
- The customer's email could reach the model through the chat history, because the handoff reply
  repeats it. Replies are now masked before they're stored.
- Chat history and rate limits now keep only the most recent chats, so memory stays bounded.
- The example questions could be clicked while a reply was loading, sending two questions at once.
- A server error that wasn't JSON showed "Couldn't reach the server". It now shows the error code.

## 0.1.0 (2026-12-20)

First release.

- Four-node LangGraph agent: retrieve, answer, check, handoff.
- BM25 search over Markdown help articles split by heading, with 15 made-up demo articles.
- Structured answers with citations, checked in code against the retrieved articles.
- Handoff tickets in SQLite, a chat page and a staff ticket page.
- OpenAI, Anthropic and a fake LLM for tests, CI and the demo.
- Guardrails: masking of emails and phone numbers, human-request detection, length and rate limits.
- A 25-question eval that runs in CI.
