"""Simple guardrails, all in plain code: masking, human requests and input limits."""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque

MAX_MESSAGE_CHARS = 1000

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Seven or more digits, allowing spaces, dots, dashes, brackets and a leading +.
PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{5,}\d(?!\w)")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

HUMAN_REQUEST = re.compile(
    r"\b("
    r"(talk|speak|chat)\s+(to|with)\s+(a|an|the|some)?\s*(real\s+)?"
    r"(human|person|agent|someone|somebody|representative|operator)"
    r"|(real|live)\s+(human|person|agent)"
    r"|human\s+(please|agent|support)"
    r"|agent\s+please"
    r"|customer\s+service\s+(rep|representative)"
    r")\b",
    re.IGNORECASE,
)


class InputError(ValueError):
    """The message can't be processed. The text is safe to show to the customer."""


class MessageTooLong(InputError):
    pass


class RateLimited(InputError):
    pass


def mask_pii(text: str) -> str:
    """Hide emails and phone numbers before text goes to a model."""
    text = EMAIL.sub("[email]", text)
    return PHONE.sub(_mask_phone, text)


def _mask_phone(match: re.Match[str]) -> str:
    text = match[0]
    if sum(c.isdigit() for c in text) < 7 or DATE.fullmatch(text):
        return text
    return "[phone]"


def find_email(text: str) -> str | None:
    match = EMAIL.search(text)
    return match[0] if match else None


def wants_human(text: str) -> bool:
    return bool(HUMAN_REQUEST.search(text))


def check_message(text: str) -> str:
    """Return the cleaned message, or raise InputError."""
    text = text.strip()
    if not text:
        raise InputError("Please type a question.")
    if len(text) > MAX_MESSAGE_CHARS:
        raise MessageTooLong(f"Please keep your message under {MAX_MESSAGE_CHARS} characters.")
    return text


class RateLimiter:
    """At most `limit` messages per `window` seconds for each session, kept in memory."""

    def __init__(self, limit: int = 10, window: float = 60.0) -> None:
        self.limit = limit
        self.window = window
        self._seen: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        seen = self._seen[key]
        while seen and now - seen[0] >= self.window:
            seen.popleft()
        if len(seen) >= self.limit:
            raise RateLimited("You're sending messages too quickly. Please wait a minute.")
        seen.append(now)
