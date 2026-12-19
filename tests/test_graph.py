import pytest

from helpdesk_agent.guards import MessageTooLong, RateLimited, RateLimiter
from helpdesk_agent.llm import Answer, FakeLLM


class StubLLM:
    """Returns a fixed answer and records what it was sent."""

    name = "stub"

    def __init__(self, answer: Answer | None = None) -> None:
        self.fixed = answer
        self.calls: list[tuple[str, list, list]] = []

    def answer(self, question, sections, history) -> Answer:
        self.calls.append((question, sections, history))
        if self.fixed is None:
            return FakeLLM().answer(question, sections, history)
        return self.fixed


def test_answers_with_sources(make_agent) -> None:
    reply = make_agent().ask("When will I get my refund?")
    assert reply.outcome == "answered"
    assert reply.sources == [{"id": "refunds", "title": "Refunds"}]
    assert reply.ticket_id is None


def test_human_request_hands_off_without_calling_the_model(make_agent, tickets) -> None:
    llm = StubLLM()
    reply = make_agent(llm).ask("Can I talk to a human please?")
    assert reply.outcome == "handed_off"
    assert llm.calls == []
    assert tickets.get(reply.ticket_id).reason == "The customer asked for a person."


def test_uncovered_question_hands_off(make_agent) -> None:
    llm = StubLLM()
    reply = make_agent(llm).ask("Who is your CEO?")
    assert reply.outcome == "handed_off"
    assert "ticket #1" in reply.reply
    assert llm.calls == []


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (Answer(answer="Yes.", cited_ids=[], confident=True), "didn't cite"),
        (Answer(answer="Yes.", cited_ids=["made-up"], confident=True), "wasn't retrieved"),
        (Answer(answer="Maybe.", cited_ids=["refunds"], confident=False), "wasn't confident"),
        (Answer(answer=" ", cited_ids=["refunds"], confident=True), "didn't cite"),
    ],
)
def test_check_node_hands_off_bad_answers(make_agent, answer, reason) -> None:
    reply = make_agent(StubLLM(answer)).ask("When will I get my refund?")
    assert reply.outcome == "handed_off"
    assert reason in reply.reason


def test_personal_data_is_masked_but_email_kept_on_ticket(make_agent, tickets) -> None:
    llm = StubLLM()
    agent = make_agent(llm)
    agent.ask("When will I get my refund? I'm jo@mail.example, phone 555 010 2030")
    question, _, _ = llm.calls[0]
    assert "jo@mail.example" not in question and "555" not in question
    assert "[email]" in question and "[phone]" in question

    reply = agent.ask("I want to talk to a person, jo@mail.example")
    ticket = tickets.get(reply.ticket_id)
    assert ticket.email == "jo@mail.example"
    assert "jo@mail.example" not in ticket.question
    assert "We'll reply to jo@mail.example" in reply.reply


def test_follow_up_is_searched_with_the_previous_question(make_agent) -> None:
    agent = make_agent()
    agent.ask("How long does international delivery take?", session_id="s")
    reply = agent.ask("and for EU orders?", session_id="s")
    assert reply.outcome == "answered"
    assert reply.sources[0]["id"] == "international-shipping"


def test_history_is_kept_per_session(make_agent) -> None:
    llm = StubLLM()
    agent = make_agent(llm)
    agent.ask("When will I get my refund?", session_id="a")
    agent.ask("How do I reset my password?", session_id="a")
    agent.ask("How do I reset my password?", session_id="b")
    assert [t.role for t in llm.calls[1][2]] == ["customer", "assistant"]
    assert llm.calls[2][2] == []


def test_input_limits(make_agent) -> None:
    agent = make_agent(rate_limiter=RateLimiter(limit=1))
    with pytest.raises(MessageTooLong):
        agent.ask("x" * 5000, session_id="s")
    agent.ask("When will I get my refund?", session_id="s")
    with pytest.raises(RateLimited):
        agent.ask("When will I get my refund?", session_id="s")


def test_ticket_summary_shows_the_earlier_conversation(make_agent, tickets) -> None:
    agent = make_agent()
    first = agent.ask("Who is your CEO?", session_id="s")
    assert tickets.get(first.ticket_id).summary == "First message in this chat."
    second = agent.ask("Do you offer wholesale prices?", session_id="s")
    summary = tickets.get(second.ticket_id).summary
    assert summary.startswith("customer: Who is your CEO?\nassistant: I couldn't find")
