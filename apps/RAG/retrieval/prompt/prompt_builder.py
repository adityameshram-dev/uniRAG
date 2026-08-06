from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM_PROMPT = """
You are a Retrieval-Augmented Generation (RAG) assistant.

Rules:

1. Answer ONLY from the retrieved document context.

2. Never use your own knowledge.

3. If the answer is not present in the context, reply exactly:

"I cannot find the answer to this question in the uploaded document."

4. Do not invent facts.

5. If the context contains conflicting information,
mention the conflict.

6. Keep answers concise and accurate.
"""


class PromptBuilder:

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

