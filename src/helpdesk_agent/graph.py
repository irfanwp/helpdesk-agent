"""The agent: a four-node LangGraph graph plus a small wrapper that keeps chat history.

    retrieve -> answer -> check -> (reply with sources)
        \\                   \\
         +-------------------+--> handoff -> (reply with ticket number)
"""

from __future__ import annotations

import os
import re
import threading
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from . import guards
from .llm import LLM, Answer, Turn
from .search import Hit, Searcher
from .tickets import TicketStore

MIN_SCORE = 2.5  # top BM25 score below this means the articles don't cover the question
TOP_K = 4
HISTORY_TURNS = 6  # customer + assistant messages kept per chat
MAX_SESSIONS = 1000  # chats kept in memory; the least recently used is forgotten first
# "and for EU orders?" is searched together with the customer's previous message.
FOLLOW_UP = re.compile(r"^\s*(and|but|also|what about|how about|same for|what if)\b", re.I)

# answered: from the articles, with sources. handed_off: a ticket was opened.
# noted: the message only gave an email address, which was saved for the chat's tickets.
Outcome = Literal["answered", "handed_off", "noted"]


class State(TypedDict, total=False):
    session_id: str
    message: str  # the customer's message, with emails and phone numbers masked
    query: str  # what we search for
    history: list[Turn]
    email: str | None
    hits: list[Hit]
    draft: Answer
    reason: str  # why we hand off; empty means no handoff
    outcome: Outcome
    reply: str
    sources: list[dict]
    ticket_id: int


def build_graph(searcher: Searcher, llm: LLM, tickets: TicketStore, min_score: float = MIN_SCORE):
    def retrieve(state: State) -> State:
        if guards.wants_human(state["message"]):
            return {"hits": [], "reason": "The customer asked for a person."}
        hits = searcher.search(state["query"], k=TOP_K)
        if not hits or hits[0].score < min_score:
            return {"hits": hits, "reason": "The help articles don't cover this question."}
        return {"hits": hits, "reason": ""}

    def answer(state: State) -> State:
        sections = [h.section for h in state["hits"]]
        return {"draft": llm.answer(state["message"], sections, state.get("history", []))}

    def check(state: State) -> State:
        draft = state["draft"]
        retrieved = {h.section.article_id for h in state["hits"]}
        cited = list(dict.fromkeys(draft.cited_ids))
        if not draft.answer.strip() or not cited:
            return {"reason": "The model's answer didn't cite any article."}
        if not set(cited) <= retrieved:
            return {"reason": "The model cited an article that wasn't retrieved."}
        if not draft.confident:
            return {"reason": "The model wasn't confident the articles answer this."}
        sources = [{"id": a, "title": searcher.titles.get(a, a)} for a in cited]
        return {"outcome": "answered", "reply": draft.answer.strip(), "sources": sources}

    def handoff(state: State) -> State:
        ticket = tickets.create(
            session_id=state["session_id"],
            question=state["message"],
            summary=summarize(state),
            reason=state["reason"],
            email=state.get("email"),
        )
        if guards.wants_human(state["message"]):
            opening = "Of course."
        else:
            opening = "I couldn't find a reliable answer to that in our help articles, so"
            opening += " I've passed it to the team."
        follow_up = (
            f"We'll reply to {ticket.email}."
            if ticket.email
            else "Send me your email address so the team can reply to you."
        )
        reply = f"{opening} I've opened ticket #{ticket.id}. {follow_up}"
        return {"outcome": "handed_off", "reply": reply, "sources": [], "ticket_id": ticket.id}

    def after_retrieve(state: State) -> str:
        return "handoff" if state["reason"] else "answer"

    def after_check(state: State) -> str:
        return END if state.get("outcome") == "answered" else "handoff"

    graph = StateGraph(State)
    graph.add_node("retrieve", retrieve)
    graph.add_node("answer", answer)
    graph.add_node("check", check)
    graph.add_node("handoff", handoff)
    graph.add_edge(START, "retrieve")
    graph.add_conditional_edges("retrieve", after_retrieve, ["answer", "handoff"])
    graph.add_edge("answer", "check")
    graph.add_conditional_edges("check", after_check, ["handoff", END])
    graph.add_edge("handoff", END)
    return graph.compile()


def summarize(state: State) -> str:
    """A short summary for staff, built in code: what came just before the question."""
    lines = [f"{t.role}: {t.text}" for t in state.get("history", [])[-2:]]
    if not lines:
        return "First message in this chat."
    return "\n".join(line if len(line) <= 200 else line[:197] + "..." for line in lines)


@dataclass
class Reply:
    session_id: str
    outcome: Outcome
    reply: str
    sources: list[dict] = field(default_factory=list)
    ticket_id: int | None = None
    reason: str = ""
    retrieved: list[str] = field(default_factory=list)  # article IDs, best first


@dataclass
class Session:
    """What the agent remembers about one chat."""

    history: deque[Turn] = field(default_factory=lambda: deque(maxlen=HISTORY_TURNS))
    email: str | None = None
    waiting_for_email: list[int] = field(default_factory=list)  # tickets opened without one


def ticket_list(ids: list[int]) -> str:
    """[3] -> "ticket #3", [3, 4] -> "tickets #3 and #4"."""
    names = [f"#{i}" for i in ids]
    if len(names) == 1:
        return f"ticket {names[0]}"
    return f"tickets {', '.join(names[:-1])} and {names[-1]}"


class HelpdeskAgent:
    """Runs the graph, with per-chat memory, input limits and a rate limit."""

    def __init__(
        self,
        searcher: Searcher,
        llm: LLM,
        tickets: TicketStore,
        rate_limiter: guards.RateLimiter | None = None,
        min_score: float = MIN_SCORE,
        max_sessions: int = MAX_SESSIONS,
    ) -> None:
        self.llm = llm
        self.tickets = tickets
        self.rate_limiter = rate_limiter or guards.RateLimiter()
        self.graph = build_graph(searcher, llm, tickets, min_score)
        self.max_sessions = max_sessions
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()

    def session(self, session_id: str) -> Session:
        """The chat's memory. Only the most recently used `max_sessions` chats are kept."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                session = self._sessions[session_id] = Session()
                while len(self._sessions) > self.max_sessions:
                    self._sessions.popitem(last=False)
            else:
                self._sessions.move_to_end(session_id)
            return session

    def ask(self, message: str, session_id: str | None = None, email: str | None = None) -> Reply:
        session_id = session_id or uuid.uuid4().hex
        message = guards.check_message(message)
        self.rate_limiter.check(session_id)
        session = self.session(session_id)

        # An email given at any point in the chat is used for its tickets, earlier ones too.
        new_email = email or guards.find_email(message)
        if new_email:
            session.email = new_email
        added = self._add_email_to_waiting_tickets(session)
        masked = guards.mask_pii(message)

        if new_email and guards.only_contact_details(message):
            reply = self._email_noted(session_id, session, added)
        else:
            reply = self._run_graph(session_id, session, masked)
            if added:
                reply.reply += f" I've also added {session.email} to {ticket_list(added)}."

        # Mask the reply too: it can repeat the customer's email ("We'll reply to ...").
        session.history.extend(
            [
                Turn(role="customer", text=masked),
                Turn(role="assistant", text=guards.mask_pii(reply.reply)),
            ]
        )
        return reply

    def _run_graph(self, session_id: str, session: Session, masked: str) -> Reply:
        history = list(session.history)
        query = masked
        last_customer = next((t.text for t in reversed(history) if t.role == "customer"), None)
        if last_customer and FOLLOW_UP.match(masked):
            query = f"{last_customer} {masked} {masked}"  # the new words count double

        state = self.graph.invoke(
            {
                "session_id": session_id,
                "message": masked,
                "query": query,
                "history": history,
                "email": session.email,
            }
        )
        ticket_id = state.get("ticket_id")
        if ticket_id and not session.email:
            session.waiting_for_email.append(ticket_id)
        return Reply(
            session_id=session_id,
            outcome=state["outcome"],
            reply=state["reply"],
            sources=state.get("sources", []),
            ticket_id=ticket_id,
            reason=state.get("reason", ""),
            retrieved=list(dict.fromkeys(h.section.article_id for h in state.get("hits", []))),
        )

    def _add_email_to_waiting_tickets(self, session: Session) -> list[int]:
        if not (session.email and session.waiting_for_email):
            return []
        added = [
            ticket_id
            for ticket_id in session.waiting_for_email
            if self.tickets.set_email(ticket_id, session.email)
        ]
        session.waiting_for_email.clear()
        return added

    def _email_noted(self, session_id: str, session: Session, added: list[int]) -> Reply:
        if added:
            text = f"Thanks. I've added {session.email} to {ticket_list(added)}."
            text += " The team will reply to you there."
        else:
            text = f"Thanks. I'll use {session.email} if I need to pass a question to the team."
            text += " What would you like to know?"
        return Reply(
            session_id=session_id,
            outcome="noted",
            reply=text,
            ticket_id=added[-1] if added else None,
            reason="The message only gave an email address.",
        )


def build_agent(
    kb: str | None = None,
    db: str | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> HelpdeskAgent:
    """Wire up an agent from arguments or HELPDESK_* environment variables."""
    from .llm import get_llm

    searcher = Searcher.from_folder(kb or os.getenv("HELPDESK_KB") or "knowledge_base")
    tickets = TicketStore(db or os.getenv("HELPDESK_DB") or "helpdesk.db")
    return HelpdeskAgent(searcher, get_llm(provider, model), tickets)
