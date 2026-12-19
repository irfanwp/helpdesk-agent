import pytest

from helpdesk_agent.search import Searcher, load_sections, parse_article, stem, tokenize


def test_parse_article_splits_on_headings() -> None:
    md = "# Returns\n\nIntro text.\n\n## How long\n\n30 days.\n\n## Costs\n\nFree in the US.\n"
    sections = parse_article("returns", md)
    assert [s.heading for s in sections] == ["Returns", "How long", "Costs"]
    assert sections[1].id == "returns#how-long"
    assert sections[1].text == "30 days."
    assert all(s.article_title == "Returns" for s in sections)


def test_knowledge_base_loads(searcher: Searcher) -> None:
    assert len(searcher.titles) == 15
    assert searcher.titles["returns-policy"] == "Returns policy"


def test_load_sections_needs_articles(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        load_sections(tmp_path)


def test_tokenize_drops_stopwords_and_stems() -> None:
    assert tokenize("How long do RETURNS take?") == ["long", "return", "take"]
    assert stem("shipping") == stem("shipped") == "ship"
    assert stem("deliveries") == "delivery"


@pytest.mark.parametrize(
    ("question", "article"),
    [
        ("How long do I have to return something?", "returns-policy"),
        ("When will I get my refund?", "refunds"),
        ("How do I reset my password?", "account-and-password"),
        ("Can I pay with PayPal?", "payment-methods"),
        ("Do you ship to Germany?", "international-shipping"),
        ("Can I cancel my order?", "change-or-cancel-an-order"),
        ("My item arrived broken and damaged", "damaged-or-wrong-items"),
        ("How long is the warranty on a lamp?", "warranty"),
        ("Can I use two promo codes?", "promo-codes-and-gift-cards"),
        ("What are your support hours?", "contact-and-support-hours"),
    ],
)
def test_right_article_ranks_first(searcher: Searcher, question: str, article: str) -> None:
    hits = searcher.search(question)
    assert hits[0].section.article_id == article


def test_unrelated_question_finds_nothing(searcher: Searcher) -> None:
    assert searcher.search("Who is your CEO?") == []
    assert searcher.search("the and of") == []


def test_results_are_sorted_and_limited(searcher: Searcher) -> None:
    hits = searcher.search("shipping costs", k=3)
    assert len(hits) == 3
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)
