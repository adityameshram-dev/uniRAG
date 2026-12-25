"""
Step 9 — RAG service.

End-to-end orchestration of the retrieval + generation pipeline.

Flow
----
    Query -> embed -> search FAISS -> retrieve metadata -> filter (optional)
    -> re-rank (optional) -> build context -> build prompt -> LLM -> answer

Return shape
------------
::

    {
        "answer": "...",
        "sources": [...],
        "retrieved_chunks": [...],
        "timings": {...}  # optional diagnostic info
    }
"""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any

from apps.RAG.retrieval.context_builder import ContextBuilder
from apps.RAG.retrieval.exceptions import EmptyIndexError
from apps.RAG.retrieval.filters import apply_filters
from apps.RAG.retrieval.loader import IndexLoader, get_index_loader
from apps.RAG.retrieval.llm.ollama_client import OllamaClient, get_ollama_client
from apps.RAG.retrieval.metadata_retriever import MetadataRetriever
from apps.RAG.retrieval.prompt.prompt_builder import (
    PromptBuilder,
    answer_language_instruction,
    detect_response_language,
)
from apps.RAG.retrieval.query_embedder import generate_query_embedding
from apps.RAG.retrieval.reranker import RerankerPipeline, noop_reranker
from apps.RAG.retrieval.search import SimilaritySearcher

logger = logging.getLogger(__name__)

# The single, user-safe message returned whenever no answer can be grounded in
# the uploaded documents. This is the only text we ever show to the end user in
# the "no result" cases — it never leaks chat ids, vector ids, FAISS, embeddings
# or any other internal retrieval detail.
NO_RESULT_MESSAGE = "I can't find related content in the uploaded documents."
GENERATION_FAILURE_MESSAGE = (
    "I couldn't generate a reliable answer from the uploaded documents."
)


def _env_int(name: str, default: int, minimum: int) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except ValueError:
        logger.warning("Invalid integer for %s; using default %s.", name, default)
        return default


def _env_float(name: str, default: float, minimum: float) -> float:
    try:
        return max(minimum, float(os.getenv(name, str(default))))
    except ValueError:
        logger.warning("Invalid number for %s; using default %s.", name, default)
        return default


def _env_optional_bool(name: str, default: bool | None) -> bool | None:
    value = os.getenv(name)
    if value is None:
        return default
    value = value.strip().lower()
    if value in {"", "auto", "none"}:
        return None
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    logger.warning("Invalid boolean for %s; using default %s.", name, default)
    return default

# Substrings (lowercased) that identify an LLM "not found / cannot answer"
# response. These are matched against a normalized version of the model output.
# The "related content" variants are the most important because they match the
# canonical NO_RESULT_MESSAGE and its common rewrites (can't/cannot/couldn't).
_NO_ANSWER_PHRASES = (
    # "related content" / "relevant content" variants
    "can't find related content",
    "cannot find related content",
    "couldn't find related content",
    "could not find related content",
    "cannot find any related content",
    "can't find any related content",
    "no related content",
    "no relevant content",
    "related content was not found",
    "related content is not available",
    "relevant content was not found",
    "no content was found",
    # "answer" variants
    "cannot find the answer",
    "can't find the answer",
    "couldn't find the answer",
    "could not find the answer",
    "cannot find any answer",
    "unable to find the answer",
    # "information" variants
    "no relevant information was found",
    "no relevant information found",
    "couldn't find relevant information",
    "could not find relevant information",
    "the answer is not available",
    "answer is not available in the uploaded document",
    "not available in the uploaded document",
    "not present in the uploaded document",
    "not found in the uploaded document",
    "not found in the provided documents",
    "cannot answer this question",
    "i cannot answer",
    "i don't have enough information",
    # Hindi not-found variants (safety net)
    "अपलोड किए गए दस्तावेज़ों में संबंधित सामग्री नहीं मिल",
    "दस्तावेज़ में यह जानकारी उपलब्ध नहीं",
    "दस्तावेज़ में उत्तर नहीं मिल",
    "संबंधित जानकारी नहीं मिल",
    # Marathi not-found variants (safety net)
    "अपलोड केलेल्या दस्तऐवजांमध्ये संबंधित माहिती",
    "दस्तऐवजात उत्तर सापडले नाही",
    "संबंधित माहिती सापडली नाही",
)


def is_no_answer(text: str) -> bool:
    """Return True when an LLM reply indicates the answer was NOT found.

    This is deliberately a substring match on normalized text so that a
    variety of equivalent phrasings from different models are all treated as
    "not found". A missing/empty response is also treated as not found.

    As a robust fallback, any reply that is an exact (case/apostrophe-
    insensitive) rewrite of the canonical NO_RESULT_MESSAGE is also treated as
    not found.
    """
    if not text or not str(text).strip():
        return True
    normalized = re.sub(r"\s+", " ", str(text)).strip().lower()

    # Treat can't <-> cannot as equivalent so canonical rewrites are caught
    # even if the model picks a different contraction.
    normalized_variant = normalized.replace("can't", "cannot")
    canonical = re.sub(r"\s+", " ", NO_RESULT_MESSAGE).strip().lower()
    if normalized_variant == canonical.replace("can't", "cannot"):
        return True

    return any(phrase in normalized for phrase in _NO_ANSWER_PHRASES)


def _answer_validation_issue(answer: str, language: str) -> str | None:
    """Return a reason when generation is empty, incomplete, or clearly corrupted."""
    if not answer or not answer.strip():
        return "empty response"

    normalized = re.sub(r"\s+", " ", answer).strip().casefold()
    sentences = [
        sentence.strip(" \t\r\n\"'`")
        for sentence in re.split(r"(?<=[.!?।])\s+", normalized)
        if sentence.strip(" \t\r\n\"'`")
    ]
    if len(sentences) != len(set(sentences)):
        return "repeated sentence"

    tokens = re.findall(r"[a-z]+|[\u0900-\u097f]+", normalized)
    phrase_counts: dict[tuple[str, ...], int] = {}
    for start in range(max(0, len(tokens) - 3)):
        phrase = tuple(tokens[start:start + 4])
        phrase_counts[phrase] = phrase_counts.get(phrase, 0) + 1
        if phrase_counts[phrase] > 1:
            return "repeated phrase"

    if (
        re.search(r"(?:[,;:—-]|\.{2,}|…|\u094d)\s*$", normalized)
        or re.search(
            r"\b(?:and|or|but|because|with|although|while|if)\s*$"
            r"|(?:और|तथा|आणि|पण|कारण|परंतु)\s*$",
            normalized,
        )
    ):
        return "incomplete ending"

    words = set(tokens)
    marathi_hits = len(words & {
        "आहे", "आहेत", "आणि", "साठी", "त्यांचे", "त्यांच्या",
        "वृद्ध", "व्यक्तींना", "मिळतात", "करतात",
    })
    hindi_hits = len(words & {
        "है", "हैं", "और", "लिए", "उनके", "उनका", "अपने",
        "अपना", "बच्चों", "होता", "होती", "करते", "चाहिए",
        "जैसा", "जैसे", "कि", "में",
    })
    if language in {"mr", "hi"} and marathi_hits >= 2 and hindi_hits >= 2:
        return "Hindi and Marathi are mixed"

    romanized_hindi_hits = len(words & {
        "hai", "hain", "kya", "kaise", "mein", "aur", "nahi",
        "tha", "thi", "hota", "hoti", "karte", "karna", "chahiye",
        "ko", "ke", "saath",
    })
    romanized_marathi_hits = len(words & {
        "aahe", "ahet", "aani", "madhe", "sathi", "mala",
        "tumhi", "tyanna", "pahije",
    })
    if language == "hinglish" and romanized_hindi_hits < 2:
        return "Hinglish response has no clear Hindi component"
    if language == "mr_latn" and romanized_marathi_hits == 0:
        return "Romanized Marathi response has no clear Marathi component"
    if language == "en":
        devanagari_count = sum(bool(re.fullmatch(r"[\u0900-\u097f]+", word)) for word in tokens)
        latin_count = sum(bool(re.fullmatch(r"[a-z]+", word)) for word in tokens)
        if devanagari_count >= 2 and devanagari_count > latin_count:
            return "English response is predominantly in Devanagari"

    return None



@dataclass
class RAGConfig:
    """Configuration bundle for the RAG pipeline."""

    top_k: int = 5
    max_context_chars: int = 4000
    include_context_metadata: bool = True
    model: str = field(
        default_factory=lambda: os.getenv("UNIRAG_OLLAMA_MODEL", "qwen3:1.7b")
    )
    ollama_base_url: str = field(
        default_factory=lambda: os.getenv(
            "UNIRAG_OLLAMA_BASE_URL", "http://localhost:11434"
        )
    )
    ollama_timeout: int = field(
        default_factory=lambda: _env_int("UNIRAG_OLLAMA_TIMEOUT", 180, 1)
    )
    query_rewrite_timeout: int = field(
        default_factory=lambda: _env_int("UNIRAG_OLLAMA_REWRITE_TIMEOUT", 15, 1)
    )
    ollama_think: bool | None = field(
        default_factory=lambda: _env_optional_bool("UNIRAG_OLLAMA_THINK", False)
    )
    ollama_temperature: float = field(
        default_factory=lambda: _env_float("UNIRAG_OLLAMA_TEMPERATURE", 0.2, 0.0)
    )
    ollama_top_p: float = field(
        default_factory=lambda: _env_float("UNIRAG_OLLAMA_TOP_P", 0.8, 0.0)
    )
    ollama_repeat_penalty: float = field(
        default_factory=lambda: _env_float("UNIRAG_OLLAMA_REPEAT_PENALTY", 1.15, 1.0)
    )
    ollama_num_predict: int = field(
        default_factory=lambda: _env_int("UNIRAG_OLLAMA_NUM_PREDICT", 180, 1)
    )
    ollama_num_ctx: int = field(
        default_factory=lambda: _env_int("UNIRAG_OLLAMA_NUM_CTX", 4096, 1)
    )
    user_id: int | None = None
    chat_id: int | None = None
    analysis_mode: bool = False
    filters: dict[str, Any] = field(default_factory=dict)
    include_timings: bool = True


class RAGService:
    """
    Wires together all retrieval + generation components.

    Every component can be injected for testing; sensible defaults are used
    otherwise (reusing the existing FAISS store and embedding model).
    """

    def __init__(
        self,
        loader: IndexLoader | None = None,
        searcher: SimilaritySearcher | None = None,
        metadata_retriever: MetadataRetriever | None = None,
        context_builder: ContextBuilder | None = None,
        prompt_builder: PromptBuilder | None = None,
        ollama_client: OllamaClient | None = None,
        reranker: RerankerPipeline | None = None,
    ) -> None:
        self.loader = loader if loader is not None else get_index_loader()
        self.searcher = searcher if searcher is not None else SimilaritySearcher(self.loader)
        self.metadata_retriever = (
            metadata_retriever
            if metadata_retriever is not None
            else MetadataRetriever(self.loader)
        )
        self.context_builder = context_builder or ContextBuilder()
        self.prompt_builder = prompt_builder or PromptBuilder()
        self.ollama_client = ollama_client
        self.reranker = reranker or RerankerPipeline(noop_reranker)

    def answer(
        self,
        query: str,
        config: RAGConfig | None = None,
        use_memory: bool = True,
    ) -> dict[str, Any]:
        """
        Run the full RAG pipeline for a query.

        Parameters
        ----------
        query : str
            The user's question.
        config : RAGConfig, optional
            Overrides for top_k, filters, model, etc.
        use_memory : bool, optional
            Whether to run RAG with Memory via the pipeline orchestrator (default True).

        Returns
        -------
        dict
            ``{"answer", "sources", "retrieved_chunks", "timings"}``
        """
        if use_memory:
            from apps.RAG.pipeline import run_rag_pipeline

            return run_rag_pipeline(
                query=query,
                config=config,
                rag_service=self,
                use_memory=True,
            )

        config = config or RAGConfig()
        timings: dict[str, float] = {}

        # 1. Embed the query (reuses the existing embedding model).
        t0 = time.perf_counter()
        query_embedding = generate_query_embedding(query)
        timings["embedding"] = round(time.perf_counter() - t0, 4)

        # 1b. Ensure the loader sees the latest index/metadata so that every
        # uploaded document is searched, not just an earlier cached snapshot.
        self.loader.ensure_fresh()

        # 2. Search the FAISS index.
        t0 = time.perf_counter()
        try:
            distances, indices = self.searcher.search(
                query_embedding,
                config.top_k,
                chat_id=config.chat_id,
                user_id=config.user_id,
            )
        except EmptyIndexError:
            timings["search"] = round(time.perf_counter() - t0, 4)
            return self._empty_result(timings, config.include_timings)
        timings["search"] = round(time.perf_counter() - t0, 4)

        # 3. Retrieve metadata for the matched vector ids.
        records = self.metadata_retriever.retrieve(indices[0])

        # 3b. Attach the squared FAISS L2 distance to each record so the sources
        # panel can display a similarity score. distances and indices are
        # both shape (1, n) and correspond 1:1.
        for i, record in enumerate(records):
            try:
                record["_distance"] = float(distances[0][i])
            except (IndexError, TypeError, ValueError):
                record["_distance"] = None

        # 4. Optional metadata filtering.
        merged_filters: dict[str, Any] = dict(config.filters)
        if config.user_id is not None:
            merged_filters["user_id"] = config.user_id
        if config.chat_id is not None:
            merged_filters["chat_id"] = config.chat_id
        records = apply_filters(records, merged_filters or None)

        # 5. Optional re-ranking (pass-through by default).
        records = self.reranker.rerank(records, query)

        # 6. Build the context string.
        self.context_builder.max_chars = config.max_context_chars
        self.context_builder.include_metadata = config.include_context_metadata
        context = self.context_builder.build(records)

        # 7. Build the prompt.
        prompt = self.prompt_builder.build(query, context)

        # 8. Ask the LLM.
        if context.strip():
            answer = self._generate_validated_answer(prompt, query, config)
            timings["llm"] = round(self._llm_elapsed, 4) if hasattr(self, "_llm_elapsed") else 0.0
        else:
            answer = NO_RESULT_MESSAGE
            timings["llm"] = 0.0

        # 8b. If the model could not find the answer in the retrieved context,
        # do NOT surface the retrieved top-K chunks as user-facing sources.
        # Retrieved chunks are only retrieval candidates; they are not valid
        # sources unless the answer is actually grounded in them. When the
        # model says it could not find the answer, replace the answer with the
        # safe no-result message and return no sources at all.
        if is_no_answer(answer):
            logger.info(
                "LLM indicated no answer was found; returning safe no-result "
                "response with empty sources."
            )
            answer = NO_RESULT_MESSAGE
            records = []

        # 9. Compose the result.
        result = {
            "answer": answer,
            "sources": self._build_sources(records),
            "document_sources": self._build_document_sources(records),
            "retrieved_chunks": records,
        }
        if config.include_timings:
            result["timings"] = timings

        return result

    @staticmethod
    def _empty_result(
        timings: dict[str, float] | None = None,
        include_timings: bool = True,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "answer": NO_RESULT_MESSAGE,
            "sources": [],
            "document_sources": [],
            "retrieved_chunks": [],
        }
        if include_timings:
            result["timings"] = timings or {}
        return result

    # -- Helpers ---------------------------------------------------------

    def _generate_answer(self, prompt: str, config: RAGConfig) -> str:
        if self.ollama_client is None:
            self.ollama_client = get_ollama_client(
                base_url=config.ollama_base_url,
                model=config.model,
                timeout=config.ollama_timeout,
            )

        t0 = time.perf_counter()
        try:
            answer = self.ollama_client.generate(
                prompt,
                think=config.ollama_think,
                request_timeout=config.ollama_timeout,
                temperature=config.ollama_temperature,
                top_p=config.ollama_top_p,
                repeat_penalty=config.ollama_repeat_penalty,
                num_predict=config.ollama_num_predict,
                num_ctx=config.ollama_num_ctx,
            )
        finally:
            self._llm_elapsed = time.perf_counter() - t0
        return answer

    def _generate_validated_answer(
        self,
        prompt: str,
        question: str,
        config: RAGConfig,
    ) -> str:
        language = detect_response_language(question)
        answer = self._generate_answer(prompt, config)
        if is_no_answer(answer):
            return answer

        issue = _answer_validation_issue(answer, language)
        if issue is None:
            return answer

        logger.warning(
            "Generated answer failed validation (%s); retrying once in %s.",
            issue,
            language,
        )
        prompt_prefix, answer_tag, _ = prompt.rpartition("<answer>")
        if not answer_tag:
            prompt_prefix = prompt
        retry_prompt = (
            f"{prompt_prefix.rstrip()}\n\n<answer_language_retry>\n"
            "Regenerate the answer from the retrieved context only. "
            "Give one complete, concise response without repeated phrases. "
            f"{answer_language_instruction(language)}\n"
            "</answer_language_retry>\n<answer>\n"
        )
        retry_answer = self._generate_answer(retry_prompt, config)
        if is_no_answer(retry_answer):
            return retry_answer
        retry_issue = _answer_validation_issue(retry_answer, language)
        if retry_issue is not None:
            logger.warning(
                "Retry answer failed validation (%s); returning safe fallback.",
                retry_issue,
            )
            return GENERATION_FAILURE_MESSAGE
        return retry_answer

    @staticmethod
    def _build_sources(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Return a compact, enriched source list for the Sources panel.

        Each entry maps 1:1 to a distinct retrieved chunk. Entries are
        deduplicated only when they come from the same file AND the same
        page AND the same chunk index (i.e. truly identical), so different
        pages/chunks of the same document each appear as their own card.
        """
        sources: list[dict[str, Any]] = []
        seen: set[tuple[str, Any, Any]] = set()
        for record in records:
            file_name = record.get("file_name") or record.get("filename") or "Unknown"
            page = record.get("page")
            chunk_index = record.get("chunk_index")

            # Deduplicate identical (file, page, chunk) triples only.
            key = (file_name, page, chunk_index)
            if key in seen:
                continue
            seen.add(key)

            # Short preview from the chunk text.
            text = record.get("text") or record.get("chunk_text") or ""
            preview = " ".join(str(text).split())
            if len(preview) > 220:
                preview = preview[:220].rstrip() + "…"

            # A monotonic display transform, not a calibrated confidence score.
            distance = record.get("_distance")
            similarity = None
            if distance is not None:
                similarity = round(1.0 / (1.0 + float(distance)), 4)

            sources.append(
                {
                    "file_name": file_name,
                    "document_type": record.get("document_type")
                    or record.get("extension"),
                    "page": page,
                    "page_start": record.get("page_start"),
                    "page_end": record.get("page_end"),
                    "chunk_index": chunk_index,
                    "language": record.get("language"),
                    "similarity": similarity,
                    "preview": preview,
                }
            )
        return sources

    @staticmethod
    def _build_document_sources(
        records: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Aggregate retrieved chunks into document-level sources.

        Each element of the returned list corresponds to one distinct source
        document that contributed evidence to the retrieval. It carries:

        * ``evidence_percent`` - the share of the retrieved chunks attributable
          to this document (chunk-count based). This is *retrieved evidence
          contribution*, NOT a percentage of the generated answer.
        * ``pages`` - the deduplicated, sorted list of physical pages the
          evidence came from (PDF only). Empty for non-PDF or legacy chunks.
        * ``page_start`` / ``page_end`` - the min/max of ``pages`` for a compact
          "Pages 11-13" label.
        * ``chunks`` - per-chunk detail (page + similarity + preview) for the
          frontend's expandable panel.

        Evidence is based on the count of retrieved chunks per document rather
        than the squared FAISS L2 distance, because the index is an
        ``IndexFlatL2`` over non-normalized embeddings -- raw distances are not
        calibrated confidence values or comparable percentage shares.
        Chunk count directly and
        honestly represents the share of the retrieved (top-K) evidence.
        """
        groups: dict[str, dict[str, Any]] = {}

        for record in records:
            file_name = record.get("file_name") or record.get("filename") or "Unknown"
            group = groups.setdefault(
                file_name,
                {
                    "file_name": file_name,
                    "document_type": record.get("document_type")
                    or record.get("extension"),
                    "chunk_count": 0,
                    "pages": [],
                    "page_start": None,
                    "page_end": None,
                    "chunks": [],
                },
            )
            group["chunk_count"] += 1

            # Collect the real physical pages this chunk came from (dedup later).
            page_start = record.get("page_start")
            page_end = record.get("page_end")
            if page_start is not None and page_end is not None:
                try:
                    for page_number in range(int(page_start), int(page_end) + 1):
                        if page_number not in group["pages"]:
                            group["pages"].append(page_number)
                except (TypeError, ValueError):
                    pass

            # Per-chunk detail for the expandable source view.
            distance = record.get("_distance")
            similarity = None
            if distance is not None:
                similarity = round(1.0 / (1.0 + float(distance)), 4)

            text = record.get("text") or record.get("chunk_text") or ""
            preview = " ".join(str(text).split())
            if len(preview) > 180:
                preview = preview[:180].rstrip() + "…"

            group["chunks"].append(
                {
                    "chunk_id": record.get("chunk_id"),
                    "chunk_index": record.get("chunk_index"),
                    "page_start": record.get("page_start"),
                    "page_end": record.get("page_end"),
                    "similarity": similarity,
                    "preview": preview,
                }
            )

        total = sum(group["chunk_count"] for group in groups.values()) or 1
        document_sources: list[dict[str, Any]] = []
        for group in groups.values():
            group["pages"] = sorted(group["pages"])
            if group["pages"]:
                group["page_start"] = group["pages"][0]
                group["page_end"] = group["pages"][-1]
            group["evidence_percent"] = round(group["chunk_count"] / total * 100)
            document_sources.append(group)

        # Most evidence first; ties broken by chunk count, then file name.
        document_sources.sort(
            key=lambda g: (
                -g["evidence_percent"],
                -g["chunk_count"],
                str(g["file_name"]).lower(),
            )
        )
        return document_sources


def run_rag(
    query: str,
    config: RAGConfig | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """
    Convenience function: run the RAG pipeline in one call.

    Example
    -------
    >>> run_rag("What is the capital of France?",
    ...         config=RAGConfig(top_k=5, model="qwen3:1.7b"))
    """
    if config is None:
        # Allow simple overrides like run_rag(q, top_k=3)
        top_k = kwargs.pop("top_k", None)
        model = kwargs.pop("model", None)
        config = RAGConfig(
            top_k=int(top_k) if top_k else 5,
            model=model or "qwen3:1.7b",
        )
    service = RAGService()
    return service.answer(query, config)
