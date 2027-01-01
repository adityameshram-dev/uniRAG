from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class ShortTermMemory:
    """Manages short-term conversation history for active sessions.

    Retrieves recent turns from the database (ChatMessage model) when
    available, and maintains an in-memory session cache as a fast path and
    standalone fallback.
    """

    def __init__(self, default_max_turns: int = 5) -> None:
        self.default_max_turns = default_max_turns
        # In-memory buffer: chat_id -> list of {"role": str, "content": str}
        self._session_history: dict[str, list[dict[str, str]]] = {}

    def get_history(
        self,
        chat_id: int | str | None,
        max_turns: int | None = None,
    ) -> list[dict[str, str]]:
        """Retrieve recent conversation history for a chat.

        Args:
            chat_id: Identifier of the chat session.
            max_turns: Maximum conversation turns (user+assistant pairs) to return.

        Returns:
            List of message dicts in chronological order:
            [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]
        """
        if chat_id is None:
            return []

        turns = max_turns if max_turns is not None else self.default_max_turns
        max_messages = turns * 2
        key = str(chat_id)

        # 1. Try to load from Django ChatMessage model if available
        db_history = self._load_from_db(chat_id, max_messages)
        if db_history:
            # Sync to in-memory buffer
            self._session_history[key] = db_history
            return db_history[-max_messages:]

        # 2. Fall back to in-memory session history
        if key in self._session_history:
            return self._session_history[key][-max_messages:]

        return []

    def get_formatted_history(
        self,
        chat_id: int | str | None,
        max_turns: int | None = None,
    ) -> str:
        """Return conversation history as a formatted dialogue string.

        Example:
            User: What is Machine Learning?
            Assistant: Machine Learning is a branch of artificial intelligence...
        """
        history = self.get_history(chat_id, max_turns=max_turns)
        if not history:
            return ""

        formatted_lines: list[str] = []
        for msg in history:
            role = msg.get("role", "user").capitalize()
            content = (msg.get("content") or "").strip()
            if content:
                formatted_lines.append(f"{role}: {content}")

        return "\n".join(formatted_lines)

    def add_message(
        self,
        chat_id: int | str | None,
        role: str,
        content: str,
    ) -> None:
        """Add a single message to short-term memory buffer."""
        if chat_id is None or not content.strip():
            return

        key = str(chat_id)
        if key not in self._session_history:
            self._session_history[key] = []

        self._session_history[key].append(
            {
                "role": role.strip().lower(),
                "content": content.strip(),
            }
        )

    def add_turn(
        self,
        chat_id: int | str | None,
        user_query: str,
        assistant_response: str,
    ) -> None:
        """Add a complete turn (user query + assistant response)."""
        if chat_id is None:
            return

        if user_query and user_query.strip():
            self.add_message(chat_id, "user", user_query)
        if assistant_response and assistant_response.strip():
            self.add_message(chat_id, "assistant", assistant_response)

    def clear(self, chat_id: int | str | None = None) -> None:
        """Clear short-term memory for a given chat or all chats."""
        if chat_id is None:
            self._session_history.clear()
        else:
            self._session_history.pop(str(chat_id), None)

    # -- Internal helpers ------------------------------------------------

    @staticmethod
    def _load_from_db(chat_id: int | str, max_messages: int) -> list[dict[str, str]]:
        try:
            from apps.workspace.models import ChatMessage

            messages = (
                ChatMessage.objects.filter(chat_id=chat_id)
                .order_by("-created_at", "-id")[:max_messages]
            )
            chronological = reversed(list(messages))
            return [
                {"role": msg.role, "content": msg.content}
                for msg in chronological
            ]
        except Exception as exc:
            logger.debug(
                "Could not load ChatMessage from database for chat_id=%s (%s)",
                chat_id,
                exc,
            )
            return []


_short_term_memory: ShortTermMemory | None = None


def get_short_term_memory() -> ShortTermMemory:
    """Return a singleton ShortTermMemory instance."""
    global _short_term_memory
    if _short_term_memory is None:
        _short_term_memory = ShortTermMemory()
    return _short_term_memory
