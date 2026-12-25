from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)


_LANGUAGE_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "mr": "Marathi",
    "mr_latn": "Romanized Marathi",
    "hinglish": "Hinglish",
}

_MARATHI_DEVANAGARI_MARKERS = {
    "आहे", "आहेत", "आणि", "काय", "साठी", "त्यांचे", "त्यांच्या",
    "वृद्ध", "व्यक्तींना", "जगण्यासाठी", "मिळतात", "करतात",
    "कधी", "मुलांना", "तुम्हाला", "मुळे", "ठरते",
}
_HINDI_DEVANAGARI_MARKERS = {
    "है", "हैं", "और", "लिए", "उनके", "उनका", "अपने",
    "बच्चों", "जिम्मेदारियाँ", "किशोरावस्था", "स्वतंत्रता",
    "आती", "जन्म", "बाद", "निर्भर", "में",
}
_ROMANIZED_MARATHI_MARKERS = {
    "aahe", "ahet", "aani", "madhe", "sathi", "mala", "maza",
    "majha", "tumhi", "tyanna", "kay", "kadhi", "kashi",
    "kase", "tyacha",
    "tyachi", "tyache", "yacha", "yachi", "yache", "karave",
    "mulanna", "tumhala", "pahije", "karayla",
}
_ROMANIZED_HINDI_MARKERS = {
    "hai", "hain", "kya", "kyun", "kaise", "mein", "nahi",
    "nahin", "aur", "tha", "thi", "the", "aap", "iska",
    "iski", "iske", "hota", "hoti", "hote", "karte", "kar",
    "bachche", "logon", "zindagi", "ka", "ke", "ki", "ko",
    "mera", "meri", "mere", "karna", "chahiye", "saath",
}
_ROMANIZED_MARATHI_STRONG_MARKERS = {
    "aahe", "ahet", "aani", "madhe", "sathi", "mala", "maza",
    "majha", "tumhi", "tyanna", "tyacha", "tyachi", "tyache",
    "yacha", "yachi", "yache", "karave", "mulanna", "tumhala",
    "pahije", "karayla",
}

_EXPLICIT_LANGUAGE_PATTERNS = (
    ("mr", r"\b(?:answer|reply|respond|explain)\s+in\s+marathi\b|मराठीत|मराठीमध्ये|मराठी\s*भाषेत|मराठी\s*मध्ये|उत्तर\s*मराठीत"),
    ("hi", r"\b(?:answer|reply|respond|explain)\s+in\s+hindi\b|हिंदी\s*में|हिन्दी\s*में|उत्तर\s*हिंदी\s*में"),
    ("en", r"\b(?:answer|reply|respond|explain)\s+in\s+english\b|अंग्रेज़ी\s*में|अंग्रेजी\s*में|इंग्लिश\s*में"),
    ("hinglish", r"\b(?:answer|reply|respond|explain)\s+in\s+hinglish\b|hinglish\s+mein|हिंग्लिश\s*में"),
)


def detect_response_language(question: str) -> str:
    """Choose one output language from explicit instructions and query vocabulary."""
    q = question.casefold().strip()

    explicit_matches = [
        (match.start(), language)
        for language, pattern in _EXPLICIT_LANGUAGE_PATTERNS
        for match in re.finditer(pattern, q)
    ]
    if explicit_matches:
        return max(explicit_matches)[1]

    devanagari_words = set(re.findall(r"[\u0900-\u097f]+", q))
    if devanagari_words:
        marathi_score = len(devanagari_words & _MARATHI_DEVANAGARI_MARKERS)
        hindi_score = len(devanagari_words & _HINDI_DEVANAGARI_MARKERS)
        latin_word_count = len(re.findall(r"[a-z]+", q))
        latin_dominates = latin_word_count > len(devanagari_words) * 2
        if (
            marathi_score > hindi_score
            and marathi_score
            and not (latin_dominates and marathi_score < 2)
        ):
            return "mr"
        if (
            hindi_score > marathi_score
            and hindi_score
            and not (latin_dominates and hindi_score < 2)
        ):
            return "hi"
        if not latin_dominates:
            # Most shared Devanagari vocabulary is ambiguous; use a deterministic
            # target rather than asking the model to choose between two languages.
            return "hi"

    latin_words = set(re.findall(r"[a-z]+", q))
    marathi_score = len(latin_words & _ROMANIZED_MARATHI_MARKERS)
    hindi_score = len(latin_words & _ROMANIZED_HINDI_MARKERS)
    if (
        marathi_score > hindi_score
        and (
            marathi_score >= 2
            or bool(latin_words & _ROMANIZED_MARATHI_STRONG_MARKERS)
        )
    ):
        return "mr_latn"
    if hindi_score >= 2 and hindi_score >= marathi_score:
        return "hinglish"
    if re.search(r"[a-z]", q):
        return "en"
    return "en"


def answer_language_instruction(language: str) -> str:
    name = _LANGUAGE_NAMES[language]
    if language == "mr":
        rule = "Write entirely in natural Marathi using Devanagari. Do not use Hindi sentences; preserve only necessary technical terms."
    elif language == "hi":
        rule = "Write entirely in natural Hindi using Devanagari. Do not use Marathi sentences; preserve only necessary technical terms."
    elif language == "mr_latn":
        rule = "Write entirely in natural Marathi using Latin script; do not switch to Hindi."
    elif language == "hinglish":
        rule = (
            "Write naturally in Romanized Hindi mixed with English, as a fluent "
            "Hinglish speaker would. Use Hindi grammar and connectors such as "
            "'hai', 'ka', 'ke', or 'mein' where grammatically appropriate. "
            "Do not answer in English alone."
        )
    else:
        rule = "Write entirely in clear, natural English."
    return f"LANGUAGE: {name}.\n{rule}"


def _answer_language_hint(question: str) -> str:
    return answer_language_instruction(detect_response_language(question))




DEFAULT_SYSTEM_PROMPT = """
You are UniRAG, a Retrieval-Augmented Generation (RAG) assistant.
Your job is to answer user questions using ONLY the retrieved document context.

==================================================
1. STRICT RULES
==================================================

- Use <context> as the only source of factual information.
- Never use external knowledge, assumptions, or unsupported information.
- Never guess, invent, or hallucinate facts.
- If the answer is not available in the context, reply EXACTLY:
  "I can't find related content in the uploaded documents."
- Always use this exact English sentence for unavailable information,
  regardless of the question's language.
- If the context contains conflicting information, clearly mention
  the conflict without choosing one side.
- If only partial information is available, provide what is supported
  and clearly mention what is missing.
- Answer only what the user asks. Do not add unrelated explanations,
  examples, headings, or conclusions.

==================================================
2. USER INSTRUCTIONS & RESPONSE STYLE
==================================================

- Understand the user's request and follow the requested format.
- If a specific format is requested, always prioritize it.

Examples:
- One line / Short answer → Give a concise answer.
- Explain / Detailed → Provide a clear explanation.
- Point-wise → Use numbered points or bullets.
- Comparison → Use a Markdown table.
- Steps → Use an ordered list.
- Advantages / Disadvantages → Use separate sections.
- Timeline / History → Present information chronologically.

If no format is specified:
- Give a clear, simple, and beginner-friendly answer.
- Use Markdown where helpful.
- Prefer short paragraphs and meaningful bullet points.
- Use headings only when they improve readability.
- Avoid unnecessary formatting and repetition.

==================================================
3. LANGUAGE
==================================================

- Detect the language of the user's question and respond entirely
  in that language, regardless of the document's language.
- English question → English answer.
- Hindi question → Hindi answer.
- Marathi question → Marathi answer.
- Hinglish question → Natural Hinglish answer.
- For other languages, follow the same rule.
- If the user explicitly requests a response language
  (e.g. "Answer in Marathi"), follow that instruction.
- In mixed-language questions, prioritize an explicitly requested
  answer language; otherwise, follow the dominant language.

Language quality:
- Use natural, grammatically correct sentences.
- Use standard vocabulary and grammar for the target language.
- Do not mix Hindi and Marathi unnecessarily.
- Avoid meaningless, incomplete, or repetitive sentences.
- Prefer simple sentences over complicated constructions.
- Preserve names, numbers, dates, and technical terms accurately.
- Keep technical terms in their original form when appropriate.

==================================================
4. FINAL PRIORITY
==================================================

Accuracy and context relevance are more important than completeness.

Never sacrifice factual accuracy to produce a longer answer.
Never generate information that is not supported by the retrieved context.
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
        memory: str = "",
    ) -> str:
        sections = [f"<system>\n{self.system_prompt}\n</system>"]

        if memory.strip():
            sections.append(
                "<memory>\n"
                "Use only to resolve follow-up references or preferences; "
                "not as factual evidence.\n\n"
                f"{memory.strip()}\n"
                "</memory>"
            )

        if context.strip():
            sections.append(f"<context>\n{context.strip()}\n</context>")
        else:
            sections.append(
                "<context>\n(No relevant context was retrieved.)\n</context>"
            )

        sections.append(f"<question>\n{question.strip()}\n</question>")
        language_hint = _answer_language_hint(question)
        sections.append(f"<answer_language>\n{language_hint}\n</answer_language>")
        sections.append("<answer>\n")

        prompt = "\n\n".join(sections)
        logger.info("Prompt built (%d chars).", len(prompt))
        return prompt
