"""The agent: a four-node LangGraph graph plus a small wrapper that keeps chat history.

    retrieve -> answer -> check -> (reply with sources)
        \\                   \\
         +-------------------+--> handoff -> (reply with ticket number)
"""

from __future__ import annotations

import os
import re
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from . import guards
from .llm import LLM, Answer, Turn
from .search import Hit, Searcher
from .tickets import TicketStore

MIN_SCORE = 2.5  # top BM25 score below this means the articles don't cover the question
TOP_K = 4
HISTORY_TURNS = 6  # customer + assistant messages kept per session
# "and for EU orders?" is searched together with the customer's previous message.
FOLLOW_UP = re.compile(r"^\s*(and|but|also|what about|how about|same for|what if)\b", re.I)

Outcome = Literal["answered", "handed_off"]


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
            else "Add your email address so we can reply to you."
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
    """A short summary for staff, built in code: the recent conversation and the reason."""
    lines = [f"{t.role}: {t.text}" for t in state.get("history", [])[-2:]]
    lines.append(f"customer: {state['message']}")
    lines.append(f"Why handed off: {state['reason']}")
    return "\n".join(line if len(line) <= 300 else line[:297] + "..." for line in lines)


@dataclass
class Reply:
    session_id: str
    outcome: Outcome
    reply: str
    sources: list[dict] = field(default_factory=list)
    ticket_id: int | None = None
    reason: str = ""
    retrieved: list[str] = field(default_factory=list)  # article IDs, best first


class HelpdeskAgent:
    """Runs the graph, with per-session history, input limits and a rate limit."""

    def __init__(
        self,
        searcher: Searcher,
        llm: LLM,
        tickets: TicketStore,
        rate_limiter: guards.RateLimiter | None = None,
        min_score: float = MIN_SCORE,
    ) -> None:
        self.llm = llm
        self.tickets = tickets
        self.rate_limiter = rate_limiter or guards.RateLimiter()
        self.graph = build_graph(searcher, llm, tickets, min_score)
        self._history: dict[str, deque[Turn]] = defaultdict(lambda: deque(maxlen=HISTORY_TURNS))

    def ask(self, message: str, session_id: str | None = None, email: str | None = None) -> Reply:
        session_id = session_id or uuid.uuid4().hex
        message = guards.check_message(message)
        self.rate_limiter.check(session_id)

        email = email or guards.find_email(message)
        masked = guards.mask_pii(message)
        history = list(self._history[session_id])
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
                "email": email,
            }
        )

        self._history[session_id].extend(
            [Turn(role="customer", text=masked), Turn(role="assistant", text=state["reply"])]
        )
        return Reply(
            session_id=session_id,
            outcome=state["outcome"],
            reply=state["reply"],
            sources=state.get("sources", []),
            ticket_id=state.get("ticket_id"),
            reason=state.get("reason", ""),
            retrieved=list(dict.fromkeys(h.section.article_id for h in state.get("hits", []))),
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
