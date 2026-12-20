# helpdesk-agent

[![CI](https://github.com/irfanwp/helpdesk-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/irfanwp/helpdesk-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-brightgreen)

An AI helpdesk assistant that answers customer questions from your help articles, cites its
sources, and hands the conversation to a human when it isn't sure.

![A customer asks about returns: typing dots, then an answer with its source. The articles don't cover wholesale prices, so a ticket is opened. The customer sends their email, it's added to the ticket, and the ticket shows up on the staff page](docs/demo.gif)

- **Answers only from your articles.** It searches a folder of Markdown help articles and shows
  which ones it used.
- **Doesn't guess.** If the articles don't cover a question, or the customer asks for a person, it
  opens a ticket instead of making something up.
- **Easy to run.** No vector database, no embeddings. Tests, CI and the demo use a fake LLM, so you
  need no API key to try it. Switch to OpenAI or Anthropic with one environment variable.

The demo knowledge base is 15 made-up articles for "Quillmoor", a fictional online shop.

## How it works

A four-node [LangGraph](https://github.com/langchain-ai/langgraph) graph:

```mermaid
flowchart LR
  A[customer message] --> B[retrieve<br/>BM25, top 4 sections]
  B -->|asks for a person| E[handoff<br/>open a ticket]
  B -->|nothing relevant| E
  B --> C[answer<br/>LLM, structured output]
  C --> D[check<br/>citations real? confident?]
  D -->|ok| F[reply with sources]
  D -->|not ok| E
  E --> G[reply with ticket number]
```

1. **retrieve** searches the article sections with BM25 (`rank-bm25`). A message like "talk to a
   person" goes straight to a handoff, with no model call. So does a question whose best match
   scores too low.
2. **answer** sends the top sections to the model, which returns structured output:
   `answer`, `cited_ids` and `confident`.
3. **check** is plain code. It hands off if the answer cites nothing, cites an article that wasn't
   retrieved, or the model says it isn't confident.
4. **handoff** saves a ticket in SQLite with the question, the earlier messages and the customer's
   email, if they gave one.

The last few messages of each chat are kept in memory, so a follow-up like "and for EU orders?" is
searched together with the question before it. The chat also remembers the customer's email: if
they send it after a ticket was opened ("my email is ..."), it's added to that ticket, with no
model call.

Replies aren't streamed token by token, because each answer is checked before the customer sees
it. The chat page shows typing dots while it waits, then reveals the checked answer word by word.

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs Python 3.13
for you if needed.

```bash
git clone https://github.com/irfanwp/helpdesk-agent.git
cd helpdesk-agent
uv sync
uv run helpdesk-agent serve
```

Open http://127.0.0.1:8000 for the chat, and http://127.0.0.1:8000/tickets for the staff page.

Or ask from the command line:

```console
$ uv run helpdesk-agent ask "Do you ship to Germany?"
We ship to Canada, the United Kingdom and every country in the European Union, including Germany, France, Spain, Italy, Ireland and the Netherlands.
  source: International shipping (international-shipping)

$ uv run helpdesk-agent ask "Do you offer wholesale prices?" --email sam@mail.example
I couldn't find a reliable answer to that in our help articles, so I've passed it to the team. I've opened ticket #1. We'll reply to sam@mail.example.
  reason: The model wasn't confident the articles answer this.
```

This uses the fake LLM: it answers with the best-matching sentences from the top article. It's good
for trying the flow, but a real model writes much better answers.

### Use a real model

Install the provider's package and set your own API key:

```bash
uv sync --extra anthropic        # or: --extra openai
export HELPDESK_LLM=anthropic    # or: openai
export ANTHROPIC_API_KEY=...     # or: OPENAI_API_KEY
uv run helpdesk-agent serve
```

On Windows PowerShell, use `$env:HELPDESK_LLM = "anthropic"` and so on. You can also copy
[`.env.example`](.env.example) to `.env` and run `uv run --env-file .env helpdesk-agent serve`.

| Provider | Default model | List price per 1M tokens (Dec 2026) |
|---|---|---|
| Anthropic | `claude-haiku-5-5` | $0.10 input, $0.50 output |
| OpenAI | `gpt-6-luna` | $0.10 input, $0.50 output |

Set `HELPDESK_MODEL` to use another model. Each question is one model call with the system prompt
and up to four short article sections.

### Use your own articles

Put Markdown files in a folder: a `# Title` line, then `## Heading` sections. The file name is the
article ID used in citations. Then:

```bash
uv run helpdesk-agent serve --kb path/to/articles --db tickets.db
```

## Guardrails

All of them are plain code, and each has a test.

| Rule | How |
|---|---|
| Answer only from the articles | The system prompt says so, and the `check` node hands off if the answer cites nothing or cites an article that wasn't retrieved |
| Don't guess | A low search score or `confident: false` leads to a handoff, not an answer |
| Ask for a person | Messages like "talk to a person" or "agent please" hand off at once, with no model call |
| Personal data | Emails and phone numbers are masked before text reaches the model, in the chat history too. The email is kept only on the ticket |
| Input limits | Messages over 1,000 characters are refused. Each chat can send 10 messages a minute, and each IP address 30, so starting new chats doesn't get around the limit |
| Staff page | Set `HELPDESK_STAFF_PASSWORD` and the staff page and ticket API ask for it (the browser shows a login box; any user name works) |

## API

| Route | What it does |
|---|---|
| `GET /` | Chat page |
| `GET /tickets` | Staff ticket page |
| `POST /api/chat` | `{"message", "session_id"?, "email"?}` returns `{"session_id", "outcome", "reply", "sources", "ticket_id"}` |
| `GET /api/tickets?status=open` | Tickets, newest first. `status` is `open` or `resolved`, or leave it out for all |
| `POST /api/tickets/{id}/resolve` | Mark a ticket resolved |
| `GET /healthz` | Health check |

`outcome` is `answered` (from the articles, with `sources`), `handed_off` (a ticket was opened) or
`noted` (the message only gave an email address, which was saved for the chat's tickets). The two
ticket routes and the staff page need the staff password if one is set. FastAPI also serves
interactive docs at `/docs`.

## Eval

[`evals/questions.jsonl`](evals/questions.jsonl) has 25 questions: 20 that an article answers, and 5
that should be handed off (not covered, specific to one order, or asking for a person). A question
counts as correct when the agent answers and cites the expected article, or hands off when it
should. CI runs it on every push.

Results with the **fake LLM**, from [`evals/results.md`](evals/results.md):

| Metric | Result |
|---|---|
| Correct overall | 20/25 (80%) |
| Answerable: answered with the right source | 17/20 (85%) |
| Should hand off: handed off | 3/5 (60%) |
| Search: right article ranked first | 17/20 (85%) |
| Search: right article in the top 4 sections | 19/20 (95%) |

The fake LLM always cites the top search result and only checks word overlap, so it shows the
limits of keyword search on its own:
- It answers "Can you check why order 48213 hasn't arrived yet?" from the tracking article, instead
  of handing off.
- It answers "Do you sell replacement parts for the kettle?" from the refunds article.

A real model sees all four retrieved sections and is told to set `confident: false` for questions
about one specific order, so it can do better. Run the eval with your own key to measure it:

```bash
uv run python evals/run.py --llm anthropic --out evals/results-anthropic.md
```

## Development

```bash
uv sync
uv run pytest                 # unit, graph and API tests, no network
uv run ruff check .
uv run ruff format --check .
uv run python evals/run.py    # writes evals/results.md
```

## Docker

If you have Docker:

```bash
docker build -t helpdesk-agent .
docker run -p 8000:8000 -v helpdesk-data:/data -e HELPDESK_STAFF_PASSWORD=change-me helpdesk-agent
```

The container accepts connections from other machines, so set a staff password. Pass
`-e HELPDESK_LLM=anthropic -e ANTHROPIC_API_KEY=...` to use a real model. CI builds the image and
checks that it answers a question and that the ticket API asks for the password.

## Project layout

```
src/helpdesk_agent/
  graph.py       state, the four nodes, the agent wrapper with chat history
  search.py      load and split articles, BM25
  llm.py         Answer schema, prompt, OpenAI, Anthropic and fake LLMs
  guards.py      masking, human-request detection, length and rate limits
  tickets.py     SQLite ticket store
  api.py         FastAPI app and routes
  cli.py         ask and serve commands
  templates/     chat.html and tickets.html (plain HTML and JavaScript)
knowledge_base/  15 made-up help articles
evals/           questions, runner and results
tests/
```

## Limitations

- The staff password is one shared password, sent with HTTP Basic. Put the server behind HTTPS
  before exposing it, or the password travels in plain text. With no password set, the staff page
  is open, so the server listens on `127.0.0.1` by default.
- Chat history and rate limits are kept in memory (the last 1,000 chats), so they reset on restart
  and aren't shared between processes. If a reverse proxy runs on another machine or container,
  set `FORWARDED_ALLOW_IPS` to its address (uvicorn reads it). Otherwise every customer shares the
  proxy's IP address and its per-IP limit.
- BM25 matches words, not meaning. "Return window" won't find "30 days" unless the words overlap.
  For a larger knowledge base, add embeddings or a re-ranker.
- Masking catches emails and phone numbers, not names or street addresses typed into a message.
- English only.

## License

[MIT](LICENSE)
