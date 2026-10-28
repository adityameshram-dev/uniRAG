from __future__ import annotations

import logging
import time
from typing import Any

import numpy as np

from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION
from apps.RAG.embeddings.generator import generate_embeddings
from apps.RAG.retrieval.exceptions import EmbeddingError

logger = logging.getLogger(__name__)


def generate_query_embedding(query: str) -> np.ndarray:
    query = (query or "").strip()
    if not query:
        raise EmbeddingError("Cannot embed an empty query.")

    start = time.perf_counter()
    try:
        # generate_embeddings accepts a list of strings; returns a 2-D array.
        vectors = generate_embeddings([query])
    except Exception as exc:  # noqa: BLE001 - wrap any model failure
        logger.exception("Query embedding generation failed.")
        raise EmbeddingError(
            f"Failed to generate query embedding: {exc}"
        ) from exc

    elapsed = time.perf_counter() - start
    logger.info("Query embedding generated in %.4fs.", elapsed)

    vector: Any = np.asarray(vectors, dtype=np.float32)
    if vector.shape != (1, EMBEDDING_DIMENSION):
        raise EmbeddingError(
            f"Expected one {EMBEDDING_DIMENSION}-dimensional query embedding; got shape "
            f"{vector.shape}."
        )
    vector = vector[0]
    if not np.isfinite(vector).all():
        raise EmbeddingError("Query embedding contains non-finite values.")
    return vector
