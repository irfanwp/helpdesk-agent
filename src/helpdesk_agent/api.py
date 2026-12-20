"""FastAPI app: a chat page, a staff ticket page and a small JSON API."""

from __future__ import annotations

import os
import secrets
from importlib.resources import files
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field, field_validator

from . import __version__, guards
from .graph import HelpdeskAgent, build_agent

# Messages a minute from one IP address, across all its chats. Each chat also has its own
# limit (10 a minute), but the browser picks the chat ID, so that limit alone is easy to skip.
IP_LIMIT = 30

# Optional staff password (HTTP Basic: the browser asks for it, any user name works).
BASIC = HTTPBasic(auto_error=False)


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
    outcome: Literal["answered", "handed_off", "noted"]
    reply: str
    sources: list[Source]
    ticket_id: int | None


def _page(name: str) -> HTMLResponse:
    return HTMLResponse(files("helpdesk_agent").joinpath("templates", name).read_text("utf-8"))


def create_app(
    agent: HelpdeskAgent | None = None,
    *,
    staff_password: str | None = None,
    ip_limiter: guards.RateLimiter | None = None,
) -> FastAPI:
    """Build the app. With no staff password (the default, unless HELPDESK_STAFF_PASSWORD is
    set), the staff page and ticket API are open to anyone who can reach the server."""
    agent = agent or build_agent()
    if staff_password is None:
        staff_password = os.getenv("HELPDESK_STAFF_PASSWORD", "")
    ip_limiter = ip_limiter or guards.RateLimiter(limit=IP_LIMIT)
    app = FastAPI(title="helpdesk-agent", version=__version__)

    def staff_only(credentials: Annotated[HTTPBasicCredentials | None, Depends(BASIC)]) -> None:
        if not staff_password:
            return
        given = credentials.password if credentials else ""
        if not secrets.compare_digest(given.encode(), staff_password.encode()):
            raise HTTPException(
                status_code=401,
                detail="Staff password required.",
                headers={"WWW-Authenticate": 'Basic realm="helpdesk staff"'},
            )

    staff = [Depends(staff_only)]

    @app.get("/", include_in_schema=False)
    def chat_page() -> HTMLResponse:
        return _page("chat.html")

    @app.get("/tickets", include_in_schema=False, dependencies=staff)
    def tickets_page() -> HTMLResponse:
        return _page("tickets.html")

    @app.post("/api/chat")
    def chat(body: ChatIn, request: Request) -> ChatOut:
        try:
            ip_limiter.check(request.client.host if request.client else "unknown")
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

    @app.get("/api/tickets", dependencies=staff)
    def list_tickets(status: Literal["open", "resolved"] | None = None) -> list[dict]:
        return [t.to_dict() for t in agent.tickets.list(status)]

    @app.post("/api/tickets/{ticket_id}/resolve", dependencies=staff)
    def resolve_ticket(ticket_id: int) -> dict:
        ticket = agent.tickets.resolve(ticket_id)
        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        return ticket.to_dict()

    @app.get("/healthz")
    def health() -> dict:
        return {"status": "ok", "llm": agent.llm.name}

    return app
