from __future__ import annotations

import logging
from collections import Counter
from typing import Any

logger = logging.getLogger(__name__)


class ContextBuilder:

    def __init__(
        self,
        max_chars: int = 4000,
        max_chunks_per_file: int | None = None,
        include_metadata: bool = True,
        separator: str = "\n\n---\n\n",
    ) -> None:
        self.max_chars = max_chars
        self.max_chunks_per_file = max_chunks_per_file
        self.include_metadata = include_metadata
        self.separator = separator

    def build(self, records: list[dict[str, Any]]) -> str:

        if not records:
            logger.info("Context builder received no records; empty context.")
            return ""

        # Track normalized chunk text per file so we only dedup within a file.
        seen_by_file: dict[str, set[str]] = {}
        # Track how many chunks we have taken from each file.
        taken_per_file: Counter = Counter()
        parts: list[str] = []
        total_chars = 0
        truncated = False

        for record in records:
            text = self._extract_text(record)
            if not text:
                continue

            file_name = self._file_name(record)

            # Cap per-file contribution so no single document monopolises
            # the context (guarantees multiple files can appear).
            if (
                self.max_chunks_per_file is not None
                and taken_per_file[file_name] >= self.max_chunks_per_file
            ):
                logger.debug(
                    "Reached per-file chunk cap (%s) for %s.",
                    self.max_chunks_per_file,
                    file_name,
                )
                continue

            # Deduplicate only within the same file. Chunks from different
            # files are always kept even if their text overlaps — this is the
            # key fix that allows later-uploaded documents to appear.
            seen = seen_by_file.setdefault(file_name, set())
            normalized = self._normalise_key(text)
            if normalized in seen:
                logger.debug(
                    "Skipping duplicate chunk in %s (same file).",
                    file_name,
                )
                continue
            seen.add(normalized)

            part = self._format_chunk(record, text)
            if total_chars + len(part) > self.max_chars:
                truncated = True
                logger.info(
                    "Context size limit reached at %s/%s chars.",
                    total_chars,
                    self.max_chars,
                )
                break

            parts.append(part)
            total_chars += len(part) + len(self.separator)
            taken_per_file[file_name] += 1

        context = self.separator.join(parts).strip()

        if truncated:
            logger.warning(
                "Context truncated to %s chars (limit %s).",
                len(context),
                self.max_chars,
            )

        logger.info(
            "Context built: %d chunks, %d chars, files=%s.",
            len(parts),
            len(context),
            dict(taken_per_file),
        )
        return context

    # -- Helpers ---------------------------------------------------------

    @staticmethod
    def _extract_text(record: dict[str, Any]) -> str:
        text = record.get("text") or record.get("chunk_text", "")
        if text is None:
            return ""
        return str(text).strip()

    @staticmethod
    def _normalise_key(text: str) -> str:
        # Collapse whitespace so near-identical chunks are treated as one.
        return " ".join(text.split()).casefold()

    @staticmethod
    def _file_name(record: dict[str, Any]) -> str:
        """Return a stable file identity for a record ('' when unknown)."""
        return str(record.get("file_name") or record.get("filename") or "")

    def _format_chunk(
        self,
        record: dict[str, Any],
        text: str,
    ) -> str:
        if not self.include_metadata:
            return text

        citations: list[str] = []
        file_name = record.get("file_name") or record.get("filename")
        if file_name:
            citations.append(f"File: {file_name}")
        if record.get("page") is not None:
            citations.append(f"Page: {record['page']}")
        if record.get("chunk_id") is not None:
            citations.append(f"Chunk: {record['chunk_id']}")

        if not citations:
            return text

        return "[" + " | ".join(citations) + "]\n" + text
