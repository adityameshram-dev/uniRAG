"""
Step 3 — Metadata retriever.

Maps FAISS indices to human-usable metadata records.

Input
-----
A list (or numpy array) of integer FAISS vector ids.

Output
------
A list of dicts shaped like::

    [
        {
            "text": "...",
            "page": 3,
            "file_name": "...",
            "chunk_id": 12,
            ... any extra fields from the stored metadata ...
        }
    ]

Invalid indices (missing from the metadata store) are skipped and logged,
never silently raising mid-pipeline.
"""

from __future__ import annotations

import logging
from typing import Any

from apps.RAG.retrieval.loader import IndexLoader, get_index_loader

logger = logging.getLogger(__name__)

# Fields that are copied straight through from the stored metadata record.
PASSTHROUGH_FIELDS = (
    "filename",
    "extension",
    "document_type",
    "file_size_mb",
    "pages",
    "upload_date",
    "language",
    "word_count",
    "character_count",
    "chunk_index",
    "chunk_text",
    "user_id",
)


class MetadataRetriever:
    """Retrieve metadata records for a set of FAISS vector ids."""

    def __init__(self, loader: IndexLoader | None = None) -> None:
        self.loader = loader if loader is not None else get_index_loader()

    def retrieve(self, indices: Any) -> list[dict[str, Any]]:
        """
        Convert FAISS indices to enriched metadata records.

        Parameters
        ----------
        indices : iterable of ints
            Vector ids returned by a FAISS search (e.g. ``indices[0]``).

        Returns
        -------
        list[dict[str, Any]]
            Records in the same order as ``indices``; records whose id is
            missing/invalid are skipped.
        """
        if indices is None:
            return []

        metadata = self.loader.get_metadata()

        records: list[dict[str, Any]] = []
        for raw_id in indices:
            # FAISS uses numpy int types; normalise to python int.
            try:
                vector_id = int(raw_id)
            except (TypeError, ValueError):
                logger.warning("Skipping non-integer index: %r", raw_id)
                continue

            record = metadata.get(str(vector_id))
            if record is None:
                # Also try int keys in case metadata was written differently.
                record = metadata.get(vector_id)

            if record is None:
                logger.warning("Skipping index with no metadata: %s", vector_id)
                continue

            if not isinstance(record, dict):
                logger.warning(
                    "Skipping index %s: metadata record is %s, expected dict.",
                    vector_id,
                    type(record).__name__,
                )
                continue

            records.append(self._build_record(vector_id, record))

        logger.info("Retrieved %d metadata records.", len(records))
        return records

    @staticmethod
    def _build_record(vector_id: int, record: dict[str, Any]) -> dict[str, Any]:
        """
        Shape a stored metadata record into the retrieval output schema.

        Extra stored fields are preserved so filters/context can use them.
        """
        result: dict[str, Any] = {
            "chunk_id": vector_id,
            "text": record.get("chunk_text", ""),
            "file_name": record.get("filename", ""),
            "page": record.get("pages"),
        }

        for field in PASSTHROUGH_FIELDS:
            if field in record:
                result[field] = record[field]

        # Preserve any additional custom fields from the stored record.
        for key, value in record.items():
            if key not in result:
                result[key] = value

        return result

