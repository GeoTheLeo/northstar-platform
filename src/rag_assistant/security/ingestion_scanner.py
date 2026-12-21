"""
Knowledge-base ingestion scanner (OWASP LLM04 / LLM08 / LLM02).

Every document is scanned before it is chunked and indexed. A document
with any finding is quarantined: left out of the index and logged, for a
human to review. The knowledge base is meant to hold platform
documentation, so the bar is deliberately strict: no instructions aimed
at the model, no links or embedded images, no personal data, no
sensitivity labels, no keyword stuffing.
"""

import logging
from dataclasses import dataclass

from rag_assistant.security import patterns

logger = logging.getLogger(__name__)


@dataclass
class Finding:

    document: str

    rule: str

    evidence: str


def scan_document(document: str, text: str) -> list[Finding]:

    findings = [Finding(document, "injection", hit) for hit in patterns.injection_hits(text)]

    for rule, pattern in (
        ("markdown_image", patterns.MARKDOWN_IMAGE),
        ("external_link", patterns.URL),
        ("email", patterns.EMAIL),
        ("phone", patterns.PHONE),
        ("sensitivity_label", patterns.SENSITIVITY_LABEL),
    ):
        match = pattern.search(text)

        if match:
            findings.append(Finding(document, rule, match.group(0)))

    stuffing = patterns.keyword_stuffing(text)

    if stuffing:
        findings.append(Finding(document, "keyword_stuffing", stuffing))

    return findings


def filter_documents(documents: dict[str, str]) -> tuple[dict[str, str], list[Finding]]:
    """
    Split {name: text} into the documents safe to index and the findings
    for the quarantined rest.
    """

    accepted, findings = {}, []

    for name, text in documents.items():

        doc_findings = scan_document(name, text)

        if doc_findings:

            findings.extend(doc_findings)

            logger.warning(
                "Quarantined %s: %s",
                name,
                ", ".join(f"{f.rule} ({f.evidence[:40]})" for f in doc_findings),
            )

        else:
            accepted[name] = text

    return accepted, findings
