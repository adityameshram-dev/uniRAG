from __future__ import annotations

import logging
from typing import Any

from apps.RAG.retrieval.loader import IndexLoader, get_index_loader

logger = logging.getLogger(__name__)

# Fields that are copied straight through from the stored metadata record.
PASSTHROUGH_FIELDS = (
    "filename",
    "original_name",
    "extension",
    "document_type",
    "file_size_mb",
    "pages",
    "total_pages",
    "page_start",
    "page_end",
    "upload_date",
    "language",
    "word_count",
    "character_count",
    "chunk_index",
    "chunk_text",
    "user_id",
    "chat_id",
)


class MetadataRetriever:
    """Retrieve metadata records for a set of FAISS vector ids."""

    def __init__(self, loader: IndexLoader | None = None) -> None:
        self.loader = loader if loader is not None else get_index_loader()

    def retrieve(self, indices: Any) -> list[dict[str, Any]]:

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

        ``page`` is derived ONLY from the per-chunk ``page_start``/``page_end``
        fields (the real pages a chunk came from). It is never taken from the
        document's total page count. Extra stored fields are preserved so
        filters/context can use them.
        """
        result: dict[str, Any] = {
            "chunk_id": vector_id,
            "text": record.get("chunk_text", ""),
            "file_name": record.get("filename", ""),
        }

        for field in PASSTHROUGH_FIELDS:
            if field in record:
                result[field] = record[field]

        # Convenience alias: real source page(s) as a single display value.
        page_start = result.get("page_start")
        page_end = result.get("page_end")
        if page_start is not None:
            try:
                start_i = int(page_start)
                end_i = int(page_end) if page_end is not None else start_i
                result["page"] = start_i if start_i == end_i else f"{start_i}\u2013{end_i}"
            except (TypeError, ValueError):
                result["page"] = None
        else:
            result["page"] = None

        # Preserve any additional custom fields from the stored record.
        for key, value in record.items():
            if key not in result:
                result[key] = value

        return result

