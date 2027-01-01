"""
Step 2 — Similarity search.

Accepts a query embedding and returns FAISS distances + indices.

* Validates the query embedding dimension against the loaded index.
* Handles the empty-index case with a meaningful error.
* Uses the existing FAISS index loaded through :class:`IndexLoader`.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import numpy as np

from apps.RAG.retrieval.exceptions import (
    DimensionMismatchError,
    EmptyIndexError,
    MetadataNotFoundError,
)
from apps.RAG.retrieval.loader import IndexLoader, get_index_loader

logger = logging.getLogger(__name__)


def validate_metadata_integrity(index: Any, metadata: dict[str, Any]) -> None:
    """Reject metadata that cannot identify every vector in ``index``."""
    expected_ids = {str(vector_id) for vector_id in range(index.ntotal)}
    if (
        set(metadata) != expected_ids
        or any(not isinstance(record, dict) for record in metadata.values())
    ):
        from apps.RAG.retrieval.exceptions import MetadataNotFoundError

        raise MetadataNotFoundError(
            "FAISS vector IDs and metadata records do not match."
        )


class SimilaritySearcher:
    """Thin wrapper around FAISS ``search`` for the RAG pipeline."""

    def __init__(self, loader: IndexLoader | None = None) -> None:
        self.loader = loader if loader is not None else get_index_loader()

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        chat_id: int | None = None,
        user_id: int | None = None,
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Run a FAISS similarity search.

        Parameters
        ----------
        query_embedding : np.ndarray
            A 1-D (dim,) or 2-D (1, dim) float32 query vector.
        top_k : int
            Maximum number of nearest neighbours to return.

        Returns
        -------
        (distances, indices)
            ``distances`` shape (1, n) and ``indices`` shape (1, n), where
            ``n = min(top_k, index.ntotal)``.

        Raises
        ------
        DimensionMismatchError
            If the query vector dimension mismatches the index dimension.
        EmptyIndexError
            If the index contains no vectors.
        """
        if top_k < 1:
            raise ValueError("top_k must be >= 1.")

        # Ensure we have a float32 2-D array of shape (1, dim).
        query_embedding = np.asarray(query_embedding, dtype=np.float32)
        if query_embedding.ndim == 1:
            query_embedding = query_embedding.reshape(1, -1)
        if query_embedding.ndim != 2 or query_embedding.shape[0] != 1:
            raise ValueError(
                "query_embedding must be 1-D (dim,) or 2-D (1, dim)."
            )

        index = self.loader.get_index()

        # Dimension validation before FAISS search.
        query_dim = query_embedding.shape[1]
        self.loader.validate_query_dimension(query_dim)

        # A fresh store has a valid zero-vector index but no metadata file
        # until the first document is indexed. Classify that state as an empty
        # index before attempting chat-scoped metadata filtering.
        if index.ntotal == 0:
            raise EmptyIndexError(
                "FAISS index contains no vectors; nothing to search."
            )

        metadata = self.loader.get_metadata()
        validate_metadata_integrity(index, metadata)

        if chat_id is not None:
            allowed_ids = [
                int(vector_id)
                for vector_id, record in metadata.items()
                if isinstance(record, dict) and str(record.get("chat_id")) == str(chat_id)
            ]
            # Defensive user isolation at the retrieval level: even though chat
            # ids are globally unique (owned by a single user), restrict the
            # searchable set to vectors that also belong to the active user.
            if user_id is not None:
                allowed_ids = [
                    vector_id
                    for vector_id in allowed_ids
                    if str(metadata.get(str(vector_id), {}).get("user_id")) == str(user_id)
                ]
            if not allowed_ids:
                raise EmptyIndexError(
                    f"No vectors for chat_id={chat_id}; nothing to search."
                )

            import faiss

            vectors = np.vstack([index.reconstruct(vector_id) for vector_id in allowed_ids]).astype(np.float32)
            filtered_index = faiss.IndexFlatL2(vectors.shape[1])
            filtered_index.add(vectors)
            index = filtered_index
            original_ids = allowed_ids
        else:
            original_ids = list(range(index.ntotal))

        ntotal = index.ntotal
        # FAISS caps the number of results at index size.
        k = min(top_k, ntotal)

        start = time.perf_counter()
        distances, indices = index.search(query_embedding, k)
        elapsed = time.perf_counter() - start

        if chat_id is not None:
            remapped = np.asarray(indices[0], dtype=int)
            if remapped.size:
                remapped = np.vectorize(lambda idx: original_ids[idx])(remapped)
                indices = np.array([remapped], dtype=object)
                distances = np.asarray(distances, dtype=np.float32)

        logger.info(
            "FAISS search: top_k=%s k=%s returned=%s chat_id=%s took=%.4fs",
            top_k,
            k,
            len(indices[0]),
            chat_id,
            elapsed,
        )

        return distances, indices

