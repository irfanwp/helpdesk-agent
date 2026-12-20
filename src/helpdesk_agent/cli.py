"""Command line: `helpdesk-agent ask "question"` and `helpdesk-agent serve`."""

from __future__ import annotations

import argparse
import os
import sys

from .graph import build_agent
from .guards import InputError

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--llm", help="fake, openai or anthropic (default: $HELPDESK_LLM or fake)")
    parser.add_argument("--model", help="model name (default: a small model for the provider)")
    parser.add_argument("--kb", help="folder of .md articles (default: ./knowledge_base)")
    parser.add_argument("--db", help="SQLite file for tickets (default: ./helpdesk.db)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="helpdesk-agent", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    ask = sub.add_parser("ask", help="ask one question and print the reply")
    ask.add_argument("question")
    ask.add_argument("--email", help="your email, saved on the ticket if there's a handoff")
    _common(ask)

    serve = sub.add_parser("serve", help="run the web app")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    _common(serve)

    args = parser.parse_args(argv)
    agent = build_agent(args.kb, args.db, args.llm, args.model)

    if args.command == "ask":
        try:
            reply = agent.ask(args.question, session_id="cli", email=args.email)
        except InputError as exc:
            print(exc, file=sys.stderr)
            return 2
        print(reply.reply)
        for source in reply.sources:
            print(f"  source: {source['title']} ({source['id']})")
        if reply.ticket_id:
            print(f"  reason: {reply.reason}")
        return 0

    import uvicorn

    from .api import create_app

    print(f"Helpdesk agent ({agent.llm.name}) on http://{args.host}:{args.port}")
    if args.host not in LOCAL_HOSTS and not os.getenv("HELPDESK_STAFF_PASSWORD"):
        print(
            "Warning: anyone who can reach this server can open the staff page and see customer"
            " emails. Set HELPDESK_STAFF_PASSWORD to protect it.",
            file=sys.stderr,
        )
    uvicorn.run(create_app(agent), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
