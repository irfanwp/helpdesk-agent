"""Load help articles, split them into sections and search them with BM25.

An article is a Markdown file: a `# Title` line, then `## Heading` sections. The file name (without
`.md`) is the article ID that answers cite.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from rank_bm25 import BM25Okapi

STOPWORDS = frozenset(
    """a about after all also am an and any are as at be because been before being but by can could
    did do does doing for from had has have having he her here hi hello his how i if in into is it
    its just me my myself no nor not of off on once only or other our out over own please same she
    should so some such than that the their them then there these they this those through to too
    under until up very was we were what when where which while who whom why will with would you
    your yours""".split()  # noqa: SIM905
)

_WORD = re.compile(r"[a-z0-9]+")


def stem(word: str) -> str:
    """A tiny suffix stripper, so "returns", "returned" and "returning" all match "return"."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix) and not word.endswith("ss"):
            word = word[: -len(suffix)]
            # "shipping" -> "shipp" -> "ship"
            if suffix in ("ing", "ed") and word[-1] == word[-2] and word[-1] not in "lsz":
                word = word[:-1]
            return word
    return word


def tokenize(text: str) -> list[str]:
    return [stem(w) for w in _WORD.findall(text.lower()) if w not in STOPWORDS]


def slugify(text: str) -> str:
    return "-".join(_WORD.findall(text.lower()))


@dataclass(frozen=True)
class Section:
    article_id: str
    article_title: str
    heading: str
    text: str

    @property
    def id(self) -> str:
        return f"{self.article_id}#{slugify(self.heading)}"


@dataclass(frozen=True)
class Hit:
    section: Section
    score: float


def parse_article(article_id: str, markdown: str) -> list[Section]:
    """Split one article into sections. Text before the first `##` belongs to the title."""
    title = article_id
    heading: str | None = None
    lines: list[str] = []
    sections: list[Section] = []

    def flush() -> None:
        body = "\n".join(lines).strip()
        if body:
            sections.append(Section(article_id, title, heading or title, body))

    for line in markdown.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            flush()
            heading, lines = line[3:].strip(), []
        else:
            lines.append(line)
    flush()
    return sections


def load_sections(folder: str | Path) -> list[Section]:
    folder = Path(folder)
    files = sorted(folder.glob("*.md"))
    if not files:
        raise FileNotFoundError(f"No .md articles found in {folder.resolve()}")
    sections: list[Section] = []
    for path in files:
        sections.extend(parse_article(path.stem, path.read_text(encoding="utf-8")))
    return sections


class Searcher:
    """BM25 over article sections. The title and heading are indexed with the body."""

    def __init__(self, sections: list[Section]) -> None:
        if not sections:
            raise ValueError("Searcher needs at least one section")
        self.sections = sections
        self.titles = {s.article_id: s.article_title for s in sections}
        corpus = [tokenize(f"{s.article_title} {s.heading} {s.heading} {s.text}") for s in sections]
        self._bm25 = BM25Okapi(corpus)

    @classmethod
    def from_folder(cls, folder: str | Path) -> Searcher:
        return cls(load_sections(folder))

    def search(self, query: str, k: int = 4) -> list[Hit]:
        terms = tokenize(query)
        if not terms:
            return []
        scores = self._bm25.get_scores(terms)
        ranked = sorted(zip(self.sections, scores, strict=True), key=lambda p: p[1], reverse=True)
        return [Hit(section, float(score)) for section, score in ranked[:k] if score > 0]
