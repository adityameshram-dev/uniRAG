from __future__ import annotations

import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import tempfile
from apps.RAG.vectorstore.locking import vectorstore_lock
from apps.RAG.vectorstore.paths import get_vectorstore_path

logger = logging.getLogger(__name__)

# Regex patterns to detect user-stated facts, constraints, and preferences
_PREFERENCE_PATTERNS = [
    re.compile(r"\b(?:my name is|i am called|call me)\s+([A-Za-z0-9_\- ]+)", re.IGNORECASE),
    re.compile(r"\b(?:i prefer|i like|i want|prefer to have)\s+(.+)", re.IGNORECASE),
    re.compile(r"\b(?:remember that|please note that|keep in mind that)\s+(.+)", re.IGNORECASE),
    re.compile(r"\b(?:i am a|i work as|my profession is|my role is)\s+([A-Za-z0-9_\- ]+)", re.IGNORECASE),
    re.compile(r"\b(?:always (?:answer|reply|respond|format)|never (?:use|include))\s+(.+)", re.IGNORECASE),
]


class LongTermMemory:
    """Stores and retrieves persistent knowledge and facts across sessions.

    Maintains long-term memories such as user preferences, important factual
    takeaways, and interaction summaries in a persistent JSON store.
    """

    def __init__(self, storage_path: Path | str | None = None) -> None:
        self._storage_path = Path(storage_path) if storage_path is not None else None

    @property
    def storage_path(self) -> Path:
        if self._storage_path is not None:
            return self._storage_path
        return get_vectorstore_path("long_term_memory.json")

    @storage_path.setter
    def storage_path(self, value: Path | str | None) -> None:
        self._storage_path = Path(value) if value is not None else None

    def add_memory(
        self,
        content: str,
        user_id: int | str | None = None,
        chat_id: int | str | None = None,
        category: str = "fact",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Add a persistent memory item.

        Args:
            content: The text content of the memory item.
            user_id: The user associated with this memory.
            chat_id: Optional source chat session.
            category: Category of memory ('preference', 'fact', 'summary').
            metadata: Additional metadata dictionary.

        Returns:
            The created memory dict, or existing dict if already present.
        """
        clean_content = content.strip()
        if not clean_content:
            return None

        with vectorstore_lock(self.storage_path.parent, ".long_term_memory.lock"):
            memories = self._load_memories()

            # Deduplication check: case-insensitive content match for the same user
            user_str = str(user_id) if user_id is not None else None
            normalized = clean_content.casefold()

            for item in memories:
                item_user = str(item.get("user_id")) if item.get("user_id") is not None else None
                if item_user == user_str and item.get("content", "").strip().casefold() == normalized:
                    logger.debug("Duplicate memory detected; skipping: %r", clean_content[:60])
                    return item

            memory_record: dict[str, Any] = {
                "id": f"mem_{uuid.uuid4().hex[:12]}",
                "user_id": user_id,
                "chat_id": chat_id,
                "content": clean_content,
                "category": category,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "metadata": metadata or {},
            }

            memories.append(memory_record)
            self._save_memories(memories)
        logger.info(
            "Saved long-term memory [%s] for user=%s: %r",
            category,
            user_id,
            clean_content[:60],
        )
        return memory_record

    def get_memories(
        self,
        user_id: int | str | None = None,
        chat_id: int | str | None = None,
        category: str | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve memories filtered by user, chat, or category.

        If user_id is given, returns memories for that user across all their
        chats, plus global (user_id=None) memories.
        """
        all_memories = self._load_memories()
        if not all_memories:
            return []

        filtered: list[dict[str, Any]] = []
        user_str = str(user_id) if user_id is not None else None
        chat_str = str(chat_id) if chat_id is not None else None

        for item in all_memories:
            item_user = str(item.get("user_id")) if item.get("user_id") is not None else None
            item_chat = str(item.get("chat_id")) if item.get("chat_id") is not None else None

            # User filter
            if user_str is not None and item_user is not None and item_user != user_str:
                continue

            # Chat filter (only if explicitly requested and item is chat-scoped)
            if chat_str is not None and item_chat is not None and item_chat != chat_str:
                continue

            # Category filter
            if category and item.get("category") != category:
                continue

            filtered.append(item)

        return filtered

    def extract_and_store(
        self,
        user_query: str,
        assistant_response: str,
        user_id: int | str | None = None,
        chat_id: int | str | None = None,
        llm_client: Any | None = None,
    ) -> list[dict[str, Any]]:
        """Identify important information from the interaction and save it.

        Uses robust pattern matching to catch explicit user preferences,
        profiles, and constraints. Also captures key QA summaries for
        substantive questions.
        """
        extracted_records: list[dict[str, Any]] = []

        if not user_query:
            return extracted_records

        q = user_query.strip()
        resp = (assistant_response or "").strip()

        # 1. Check for explicit user preferences or identity assertions
        for pattern in _PREFERENCE_PATTERNS:
            match = pattern.search(q)
            if match:
                pref_text = q
                rec = self.add_memory(
                    content=pref_text,
                    user_id=user_id,
                    chat_id=chat_id,
                    category="preference",
                    metadata={"source": "user_query_pattern"},
                )
                if rec:
                    extracted_records.append(rec)
                break

        # 2. If user explicitly asks to remember something
        if re.search(r"\b(?:remember|save this|keep in mind)\b", q, re.IGNORECASE):
            rec = self.add_memory(
                content=q,
                user_id=user_id,
                chat_id=chat_id,
                category="preference",
                metadata={"source": "explicit_remember"},
            )
            if rec:
                extracted_records.append(rec)

        # 3. For substantive answers, capture key factual summary
        # Avoid capturing if the response was a "no content found" message
        from apps.RAG.retrieval.rag_service import NO_RESULT_MESSAGE, is_no_answer

        if resp and not is_no_answer(resp) and resp != NO_RESULT_MESSAGE:
            # If the user asked a definitional or conceptual question
            is_conceptual_query = bool(
                re.match(r"^(what|why|how|define|explain|compare|describe|list)\b", q, re.IGNORECASE)
            )
            if is_conceptual_query and len(resp) >= 60:
                # Capture the core takeaway (first 1-2 sentences of the answer)
                sentences = re.split(r"(?<=[.!?])\s+", resp)
                takeaway = " ".join(sentences[:2]).strip()
                if 20 <= len(takeaway) <= 300:
                    summary_content = f"Regarding '{q[:100]}': {takeaway}"
                    rec = self.add_memory(
                        content=summary_content,
                        user_id=user_id,
                        chat_id=chat_id,
                        category="summary",
                        metadata={"query": q[:100]},
                    )
                    if rec:
                        extracted_records.append(rec)

        return extracted_records

    def delete_memory(self, memory_id: str) -> bool:
        """Delete a memory record by its ID."""
        with vectorstore_lock(self.storage_path.parent, ".long_term_memory.lock"):
            memories = self._load_memories()
            initial_len = len(memories)
            memories = [m for m in memories if m.get("id") != memory_id]
            if len(memories) < initial_len:
                self._save_memories(memories)
                return True
            return False

    def clear_chat_memories(
        self,
        user_id: int | str,
        chat_id: int | str,
        *,
        raise_on_error: bool = False,
    ) -> None:
        """Clear all memories associated with a specific user + chat."""
        user_str = str(user_id)
        chat_str = str(chat_id)
        with vectorstore_lock(self.storage_path.parent, ".long_term_memory.lock"):
            memories = self._load_memories()
            filtered = [
                m for m in memories
                if not (
                    str(m.get("user_id")) == user_str
                    and str(m.get("chat_id")) == chat_str
                )
            ]
            if len(filtered) != len(memories):
                self._save_memories(filtered, raise_on_error=raise_on_error)

    def clear_user_memories(
        self,
        user_id: int | str,
        *,
        raise_on_error: bool = False,
    ) -> None:
        """Clear all memories associated with a user."""
        user_str = str(user_id)
        with vectorstore_lock(self.storage_path.parent, ".long_term_memory.lock"):
            memories = self._load_memories()
            filtered = [
                m for m in memories
                if str(m.get("user_id")) != user_str
            ]
            if len(filtered) != len(memories):
                self._save_memories(filtered, raise_on_error=raise_on_error)

    def clear_all(self, *, raise_on_error: bool = False) -> None:
        """Clear all stored long-term memories."""
        with vectorstore_lock(self.storage_path.parent, ".long_term_memory.lock"):
            self._save_memories([], raise_on_error=raise_on_error)

    # -- Internal file operations ----------------------------------------

    def _load_memories(self) -> list[dict[str, Any]]:
        if not self.storage_path.exists():
            return []

        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
                logger.warning("Long-term memory root is not a list; treating as empty.")
                return []
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Error reading long-term memory (%s); treating as empty.", exc)
            return []

    def _save_memories(
        self,
        memories: list[dict[str, Any]],
        *,
        raise_on_error: bool = False,
    ) -> None:
        tmp_path: Path | None = None
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.storage_path.parent,
                prefix=f".{self.storage_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as f:
                tmp_path = Path(f.name)
                json.dump(memories, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.storage_path)
            tmp_path = None
        except OSError as exc:
            logger.error("Failed to write long-term memory to %s: %s", self.storage_path, exc)
            if raise_on_error:
                raise
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass


_long_term_memory: LongTermMemory | None = None


def get_long_term_memory(storage_path: Path | str | None = None) -> LongTermMemory:
    """Return a singleton LongTermMemory instance."""
    global _long_term_memory
    if _long_term_memory is None or storage_path is not None:
        _long_term_memory = LongTermMemory(storage_path=storage_path)
    return _long_term_memory
