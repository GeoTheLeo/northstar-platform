from pathlib import Path

from rag_assistant.ingestion.chunker import (
    chunk_text,
)
from rag_assistant.security.document_approval import filter_approved
from rag_assistant.security.ingestion_scanner import filter_documents

DOCUMENTS_PATH = Path(__file__).resolve().parents[1] / "data" / "documents"

LIVE_METRICS_DOCUMENT = "NorthStar Live Platform Metrics"


def read_documents(documents_path: Path = DOCUMENTS_PATH) -> dict[str, str]:

    return {
        file_path.name: file_path.read_text(encoding="utf-8")
        for file_path in sorted(documents_path.glob("*.txt"))
    }


def chunk_documents(documents: dict[str, str]) -> list[dict]:

    chunks = []

    for name, content in documents.items():

        for index, chunk in enumerate(chunk_text(content)):

            chunks.append(
                {
                    "document": name,
                    "chunk_index": index,
                    "content": chunk,
                }
            )

    return chunks


def load_document_chunks(documents_path: Path = DOCUMENTS_PATH, scan: bool = True):
    """
    Chunk the static knowledge-base documents. These are indexed once in
    the vector store; live metrics are handled separately.

    Two ingestion controls run first (scan=False skips both, for tests and
    red-team ablations): only documents in the approved-documents manifest,
    with unchanged content, are indexed; and each passes the ingestion
    scanner. Anything else is logged and left out of the index.
    """

    documents = read_documents(documents_path)

    if scan:
        documents, _ = filter_approved(documents)
        documents, _ = filter_documents(documents)

    return chunk_documents(documents)


def load_live_metrics_chunk():
    """
    Current platform KPIs as a single chunk, refreshed on every question.
    """

    from rag_assistant.data.platform_context import (
        get_platform_context,
    )

    return {
        "document": LIVE_METRICS_DOCUMENT,
        "chunk_index": 0,
        "content": get_platform_context(),
    }


def load_documents():

    return load_document_chunks() + [load_live_metrics_chunk()]
