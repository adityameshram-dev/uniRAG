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
)
from apps.RAG.retrieval.loader import IndexLoader, get_index_loader

logger = logging.getLogger(__name__)


class SimilaritySearcher:
    """Thin wrapper around FAISS ``search`` for the RAG pipeline."""

    def __init__(self, loader: IndexLoader | None = None) -> None:
        self.loader = loader if loader is not None else get_index_loader()

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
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

        ntotal = index.ntotal
        if ntotal == 0:
            raise EmptyIndexError(
                "FAISS index contains no vectors; nothing to search."
            )

        # FAISS caps the number of results at index size.
        k = min(top_k, ntotal)

        start = time.perf_counter()
        distances, indices = index.search(query_embedding, k)
        elapsed = time.perf_counter() - start

        logger.info(
            "FAISS search: top_k=%s k=%s returned=%s took=%.4fs",
            top_k,
            k,
            len(indices[0]),
            elapsed,
        )

        return distances, indices

