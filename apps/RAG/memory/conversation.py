from __future__ import annotations

import logging
import re
from typing import Any

from apps.RAG.memory.long_term import LongTermMemory, get_long_term_memory
from apps.RAG.memory.memory_retriever import MemoryRetriever, get_memory_retriever
from apps.RAG.memory.short_term import ShortTermMemory, get_short_term_memory
from apps.RAG.retrieval.llm.ollama_client import OllamaClient, get_ollama_client

logger = logging.getLogger(__name__)

# Pronouns and referential terms that signal a follow-up question
_FOLLOW_UP_PRONOUNS = {
    "it",
    "its",
    "this",
    "that",
    "these",
    "those",
    "them",
    "they",
    "their",
    "the former",
    "the latter",
    "both",
    "such",
}

_FOLLOW_UP_PHRASES = [
    re.compile(r"\b(?:what about|how about|what are (?:its|their|the) types|types of it)\b", re.IGNORECASE),
    re.compile(r"\b(?:explain more|tell me more|elaborate|give an example|another one|why\?)\b", re.IGNORECASE),
    re.compile(r"\b(?:how does it work|how do they work|can you compare them|what does it mean)\b", re.IGNORECASE),
    re.compile(r"\b(?:advantages and disadvantages|pros and cons|benefits)\b", re.IGNORECASE),
]

_REWRITE_SYSTEM_PROMPT = (
    "You are a query rewriting assistant for a Retrieval-Augmented Generation (RAG) system.\n"
    "Your task is to rewrite a user's follow-up question into a complete, standalone question.\n\n"
    "STRICT RULES:\n"
    "1. Replace pronouns (it, its, this, that, they, their, etc.) with the actual entity or topic from the conversation history.\n"
    "2. Do NOT answer the question.\n"
    "3. Do NOT add any preamble, explanation, or quotes.\n"
    "4. Return ONLY the rewritten question string."
)


class QueryRewriter:
    """Context-aware query handling and reformulation for follow-up questions.

    Identifies follow-up questions (such as 'what are its types?' or 'how does
    it work?') and rephrases them into standalone search queries using the
    recent conversation history.
    """

    def __init__(self, ollama_client: OllamaClient | None = None) -> None:
        self.ollama_client = ollama_client

    def is_follow_up(self, query: str) -> bool:
        """Check if a query is likely a follow-up referencing prior context."""
        clean = query.strip().lower()
        words = set(re.findall(r"\b\w+\b", clean))

        # If the pronoun has an internal antecedent within the same question,
        # e.g. "What is artificial intelligence and its history?"
        # or "Explain Python and its advantages", it is standalone.
        if re.search(
            r"\b(?:what is|what are|explain|describe|define|tell me about)\s+[\w\s]{3,}\s+(?:and|with|including)\s+(?:its|their)\b",
            clean,
        ):
            return False

        # Check for referential pronouns
        if bool(words & _FOLLOW_UP_PRONOUNS):
            return True

        # Check for follow-up phrasing patterns
        for pattern in _FOLLOW_UP_PHRASES:
            if pattern.search(clean):
                return True

        # Short elliptical questions (e.g. "why?", "and advantages?", "types?")
        if len(words) <= 4 and ("why" in words or "how" in words or "what" in words or "types" in words):
            return True

        return False

    def rewrite(
        self,
        query: str,
        formatted_history: str = "",
        model: str = "qwen3:1.7b",
        ollama_base_url: str = "http://localhost:11434",
    ) -> str:
        """Rewrite a follow-up query into a standalone question using history.

        If the query is already standalone or no history exists, returns the
        original query unmodified.
        """
        clean_query = query.strip()
        if not clean_query or not formatted_history.strip():
            return clean_query

        if not self.is_follow_up(clean_query):
            logger.debug("Query is already standalone: %r", clean_query)
            return clean_query

        logger.info("Follow-up question detected: %r. Attempting context-aware rewrite.", clean_query)

        # 1. Try LLM-based rewrite if available
        llm_rewritten = self._rewrite_with_llm(
            query=clean_query,
            history=formatted_history,
            model=model,
            base_url=ollama_base_url,
        )
        if llm_rewritten and llm_rewritten.strip() and llm_rewritten.strip() != clean_query:
            logger.info("LLM query rewrite: %r -> %r", clean_query, llm_rewritten)
            return llm_rewritten

        # 2. Robust heuristic fallback
        heuristic_rewritten = self._heuristic_rewrite(clean_query, formatted_history)
        logger.info("Heuristic query rewrite: %r -> %r", clean_query, heuristic_rewritten)
        return heuristic_rewritten

    # -- Internal rewrite helpers ----------------------------------------

    def _rewrite_with_llm(
        self,
        query: str,
        history: str,
        model: str,
        base_url: str,
    ) -> str | None:
        """Call Ollama with a compact prompt to rewrite the query."""
        try:
            client = self.ollama_client or get_ollama_client(base_url=base_url, model=model, timeout=10)
            prompt = (
                f"{_REWRITE_SYSTEM_PROMPT}\n\n"
                f"Conversation History:\n{history.strip()}\n\n"
                f"Follow-up Question: {query}\n"
                f"Standalone Question:"
            )
            raw = client.generate(prompt)
            # Clean up the model output
            rewritten = raw.strip().strip('"').strip("'")
            # If the model produced multiple lines, take the first line
            rewritten = rewritten.splitlines()[0].strip()

            # Guard against the model echoing or hallucinating refusal
            if rewritten and len(rewritten) >= 5 and not rewritten.lower().startswith("i cannot"):
                return rewritten
        except Exception as exc:
            logger.debug("LLM query rewrite unavailable (%s): %s", type(exc).__name__, exc)

        return None

    @staticmethod
    def _heuristic_rewrite(query: str, history: str) -> str:
        """Rule-based rewrite when LLM is unavailable.

        Extracts the most salient topic from the previous user turn or assistant
        turn and substitutes or appends it.
        """
        # Find the last user or assistant line in history
        history_lines = [line.strip() for line in history.splitlines() if line.strip()]
        if not history_lines:
            return query

        last_user_topic = ""
        for line in reversed(history_lines):
            if line.startswith("User:"):
                user_msg = line[len("User:"):].strip()
                # Extract main topic by stripping common question starters
                topic = re.sub(
                    r"^(what is|what are|explain|tell me about|how does|why is|define)\s+",
                    "",
                    user_msg,
                    flags=re.IGNORECASE,
                ).rstrip("?. ")
                if topic:
                    last_user_topic = topic
                    break

        if not last_user_topic:
            # Fallback to last line content
            last_user_topic = history_lines[-1].split(":", 1)[-1].strip()[:50]

        # Case 1: Replace possessive pronouns ("its", "their")
        rewritten = re.sub(
            r"\b(its|their)\b",
            f"{last_user_topic}'s",
            query,
            flags=re.IGNORECASE,
        )

        # Case 2: Replace direct pronouns ("it", "this", "that", "these", "those", "them")
        rewritten = re.sub(
            r"\b(it|this|that|these|those|them)\b",
            last_user_topic,
            rewritten,
            flags=re.IGNORECASE,
        )

        # Case 3: If no replacement occurred (e.g. "what are the types?"), append topic
        if rewritten.strip().lower() == query.strip().lower():
            if not any(token in query.lower() for token in last_user_topic.lower().split()):
                rewritten = f"{query.rstrip('?')} for {last_user_topic}?"

        return rewritten.strip()


class ConversationMemoryManager:
    """Coordinates short-term and long-term memory with retrieval and query rewrite."""

    def __init__(
        self,
        short_term: ShortTermMemory | None = None,
        long_term: LongTermMemory | None = None,
        retriever: MemoryRetriever | None = None,
        query_rewriter: QueryRewriter | None = None,
    ) -> None:
        self.short_term = short_term or get_short_term_memory()
        self.long_term = long_term or get_long_term_memory()
        self.retriever = retriever or get_memory_retriever()
        self.query_rewriter = query_rewriter or QueryRewriter()

    def get_memory_context(
        self,
        query: str,
        user_id: int | str | None = None,
        chat_id: int | str | None = None,
        max_turns: int = 5,
        memory_top_k: int = 3,
        ollama_client: OllamaClient | None = None,
    ) -> dict[str, Any]:
        """Fetch consolidated memory context for an incoming user query.

        Returns a dictionary containing:
        - 'short_term_history': list of recent message dicts
        - 'formatted_history': string dialogue of recent turns
        - 'rewritten_query': context-aware rewritten query for retrieval
        - 'relevant_memories': list of retrieved long-term memories
        - 'formatted_memories': string representation of relevant memories
        - 'combined_memory_prompt': unified memory text ready for the LLM
        """
        # 1. Fetch short-term conversation history
        history_list = self.short_term.get_history(chat_id=chat_id, max_turns=max_turns)
        formatted_history = self.short_term.get_formatted_history(chat_id=chat_id, max_turns=max_turns)

        # 2. Context-aware query rewrite for follow-up questions
        if self.query_rewriter.ollama_client is None and ollama_client is not None:
            self.query_rewriter.ollama_client = ollama_client

        rewritten_query = self.query_rewriter.rewrite(
            query=query,
            formatted_history=formatted_history,
        )

        # 3. Retrieve relevant long-term memories using the search query
        search_query = rewritten_query if rewritten_query else query
        relevant_memories = self.retriever.retrieve(
            query=search_query,
            user_id=user_id,
            chat_id=chat_id,
            top_k=memory_top_k,
        )
        formatted_memories = self.retriever.format_memories_for_prompt(relevant_memories)

        # 4. Assemble unified memory prompt text
        combined_parts: list[str] = []
        if formatted_history.strip():
            combined_parts.append(f"Recent Conversation History:\n{formatted_history.strip()}")
        if formatted_memories.strip():
            combined_parts.append(f"Relevant Knowledge from Memory:\n{formatted_memories.strip()}")

        combined_memory_prompt = "\n\n".join(combined_parts)

        return {
            "query": query,
            "rewritten_query": rewritten_query,
            "short_term_history": history_list,
            "formatted_history": formatted_history,
            "relevant_memories": relevant_memories,
            "formatted_memories": formatted_memories,
            "combined_memory_prompt": combined_memory_prompt,
        }

    def save_turn(
        self,
        user_query: str,
        assistant_response: str,
        user_id: int | str | None = None,
        chat_id: int | str | None = None,
        llm_client: Any | None = None,
    ) -> None:
        """Save conversation turn to short-term memory and extract long-term memory."""
        # Save to short-term memory buffer
        self.short_term.add_turn(
            chat_id=chat_id,
            user_query=user_query,
            assistant_response=assistant_response,
        )

        # Extract and persist important information to long-term memory
        try:
            self.long_term.extract_and_store(
                user_query=user_query,
                assistant_response=assistant_response,
                user_id=user_id,
                chat_id=chat_id,
                llm_client=llm_client,
            )
        except Exception as exc:
            logger.warning("Failed to extract long-term memory: %s", exc)


_memory_manager: ConversationMemoryManager | None = None


def get_memory_manager() -> ConversationMemoryManager:
    """Return a singleton ConversationMemoryManager instance."""
    global _memory_manager
    if _memory_manager is None:
        _memory_manager = ConversationMemoryManager()
    return _memory_manager
