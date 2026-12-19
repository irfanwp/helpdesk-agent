"""Run the 25-question eval and write evals/results.md.

    uv run python evals/run.py                      # fake LLM, no API key
    uv run python evals/run.py --llm anthropic      # needs ANTHROPIC_API_KEY
    uv run python evals/run.py --min-correct 0.8    # exit 1 if the score is lower (used in CI)

Each question runs in a fresh chat. A question is correct when the agent answers and cites the
expected article, or hands off when the expected result is "handoff".
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from helpdesk_agent.graph import HelpdeskAgent
from helpdesk_agent.guards import RateLimiter
from helpdesk_agent.llm import get_llm
from helpdesk_agent.search import Searcher
from helpdesk_agent.tickets import TicketStore

ROOT = Path(__file__).resolve().parent.parent


def run(provider: str | None, model: str | None) -> tuple[list[dict], str]:
    llm = get_llm(provider, model)
    agent = HelpdeskAgent(
        Searcher.from_folder(ROOT / "knowledge_base"),
        llm,
        TicketStore(":memory:"),
        rate_limiter=RateLimiter(limit=10_000),
    )
    label = llm.name + (f" ({llm.model})" if hasattr(llm, "model") else "")
    rows = []
    lines = (ROOT / "evals" / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    for line in lines:
        case = json.loads(line)
        start = time.perf_counter()
        reply = agent.ask(case["question"], session_id=f"eval-{case['id']}")
        seconds = time.perf_counter() - start
        cited = [s["id"] for s in reply.sources]
        expected = case["expected"]
        if expected == "handoff":
            correct = reply.outcome == "handed_off"
        else:
            correct = reply.outcome == "answered" and expected in cited
        rows.append(
            {
                **case,
                "outcome": reply.outcome,
                "cited": cited,
                "retrieved": reply.retrieved,
                "reason": reply.reason,
                "correct": correct,
                "seconds": seconds,
            }
        )
    return rows, label


def summarize(rows: list[dict]) -> dict[str, tuple[int, int]]:
    answerable = [r for r in rows if r["expected"] != "handoff"]
    handoffs = [r for r in rows if r["expected"] == "handoff"]
    return {
        "Correct overall": (sum(r["correct"] for r in rows), len(rows)),
        "Answerable: answered with the right source": (
            sum(r["correct"] for r in answerable),
            len(answerable),
        ),
        "Should hand off: handed off": (sum(r["correct"] for r in handoffs), len(handoffs)),
        "Wrong answers (answered when it should hand off, or cited the wrong article)": (
            sum(r["outcome"] == "answered" and not r["correct"] for r in rows),
            len(rows),
        ),
        "Search: right article ranked first": (
            sum(bool(r["retrieved"]) and r["retrieved"][0] == r["expected"] for r in answerable),
            len(answerable),
        ),
        "Search: right article in the top 4 sections": (
            sum(r["expected"] in r["retrieved"] for r in answerable),
            len(answerable),
        ),
    }


def to_markdown(rows: list[dict], label: str) -> str:
    out = [f"# Eval results: {label}", ""]
    out += ["| Metric | Result |", "|---|---|"]
    for name, (hits, total) in summarize(rows).items():
        out.append(f"| {name} | {hits}/{total} ({hits / total:.0%}) |")
    avg = sum(r["seconds"] for r in rows) / len(rows)
    out += [f"| Average time per question | {avg:.2f} s |", ""]
    out += ["| # | Question | Expected | Outcome | Cited | OK |", "|---|---|---|---|---|---|"]
    for r in rows:
        out.append(
            f"| {r['id']} | {r['question']} | {r['expected']} | {r['outcome']} | "
            f"{', '.join(r['cited']) or '-'} | {'yes' if r['correct'] else '**no**'} |"
        )
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--llm", help="fake, openai or anthropic (default: $HELPDESK_LLM or fake)")
    parser.add_argument("--model")
    parser.add_argument("--out", default=str(ROOT / "evals" / "results.md"))
    parser.add_argument("--min-correct", type=float, default=0.0)
    args = parser.parse_args()

    rows, label = run(args.llm, args.model)
    report = to_markdown(rows, label)
    Path(args.out).write_text(report, encoding="utf-8", newline="\n")
    print(report)

    hits, total = summarize(rows)["Correct overall"]
    if hits / total < args.min_correct:
        print(f"Score {hits}/{total} is below --min-correct {args.min_correct}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
