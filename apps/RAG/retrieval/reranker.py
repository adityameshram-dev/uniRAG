"""
Step 5 — Re-ranker (optional).

This module defines a pluggable re-ranking interface. No actual re-ranking
is performed yet — it is a placeholder that passes records through unchanged.
Adding a real re-ranker later is a matter of implementing :class:`Reranker`
and enabling it in the pipeline; nothing else in the codebase needs to change.

Why this design?
----------------
Reranking is intentionally optional and *isolated*. The retrieval service
calls ``rerank(records, query)`` if a re-ranker is configured. Keeping the
interface minimal means cross-encoder models, BM25 fusion, or LLM-based
rerankers can be slotted in without touching search / context / prompt code.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class Reranker(Protocol):
    """Protocol every re-ranker must implement."""

    def rerank(
        self,
        records: list[dict[str, Any]],
        query: str,
    ) -> list[dict[str, Any]]:
        """Return ``records`` re-ordered by relevance to ``query``."""
        ...


class NoOpReranker:
    """
    Default re-ranker that preserves the original FAISS ordering.

    Acts as the placeholder interface until a real re-ranker is added.
    """

    def rerank(
        self,
        records: list[dict[str, Any]],
        query: str,  # noqa: ARG002 - kept for interface compatibility
    ) -> list[dict[str, Any]]:
        """Return records unchanged (FAISS order is preserved)."""
        return records


class RerankerPipeline:
    """
    Wraps an optional re-ranker so callers never deal with ``None``.

    When ``reranker`` is ``None``, the pipeline behaves as a pass-through,
    keeping the FAISS ordering.
    """

    def __init__(self, reranker: Reranker | None = None) -> None:
        self._reranker = reranker

    @property
    def is_enabled(self) -> bool:
        """True when an actual re-ranker is configured."""
        return self._reranker is not None

    def rerank(
        self,
        records: list[dict[str, Any]],
        query: str,
    ) -> list[dict[str, Any]]:
        """Re-rank records if a re-ranker is configured, else pass through."""
        if not records:
            return records

        if self._reranker is None:
            logger.debug("No re-ranker configured; using FAISS order.")
            return records

        logger.info("Re-ranking %d records for query.", len(records))
        reranked = self._reranker.rerank(records, query)
        return reranked


# Convenience: the default, dependency-free re-ranker used by the service.
noop_reranker = NoOpReranker()

