from __future__ import annotations

import logging
import re
from typing import Any

import numpy as np

from apps.RAG.embeddings.embedding_model import get_embedding_model
from apps.RAG.memory.long_term import LongTermMemory, get_long_term_memory

logger = logging.getLogger(__name__)


class MemoryRetriever:
    """Retrieves only the memories relevant to the current user query.

    Uses the existing sentence-transformers embedding model to compute semantic
    similarity between the incoming query and candidate long-term memories.
    """

    def __init__(
        self,
        long_term_memory: LongTermMemory | None = None,
        default_top_k: int = 3,
        default_threshold: float = 0.35,
    ) -> None:
        self.long_term = long_term_memory or get_long_term_memory()
        self.default_top_k = default_top_k
        self.default_threshold = default_threshold

    def retrieve(
        self,
        query: str,
        user_id: int | str | None = None,
        chat_id: int | str | None = None,
        top_k: int | None = None,
        threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve relevant memories for a query.

        Args:
            query: The user query (or rewritten query).
            user_id: The active user ID.
            chat_id: The active chat ID.
            top_k: Maximum number of memories to return.
            threshold: Minimum cosine similarity score.

        Returns:
            List of memory dicts enriched with a '_similarity' score,
            ordered by descending relevance.
        """
        clean_query = query.strip()
        if not clean_query:
            return []

        candidates = self.long_term.get_memories(user_id=user_id, chat_id=chat_id)
        if not candidates:
            logger.debug("No candidate memories found for user=%s, chat=%s", user_id, chat_id)
            return []

        k = top_k if top_k is not None else self.default_top_k
        min_score = threshold if threshold is not None else self.default_threshold

        try:
            model = get_embedding_model()
            candidate_texts = [m.get("content", "").strip() for m in candidates]

            # Generate embeddings
            query_emb = model.encode(clean_query, convert_to_numpy=True)
            cand_embs = model.encode(candidate_texts, convert_to_numpy=True)

            # Normalize for cosine similarity
            query_norm = np.linalg.norm(query_emb)
            if query_norm > 0:
                query_emb = query_emb / query_norm

            cand_norms = np.linalg.norm(cand_embs, axis=1, keepdims=True)
            cand_norms[cand_norms == 0] = 1e-9
            cand_embs = cand_embs / cand_norms

            # Compute cosine similarities: dot product
            scores = np.dot(cand_embs, query_emb)

            # Query token set for keyword overlap boost
            query_tokens = set(re.findall(r"\w{3,}", clean_query.lower()))

            scored_candidates: list[tuple[float, dict[str, Any]]] = []
            for i, memory in enumerate(candidates):
                sim = float(scores[i])

                # Keyword overlap boost (up to +0.15)
                mem_tokens = set(re.findall(r"\w{3,}", memory.get("content", "").lower()))
                overlap = len(query_tokens & mem_tokens)
                if overlap > 0:
                    sim += min(0.15, overlap * 0.05)

                # Explicit user preferences always have high relevance if there is any topical affinity
                if memory.get("category") == "preference" and sim >= 0.25:
                    sim += 0.1

                if sim >= min_score:
                    rec = dict(memory)
                    rec["_similarity"] = round(sim, 4)
                    scored_candidates.append((sim, rec))

            # Sort descending by score
            scored_candidates.sort(key=lambda x: x[0], reverse=True)
            results = [rec for _, rec in scored_candidates[:k]]

            logger.info(
                "MemoryRetriever matched %d/%d memories for query: %r (top score: %s)",
                len(results),
                len(candidates),
                clean_query[:50],
                results[0]["_similarity"] if results else None,
            )
            return results

        except Exception as exc:
            logger.warning("Error retrieving memories via embeddings (%s): %s", type(exc).__name__, exc)
            # Safe lexical fallback if embedding fails
            return self._lexical_fallback(clean_query, candidates, k)

    def format_memories_for_prompt(self, memories: list[dict[str, Any]]) -> str:
        """Format retrieved memories into a markdown block for the LLM prompt.

        Returns:
            Formatted string listing relevant memories, or empty string.
        """
        if not memories:
            return ""

        lines: list[str] = []
        for mem in memories:
            cat = mem.get("category", "fact")
            content = (mem.get("content") or "").strip()
            if content:
                lines.append(f"- [{cat.capitalize()}] {content}")

        return "\n".join(lines)

    @staticmethod
    def _lexical_fallback(
        query: str,
        candidates: list[dict[str, Any]],
        top_k: int,
    ) -> list[dict[str, Any]]:
        """Keyword matching fallback when embeddings are unavailable."""
        query_words = set(re.findall(r"\w{3,}", query.lower()))
        if not query_words:
            return []

        scored = []
        for memory in candidates:
            content_words = set(re.findall(r"\w{3,}", memory.get("content", "").lower()))
            overlap = len(query_words & content_words)
            if overlap > 0:
                rec = dict(memory)
                rec["_similarity"] = round(overlap / max(1, len(query_words)), 4)
                scored.append((overlap, rec))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [rec for _, rec in scored[:top_k]]


_memory_retriever: MemoryRetriever | None = None


def get_memory_retriever() -> MemoryRetriever:
    """Return a singleton MemoryRetriever instance."""
    global _memory_retriever
    if _memory_retriever is None:
        _memory_retriever = MemoryRetriever()
    return _memory_retriever
