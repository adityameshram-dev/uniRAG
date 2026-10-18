from __future__ import annotations

import json
import logging
import os
from typing import Any

from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION
from apps.RAG.vectorstore.faiss_store import FAISSStore
from apps.RAG.retrieval.exceptions import (
    DimensionMismatchError,
    IndexNotFoundError,
    MetadataNotFoundError,
)

logger = logging.getLogger(__name__)

# Default store paths (mirror the indexing side so we reuse the same data).
DEFAULT_STORE_PATH = "apps/RAG/vectorstore_data"
DEFAULT_INDEX_PATH = os.path.join(DEFAULT_STORE_PATH, "index.faiss")
DEFAULT_METADATA_PATH = os.path.join(DEFAULT_STORE_PATH, "metadata.json")


class IndexLoader:

    _instance: "IndexLoader | None" = None

    def __init__(
        self,
        index_path: str = DEFAULT_INDEX_PATH,
        metadata_path: str = DEFAULT_METADATA_PATH,
        dimension: int = EMBEDDING_DIMENSION,
    ) -> None:
        self.index_path = index_path
        self.metadata_path = metadata_path
        self.dimension = dimension
        self._index: Any | None = None
        self._metadata: dict[str, Any] | None = None
        # Seed the dimension from the existing FAISSStore when possible so we
        # never hard-code a value that drifts from the real index.
        try:
            store = FAISSStore(dimesion=dimension)
            self.dimension = store.dimension
        except Exception:  # noqa: BLE001 - fall back to provided dimension
            logger.warning(
                "Could not inspect existing FAISSStore; using dimension=%s",
                dimension,
            )

    # -- Public API ------------------------------------------------------

    def get_index(self) -> Any:
        """Return the FAISS index, loading + caching it on first call."""
        if self._index is None:
            self._index = self._load_index()
        return self._index

    def get_metadata(self) -> dict[str, Any]:
        """Return the metadata dict, loading + caching it on first call."""
        if self._metadata is None:
            self._metadata = self._load_metadata()
        return self._metadata

    def reload(self) -> None:
        """Drop cached objects so the next access re-reads from disk.

        Useful after the indexing pipeline writes new vectors/metadata.
        """
        self._index = None
        self._metadata = None
        logger.debug("IndexLoader cache cleared; next access will reload.")

    def ensure_fresh(self) -> None:
        if self._index is None and self._metadata is None:
            # Nothing loaded yet; first access will load normally.
            return

        try:
            disk_ntotal = self._disk_ntotal()
        except Exception as exc:  # noqa: BLE001 - reload is best-effort
            logger.warning(
                "Could not inspect disk index for freshness (%s); "
                "keeping cached data. %s",
                type(exc).__name__,
                exc,
            )
            return

        cached_ntotal = self._index.ntotal if self._index is not None else None
        if cached_ntotal is not None and disk_ntotal != cached_ntotal:
            logger.info(
                "FAISS index changed on disk (%s -> %s); reloading index "
                "and metadata.",
                cached_ntotal,
                disk_ntotal,
            )
            self.reload()

    def _disk_ntotal(self) -> int:
        """Return the current vector count stored on disk (no caching)."""
        # Reuse FAISSStore to get the authoritative file path/dimension.
        store = FAISSStore(dimesion=self.dimension)
        if store.index_exists():
            store.load_index()
            return store.get_index().ntotal
        return 0

    # -- Validation helpers ----------------------------------------------

    def _validate_index_path(self) -> None:
        if not os.path.exists(self.index_path):
            raise IndexNotFoundError(
                f"FAISS index file not found: {self.index_path}"
            )
        if os.path.getsize(self.index_path) == 0:
            raise IndexNotFoundError(
                f"FAISS index file is empty: {self.index_path}"
            )

    def _validate_metadata_path(self) -> None:
        if not os.path.exists(self.metadata_path):
            raise MetadataNotFoundError(
                f"Metadata file not found: {self.metadata_path}"
            )

    # -- Internal loaders ------------------------------------------------

    def _load_index(self) -> Any:
        self._validate_index_path()
        logger.info("Loading FAISS index from %s", self.index_path)

        # Reuse the existing FAISSStore to read the index (single source of
        # truth for file paths / dimension). If dimension was auto-detected
        # it will match; if not, FAISS still reads the real dimension.
        store = FAISSStore(dimesion=self.dimension)
        store.load_index()

        index = store.get_index()
        actual_dim = index.d
        if actual_dim != self.dimension:
            logger.warning(
                "Index dimension (%s) differs from configured (%s); "
                "updating to actual.",
                actual_dim,
                self.dimension,
            )
            self.dimension = actual_dim

        logger.info(
            "FAISS index loaded: ntotal=%s dimension=%s",
            index.ntotal,
            actual_dim,
        )
        return index

    def _load_metadata(self) -> dict[str, Any]:
        self._validate_metadata_path()

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise MetadataNotFoundError(
                f"Metadata file is corrupt JSON: {self.metadata_path}"
            ) from exc
        except OSError as exc:
            raise MetadataNotFoundError(
                f"Could not read metadata file: {self.metadata_path}"
            ) from exc

        if not isinstance(data, dict):
            raise MetadataNotFoundError(
                "Metadata root must be a dict keyed by vector id."
            )

        logger.info("Loaded metadata with %s records from %s", len(data), self.metadata_path)
        return data

    # -- Convenience -----------------------------------------------------

    def validate_query_dimension(self, query_vector_dim: int) -> None:
        """Raise :class:`DimensionMismatchError` when dimensions differ."""
        if query_vector_dim != self.dimension:
            raise DimensionMismatchError(
                f"Query embedding dimension {query_vector_dim} does not match "
                f"index dimension {self.dimension}."
            )


def get_index_loader(
    index_path: str = DEFAULT_INDEX_PATH,
    metadata_path: str = DEFAULT_METADATA_PATH,
    dimension: int = EMBEDDING_DIMENSION,
) -> IndexLoader:

    if IndexLoader._instance is None:
        IndexLoader._instance = IndexLoader(
            index_path=index_path,
            metadata_path=metadata_path,
            dimension=dimension,
        )
    else:
        # Ensure the shared loader reflects any newly indexed documents.
        IndexLoader._instance.ensure_fresh()
    return IndexLoader._instance
