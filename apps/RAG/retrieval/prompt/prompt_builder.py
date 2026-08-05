"""
Step 7 — Prompt builder.

Constructs the prompt sent to the LLM with this structure:

    System instructions
    Retrieved context
    User question
    Answer (left open for the model)

The prompt explicitly instructs the model to answer **only** from the
provided context and to state when the context does not contain an answer.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM_PROMPT = (
    "You are an expert assistant analyzing document context. "
    "Answer the user's question accurately using ONLY the provided context retrieved from the uploaded document."
    "If the answer cannot be found in the context, explicitly state: I cannot find the answer to this question in the uploaded document."
)


class PromptBuilder:
    """
    Build a structured RAG prompt.

    Parameters
    ----------
    system_prompt : str
        Instructions prepended to every prompt.
    max_context_chars : int
        Passed to the context builder (see :mod:`context_builder`).
    include_context_metadata : bool
        Passed to the context builder (see :mod:`context_builder`).
    """

    def __init__(
        self,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        max_context_chars: int = 4000,
        include_context_metadata: bool = True,
    ) -> None:
        self.system_prompt = system_prompt
        self.max_context_chars = max_context_chars
        self.include_context_metadata = include_context_metadata

    def build(
        self,
        question: str,
        context: str,
    ) -> str:
        """
        Compose the full prompt.

        Parameters
        ----------
        question : str
            The user's query.
        context : str
            The retrieved context (may be empty).

        Returns
        -------
        str
            The complete prompt string.
        """
        sections: list[str] = [
            f"<system>\n{self.system_prompt}\n</system>",
        ]

        if context.strip():
            sections.append(f"<context>\n{context.strip()}\n</context>")
        else:
            sections.append(
                "<context>\n(No relevant context was retrieved.)\n</context>"
            )

        sections.append(f"<question>\n{question.strip()}\n</question>")
        sections.append("<answer>\n")

        prompt = "\n\n".join(sections)
        logger.info("Prompt built (%d chars).", len(prompt))
        return prompt

