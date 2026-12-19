import pytest

from helpdesk_agent import guards


def test_mask_pii_hides_emails_and_phones() -> None:
    text = "I'm jo.smith+shop@mail.example, call me on +1 (555) 010-2030."
    assert guards.mask_pii(text) == "I'm [email], call me on [phone]."


def test_mask_pii_keeps_short_numbers_and_prices() -> None:
    text = "Order 12345 cost $19.95 on 2026-12-01"
    assert guards.mask_pii(text) == text


def test_find_email() -> None:
    assert guards.find_email("reach me at a.b@c.example please") == "a.b@c.example"
    assert guards.find_email("no email here") is None


@pytest.mark.parametrize(
    "text",
    [
        "Can I talk to a human?",
        "I want to speak with a real person",
        "agent please",
        "Let me chat to someone",
        "I need a live agent",
    ],
)
def test_wants_human(text: str) -> None:
    assert guards.wants_human(text)


@pytest.mark.parametrize(
    "text",
    ["How long do returns take?", "Is a person needed to sign for delivery?", "Who is my agent?"],
)
def test_does_not_want_human(text: str) -> None:
    assert not guards.wants_human(text)


def test_check_message_limits() -> None:
    assert guards.check_message("  hi  ") == "hi"
    with pytest.raises(guards.InputError):
        guards.check_message("   ")
    with pytest.raises(guards.MessageTooLong):
        guards.check_message("x" * (guards.MAX_MESSAGE_CHARS + 1))


def test_rate_limiter() -> None:
    limiter = guards.RateLimiter(limit=2, window=60)
    limiter.check("s", now=0)
    limiter.check("s", now=1)
    with pytest.raises(guards.RateLimited):
        limiter.check("s", now=2)
    limiter.check("other", now=2)  # other sessions aren't affected
    limiter.check("s", now=61)  # the window has moved on
