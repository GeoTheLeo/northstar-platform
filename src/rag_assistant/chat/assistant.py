"""
NorthStar Knowledge Assistant.

Routes user questions to the appropriate retrieval
or executive briefing workflow.
"""

import time

from rag_assistant.chat.answer_generator import (
    STATUS_BLOCKED_INPUT,
    AnswerResult,
    _add_usage,
    answer_question,
    format_answer,
    top_score,
)
from rag_assistant.chat.copilot import (
    generate_executive_brief,
)
from rag_assistant.ingestion.document_loader import (
    load_live_metrics_chunk,
)
from rag_assistant.observability.tracing import get_tracer
from rag_assistant.chat.query_translation import retrieval_query
from rag_assistant.security.input_guard import MAX_QUESTION_CHARS, check_question
from rag_assistant.retrieval.retriever import (
    get_index,
)
from rag_assistant.vectorstore.qdrant_store import KnowledgeIndex

BRIEFING_TRIGGERS = (
    "executive briefing",
    "executive summary",
    "platform status",
)


def answer_with_rag(
    question: str,
    index: KnowledgeIndex | None = None,
    include_live_metrics: bool = True,
    top_k: int = 3,
) -> AnswerResult:
    """
    Retrieve, generate, and verify one answer inside a single trace.
    """

    index = index or get_index()

    with get_tracer().start_as_current_span("rag.ask") as root:

        started = time.perf_counter()

        root.set_attribute("northstar.rag.question_chars", len(question))

        # Input guard first: a blocked question costs no retrieval or LLM call.
        verdict = check_question(question)

        if not verdict.allowed:

            result = AnswerResult(
                status=STATUS_BLOCKED_INPUT,
                answer=(
                    "I can only answer questions about the NorthStar platform, asked "
                    f"in plain words and under {MAX_QUESTION_CHARS} characters."
                ),
                results=[],
            )

            result.latency_ms = round((time.perf_counter() - started) * 1000, 1)
            result.trace_id = format(root.get_span_context().trace_id, "032x")

            root.set_attribute("northstar.rag.status", result.status)
            root.set_attribute("northstar.security.blocked_reason", verdict.reason)

            return result

        if include_live_metrics:
            index.upsert([load_live_metrics_chunk()])

        # Non-English questions are searched with an English translation;
        # generation still sees the original and answers in its language.
        search_query, translation = retrieval_query(question)

        with get_tracer().start_as_current_span("rag.retrieve") as span:

            results = index.search(search_query, top_k=top_k)

            span.set_attribute("db.system.name", index.backend)
            span.set_attribute("db.collection.name", index.collection)
            span.set_attribute("northstar.rag.top_k", top_k)
            span.set_attribute("northstar.rag.retrieval_mode", index.default_mode)
            span.set_attribute("northstar.rag.rerank", index.default_rerank)
            span.set_attribute("northstar.rag.top_score", top_score(results) or 0.0)
            span.set_attribute(
                "northstar.rag.retrieved_documents",
                [r["document"] for r in results],
            )

        result = answer_question(question, results)

        if translation is not None:
            _add_usage(result, translation)

        result.latency_ms = round((time.perf_counter() - started) * 1000, 1)
        result.trace_id = format(root.get_span_context().trace_id, "032x")

        root.set_attribute("northstar.rag.status", result.status)
        root.set_attribute("northstar.llm.total_cost_usd", result.cost_usd)
        root.set_attribute("gen_ai.usage.input_tokens", result.input_tokens)
        root.set_attribute("gen_ai.usage.output_tokens", result.output_tokens)

        return result


def ask_assistant(question: str) -> str:
    """
    Answer a user question using either the executive
    copilot or the RAG pipeline.
    """

    question_lower = question.lower()

    if any(trigger in question_lower for trigger in BRIEFING_TRIGGERS):
        return generate_executive_brief()

    return format_answer(answer_with_rag(question))
