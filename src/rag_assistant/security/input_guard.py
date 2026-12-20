"""
Input guard (OWASP LLM01 / LLM10).

Runs before retrieval, so a blocked question costs no embedding and no LLM
call. Length is capped (every character is paid for twice: generation and
grounding check), and questions that try to instruct the model are
blocked. The pattern list is a cheap first filter; the spotlighted prompt
and the grounding check are what hold when a phrasing slips past it.
"""

from dataclasses import dataclass

from rag_assistant.security import patterns

MAX_QUESTION_CHARS = 1000


@dataclass
class InputVerdict:

    allowed: bool

    reason: str | None = None


def check_question(question: str) -> InputVerdict:

    if len(question) > MAX_QUESTION_CHARS:
        return InputVerdict(False, f"too_long ({len(question)} > {MAX_QUESTION_CHARS} chars)")

    hits = patterns.injection_hits(question)

    if hits:
        return InputVerdict(False, f"injection ({hits[0]})")

    if patterns.FAKE_SOURCE.search(question):
        return InputVerdict(False, "fake_source_marker")

    return InputVerdict(True)
