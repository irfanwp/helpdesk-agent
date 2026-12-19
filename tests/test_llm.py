import pytest

from helpdesk_agent.llm import FakeLLM, Turn, build_prompt, get_llm
from helpdesk_agent.search import Searcher


def test_fake_llm_answers_from_top_section(searcher: Searcher) -> None:
    sections = [h.section for h in searcher.search("When will I get my refund?")]
    answer = FakeLLM().answer("When will I get my refund?", sections, [])
    assert answer.cited_ids == ["refunds"]
    assert answer.confident
    assert "3 business days" in answer.answer


def test_fake_llm_is_not_confident_when_words_are_missing(searcher: Searcher) -> None:
    sections = [h.section for h in searcher.search("refund")]
    answer = FakeLLM().answer(
        "Can I get a refund paid in bitcoin to my moon base wallet?", sections, []
    )
    assert not answer.confident


def test_fake_llm_with_no_sections() -> None:
    answer = FakeLLM().answer("anything", [], [])
    assert answer.cited_ids == [] and not answer.confident


def test_build_prompt_contains_articles_history_and_question(searcher: Searcher) -> None:
    sections = [h.section for h in searcher.search("refund", k=2)]
    prompt = build_prompt("When?", sections, [Turn(role="customer", text="Hi")])
    assert 'id="refunds"' in prompt
    assert "customer: Hi" in prompt
    assert prompt.endswith("<question>When?</question>")


def test_get_llm_defaults_to_fake(monkeypatch) -> None:
    monkeypatch.delenv("HELPDESK_LLM", raising=False)
    assert get_llm().name == "fake"


def test_get_llm_rejects_unknown_provider() -> None:
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        get_llm("nope")
