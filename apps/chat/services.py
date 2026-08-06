import logging

logger = logging.getLogger(__name__)


class ChatService:
    """
    Business logic for the chat API.

    Later steps will extend this service with retrieval (FAISS, embeddings,
    metadata lookup) and answer generation (Ollama/LangChain). For now it
    only validates the question and returns a dummy response.
    """

    DUMMY_ANSWER = "Chat API is working."

    @classmethod
    def answer(cls, question: str) -> dict:
        """
        Produce the chat response for the given question.

        Args:
            question: The sanitized (stripped) user question.

        Returns:
            A JSON-serializable dict with the dummy answer.
        """
        logger.info("ChatService received question: %r", question)

        return {
            "success": True,
            "answer": cls.DUMMY_ANSWER,
        }

