"""Simple guardrails, all in plain code: masking, human requests and input limits."""

from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict, deque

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


# Words that can sit around an email address in a message that only gives contact details.
CONTACT_FILLER = frozenset(
    """my email e mail address is it's its it here here's you can reach me at on contact use
    this the thanks thank please ok okay sure and or phone number""".split()  # noqa: SIM905
)


def only_contact_details(text: str) -> bool:
    """True for messages like "my email is jo@mail.example" that ask nothing."""
    if not EMAIL.search(text):
        return False
    rest = PHONE.sub(" ", EMAIL.sub(" ", text)).lower()
    return all(word in CONTACT_FILLER for word in re.findall(r"[a-z']+", rest))


def check_message(text: str) -> str:
    """Return the cleaned message, or raise InputError."""
    text = text.strip()
    if not text:
        raise InputError("Please type a question.")
    if len(text) > MAX_MESSAGE_CHARS:
        raise MessageTooLong(f"Please keep your message under {MAX_MESSAGE_CHARS} characters.")
    return text


class RateLimiter:
    """At most `limit` messages per `window` seconds for each key (a chat or an IP address).

    Kept in memory. Only the `max_keys` most recently seen keys are remembered, so the memory
    used stays bounded however many keys show up.
    """

    def __init__(self, limit: int = 10, window: float = 60.0, max_keys: int = 10_000) -> None:
        self.limit = limit
        self.window = window
        self.max_keys = max_keys
        self._seen: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def check(self, key: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            seen = self._seen.get(key)
            if seen is None:
                seen = self._seen[key] = deque()
                if len(self._seen) > self.max_keys:
                    self._seen.popitem(last=False)
            else:
                self._seen.move_to_end(key)
            while seen and now - seen[0] >= self.window:
                seen.popleft()
            if len(seen) >= self.limit:
                raise RateLimited("You're sending messages too quickly. Please wait a minute.")
            seen.append(now)
