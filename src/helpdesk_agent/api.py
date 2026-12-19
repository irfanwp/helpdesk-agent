"""FastAPI app: a chat page, a staff ticket page and a small JSON API."""

from __future__ import annotations

from importlib.resources import files
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator

from . import __version__, guards
from .graph import HelpdeskAgent, build_agent


class ChatIn(BaseModel):
    # The agent checks the real length limit and returns a friendly message.
    message: str = Field(max_length=guards.MAX_MESSAGE_CHARS * 4)
    session_id: str | None = Field(default=None, max_length=64, pattern=r"^[\w-]+$")
    email: str | None = Field(default=None, max_length=254)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        value = (value or "").strip() or None
        if value and not guards.EMAIL.fullmatch(value):
            raise ValueError("That doesn't look like an email address.")
        return value


class Source(BaseModel):
    id: str
    title: str


class ChatOut(BaseModel):
    session_id: str
    outcome: Literal["answered", "handed_off"]
    reply: str
    sources: list[Source]
    ticket_id: int | None


def _page(name: str) -> HTMLResponse:
    return HTMLResponse(files("helpdesk_agent").joinpath("templates", name).read_text("utf-8"))


def create_app(agent: HelpdeskAgent | None = None) -> FastAPI:
    agent = agent or build_agent()
    app = FastAPI(title="helpdesk-agent", version=__version__)

    @app.get("/", include_in_schema=False)
    def chat_page() -> HTMLResponse:
        return _page("chat.html")

    @app.get("/tickets", include_in_schema=False)
    def tickets_page() -> HTMLResponse:
        return _page("tickets.html")

    @app.post("/api/chat")
    def chat(body: ChatIn) -> ChatOut:
        try:
            reply = agent.ask(body.message, session_id=body.session_id, email=body.email)
        except guards.RateLimited as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
        except guards.InputError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return ChatOut(
            session_id=reply.session_id,
            outcome=reply.outcome,
            reply=reply.reply,
            sources=[Source(**s) for s in reply.sources],
            ticket_id=reply.ticket_id,
        )

    @app.get("/api/tickets")
    def list_tickets(status: Literal["open", "resolved"] | None = None) -> list[dict]:
        return [t.to_dict() for t in agent.tickets.list(status)]

    @app.post("/api/tickets/{ticket_id}/resolve")
    def resolve_ticket(ticket_id: int) -> dict:
        ticket = agent.tickets.resolve(ticket_id)
        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        return ticket.to_dict()

    @app.get("/healthz")
    def health() -> dict:
        return {"status": "ok", "llm": agent.llm.name}

    return app
