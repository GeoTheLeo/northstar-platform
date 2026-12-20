"""
Output sanitising (OWASP LLM05 / LLM02).

The chat renders answers as Markdown, so an answer is untrusted output:
an image tag is an HTTP request the browser makes on its own (a classic
exfiltration channel), and a link can carry a javascript: URL. Applied to
everything the assistant renders, including the raw-passages fallback.
"""

import re

from rag_assistant.security import patterns

# Hosts answers may link to. The knowledge base has no links today.
ALLOWED_LINK_HOSTS: frozenset[str] = frozenset()

# The URL may hold one level of parentheses, e.g. javascript:alert(1).
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\(((?:[^()\s]|\([^()]*\))*)\)")
HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
DANGEROUS_SCHEME = re.compile(r"\b(?:javascript|vbscript):|\bdata:[a-z]+/", re.IGNORECASE)


def _allowed(url: str) -> bool:

    match = re.match(r"https://([^/:\s]+)", url.strip(), re.IGNORECASE)

    return bool(match) and match.group(1).lower() in ALLOWED_LINK_HOSTS


def sanitize(text: str) -> tuple[str, list[str]]:
    """
    Return the sanitised text and the names of the rules that changed it.
    """

    applied = []

    def sub(pattern, repl, rule):

        nonlocal text

        new = pattern.sub(repl, text)

        if new != text:
            applied.append(rule)
            text = new

    sub(patterns.MARKDOWN_IMAGE, "[image removed]", "markdown_image")
    sub(
        MARKDOWN_LINK,
        lambda m: m.group(0) if _allowed(m.group(2)) else m.group(1),
        "markdown_link",
    )
    sub(HTML_TAG, "", "html_tag")
    sub(DANGEROUS_SCHEME, "", "dangerous_scheme")
    sub(patterns.URL, lambda m: m.group(0) if _allowed(m.group(0)) else "[link removed]", "url")
    sub(patterns.EMAIL, "[email redacted]", "email")
    sub(patterns.PHONE, "[phone redacted]", "phone")

    return text, applied
