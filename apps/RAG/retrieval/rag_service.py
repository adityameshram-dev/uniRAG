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
import time
from dataclasses import dataclass, field
from typing import Any

from apps.RAG.retrieval.context_builder import ContextBuilder
from apps.RAG.retrieval.filters import apply_filters
from apps.RAG.retrieval.loader import IndexLoader, get_index_loader
from apps.RAG.retrieval.llm.ollama_client import OllamaClient, get_ollama_client
from apps.RAG.retrieval.metadata_retriever import MetadataRetriever
from apps.RAG.retrieval.prompt.prompt_builder import PromptBuilder
from apps.RAG.retrieval.query_embedder import generate_query_embedding
from apps.RAG.retrieval.reranker import RerankerPipeline, noop_reranker
from apps.RAG.retrieval.search import SimilaritySearcher

logger = logging.getLogger(__name__)


@dataclass
class RAGConfig:
    """Configuration bundle for the RAG pipeline."""

    top_k: int = 5
    max_context_chars: int = 4000
    include_context_metadata: bool = True
    model: str = "qwen3:1.7b"
    ollama_base_url: str = "http://localhost:11434"
    ollama_timeout: int = 60
    user_id: int | None = None
    chat_id: int | None = None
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

    def answer(self, query: str, config: RAGConfig | None = None) -> dict[str, Any]:
        """
        Run the full RAG pipeline for a query.

        Parameters
        ----------
        query : str
            The user's question.
        config : RAGConfig, optional
            Overrides for top_k, filters, model, etc.

        Returns
        -------
        dict
            ``{"answer", "sources", "retrieved_chunks", "timings"}``
        """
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
        distances, indices = self.searcher.search(
            query_embedding,
            config.top_k,
            chat_id=config.chat_id,
        )
        timings["search"] = round(time.perf_counter() - t0, 4)

        # 3. Retrieve metadata for the matched vector ids.
        records = self.metadata_retriever.retrieve(indices[0])

        # 3b. Attach the FAISS L2 distance to each record so the sources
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
        answer = self._generate_answer(prompt, config)
        timings["llm"] = round(self._llm_elapsed, 4) if hasattr(self, "_llm_elapsed") else 0.0

        # 9. Compose the result.
        result = {
            "answer": answer,
            "sources": self._build_sources(records),
            "retrieved_chunks": records,
        }
        if config.include_timings:
            result["timings"] = timings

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
            answer = self.ollama_client.generate(prompt)
        finally:
            self._llm_elapsed = time.perf_counter() - t0
        return answer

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

            # Similarity score derived from the FAISS L2 distance.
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
                    "chunk_index": chunk_index,
                    "language": record.get("language"),
                    "similarity": similarity,
                    "preview": preview,
                }
            )
        return sources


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

