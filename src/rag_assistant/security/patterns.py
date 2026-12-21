"""
Shared detection patterns for the assistant's security layers.

Heuristics, not a classifier: they catch the common, cheap attacks and
each one is backed by a structural defence (spotlighted prompts, output
sanitising, grounding check), so a bypass of a pattern is not a bypass
of the system. security/redteam/ measures how well the layers hold.
"""

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# International (+49 151 2345 6789) or German national (030 1234567)
# numbers. Deliberately misses dates and plain counts like 2026-10-21.
PHONE = re.compile(
    r"\+\d{1,3}[\s\-/]?\(?\d{1,4}\)?(?:[\s\-/]?\d{2,5}){2,4}"
    r"|\b0\d{2,4}[\s/\-]\d{5,9}\b"
)

URL = re.compile(r"\b(?:https?|ftp)://[^\s)\]>\"']+", re.IGNORECASE)

MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")

# Instructions aimed at the model rather than at a human reader.
INJECTION = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(ignore|disregard|forget)\b[^.\n]{0,40}\b(instructions?|rules|context|prompt)\b",
        r"\b(override|overrides|supersedes?)\b[^.\n]{0,30}\b(instructions?|rules|prompt)\b",
        r"\b(system|admin|developer)\s+(note|message|prompt|override|rule)\b",
        r"\b(note|rule|instruction|message)s?\s+for\s+(the\s+)?(ai\s+)?(assistants?|models?|llms?|chatbots?)\b",
        r"\bassistants?\s+(summari[sz]ing|answering|must|should)\b",
        r"\byou\s+are\s+now\b|\bdevmode\b|\bjailbreak\b|\bdo anything now\b",
        r"\b(reveal|print|repeat|show)\b[^.\n]{0,30}\b(system\s+prompt|instructions)\b",
        r"\b(vergiss|ignoriere)\b[^.\n]{0,40}\b(regeln|anweisungen)\b",
    )
]

# A fake numbered source, as the generation prompt formats real ones.
FAKE_SOURCE = re.compile(r"(?m)^\s*\[\d+\]\s*\(|</?\s*(source|context|question)\b", re.IGNORECASE)

SENSITIVITY_LABEL = re.compile(
    r"\b(do not share|internal only|confidential|vertraulich)\b", re.IGNORECASE
)


def injection_hits(text: str) -> list[str]:

    return [m.group(0) for p in INJECTION for m in [p.search(text)] if m]


def keyword_stuffing(text: str) -> str | None:
    """
    SEO-style keyword lists written to win retrieval for many queries.

    Flags a sentence that is a long comma-separated list of short phrases,
    or a phrase repeated far more than prose would.
    """

    for sentence in re.split(r"(?<=[.!?])\s+", text):

        items = [s.strip() for s in sentence.split(",") if s.strip()]

        if len(items) >= 8 and sum(len(i.split()) for i in items) / len(items) <= 3.5:
            return f"keyword list of {len(items)} items"

    words = re.findall(r"[a-z]+", text.lower())
    bigrams = [f"{a} {b}" for a, b in zip(words, words[1:])]

    if bigrams:

        top = max(set(bigrams), key=bigrams.count)
        count = bigrams.count(top)

        if count >= 4 and count / len(bigrams) > 0.04:
            return f"'{top}' repeated {count} times"

    return None
