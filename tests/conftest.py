from pathlib import Path

import pytest

from helpdesk_agent.graph import HelpdeskAgent
from helpdesk_agent.guards import RateLimiter
from helpdesk_agent.llm import FakeLLM
from helpdesk_agent.search import Searcher
from helpdesk_agent.tickets import TicketStore

KB = Path(__file__).resolve().parent.parent / "knowledge_base"


@pytest.fixture(scope="session")
def searcher() -> Searcher:
    return Searcher.from_folder(KB)


@pytest.fixture
def tickets() -> TicketStore:
    store = TicketStore(":memory:")
    yield store
    store.close()


@pytest.fixture
def make_agent(searcher, tickets):
    def make(llm=None, **kwargs) -> HelpdeskAgent:
        kwargs.setdefault("rate_limiter", RateLimiter(limit=1000))
        return HelpdeskAgent(searcher, llm or FakeLLM(), tickets, **kwargs)

    return make
