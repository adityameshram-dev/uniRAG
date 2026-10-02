import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.RAG.memory.short_term import ShortTermMemory
from apps.RAG.memory.long_term import LongTermMemory
from apps.RAG.memory.memory_retriever import MemoryRetriever
from apps.RAG.memory.conversation import QueryRewriter, ConversationMemoryManager
from apps.RAG.pipeline import run_rag_pipeline, answer_query
from apps.RAG.retrieval.rag_service import RAGConfig, RAGService
from apps.workspace.models import Chat, ChatMessage

User = get_user_model()


class ShortTermMemoryTests(TestCase):
    def setUp(self):
        self.memory = ShortTermMemory(default_max_turns=3)
        self.user = User.objects.create_user(username="short_term_user", password="pwd")
        self.chat = Chat.objects.create(user=self.user, title="Test Chat")

    def test_empty_chat_history(self):
        self.assertEqual(self.memory.get_history(None), [])
        self.assertEqual(self.memory.get_history(99999), [])
        self.assertEqual(self.memory.get_formatted_history(None), "")

    def test_in_memory_buffer(self):
        self.memory.add_turn(self.chat.id, "Hello", "Hi there!")
        history = self.memory.get_history(self.chat.id)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0], {"role": "user", "content": "Hello"})
        self.assertEqual(history[1], {"role": "assistant", "content": "Hi there!"})

        formatted = self.memory.get_formatted_history(self.chat.id)
        self.assertIn("User: Hello", formatted)
        self.assertIn("Assistant: Hi there!", formatted)

    def test_load_from_db_chat_message(self):
        ChatMessage.objects.create(chat=self.chat, role="user", content="Question 1")
        ChatMessage.objects.create(chat=self.chat, role="assistant", content="Answer 1")
        ChatMessage.objects.create(chat=self.chat, role="user", content="Question 2")
        ChatMessage.objects.create(chat=self.chat, role="assistant", content="Answer 2")

        history = self.memory.get_history(self.chat.id, max_turns=2)
        self.assertEqual(len(history), 4)
        self.assertEqual(history[0]["content"], "Question 1")
        self.assertEqual(history[3]["content"], "Answer 2")

    def test_clear_history(self):
        self.memory.add_turn(self.chat.id, "Q", "A")
        self.memory.clear(self.chat.id)
        self.assertEqual(self.memory._session_history.get(str(self.chat.id)), None)


class LongTermMemoryTests(TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.storage_path = Path(self.test_dir) / "test_memory.json"
        self.ltm = LongTermMemory(storage_path=self.storage_path)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_add_and_get_memories(self):
        rec1 = self.ltm.add_memory("User likes bullet points", user_id=1, category="preference")
        rec2 = self.ltm.add_memory("Transformers use self-attention", user_id=1, category="fact")
        rec3 = self.ltm.add_memory("Other user memory", user_id=2, category="fact")

        user1_memories = self.ltm.get_memories(user_id=1)
        self.assertEqual(len(user1_memories), 2)

        prefs = self.ltm.get_memories(user_id=1, category="preference")
        self.assertEqual(len(prefs), 1)
        self.assertEqual(prefs[0]["content"], "User likes bullet points")

    def test_deduplication(self):
        self.ltm.add_memory("User likes concise answers", user_id=1)
        self.ltm.add_memory("User likes concise answers", user_id=1)
        self.assertEqual(len(self.ltm.get_memories(user_id=1)), 1)

    def test_extract_and_store_preference(self):
        query = "Please remember that I prefer short, bullet-point answers."
        answer = "Understood. I will keep answers brief."
        extracted = self.ltm.extract_and_store(query, answer, user_id=1)
        self.assertTrue(len(extracted) >= 1)
        self.assertEqual(extracted[0]["category"], "preference")

    def test_extract_and_store_conceptual_takeaway(self):
        query = "What is Convolutional Neural Network?"
        answer = (
            "A Convolutional Neural Network (CNN) is a type of deep learning model designed for computer vision. "
            "It uses convolutional layers to extract spatial features from images."
        )
        extracted = self.ltm.extract_and_store(query, answer, user_id=1)
        self.assertTrue(len(extracted) >= 1)
        self.assertEqual(extracted[0]["category"], "summary")
        self.assertIn("Convolutional Neural Network", extracted[0]["content"])


class QueryRewriterTests(TestCase):
    def setUp(self):
        self.rewriter = QueryRewriter()

    def test_is_follow_up(self):
        self.assertTrue(self.rewriter.is_follow_up("What are its types?"))
        self.assertTrue(self.rewriter.is_follow_up("How does it work?"))
        self.assertTrue(self.rewriter.is_follow_up("Explain more about this"))
        self.assertTrue(self.rewriter.is_follow_up("Why?"))
        self.assertFalse(self.rewriter.is_follow_up("What is artificial intelligence and its history?"))

    def test_heuristic_rewrite(self):
        history = "User: What is Transformer architecture?\nAssistant: It is a deep learning model based on attention."
        query = "What are its types?"
        rewritten = self.rewriter.rewrite(query, formatted_history=history)
        self.assertIn("Transformer architecture", rewritten)
        self.assertIn("types", rewritten)

    def test_standalone_query_unmodified(self):
        history = "User: What is Machine Learning?\nAssistant: Machine learning is..."
        query = "What is Deep Learning?"
        rewritten = self.rewriter.rewrite(query, formatted_history=history)
        self.assertEqual(rewritten, query)


class MemoryRetrieverTests(TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.storage_path = Path(self.test_dir) / "retriever_test.json"
        self.ltm = LongTermMemory(storage_path=self.storage_path)
        self.retriever = MemoryRetriever(long_term_memory=self.ltm, default_threshold=0.2)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_retrieve_relevant_memory(self):
        self.ltm.add_memory("User is studying quantum computing algorithms", user_id=1, category="fact")
        self.ltm.add_memory("User loves pasta recipes and Italian cuisine", user_id=1, category="preference")

        # Query about quantum computing should match the first memory
        results = self.retriever.retrieve("quantum algorithms in computer science", user_id=1)
        self.assertTrue(len(results) >= 1)
        self.assertIn("quantum computing", results[0]["content"])

    def test_empty_memory_safe(self):
        results = self.retriever.retrieve("anything", user_id=999)
        self.assertEqual(results, [])
        formatted = self.retriever.format_memories_for_prompt(results)
        self.assertEqual(formatted, "")


class RAGPipelineIntegrationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="pipeline_user", password="pwd")
        self.chat = Chat.objects.create(user=self.user, title="RAG Memory Chat")

    def test_single_turn_rag_with_memory(self):
        # Mock LLM and searcher for deterministic pipeline testing
        mock_service = RAGService()
        mock_service._generate_answer = MagicMock(
            return_value="Machine Learning is a subset of artificial intelligence."
        )
        mock_service.searcher.search = MagicMock(
            return_value=(
                [[0.12]],
                [[0]],
            )
        )
        mock_service.metadata_retriever.retrieve = MagicMock(
            return_value=[
                {
                    "chunk_text": "Machine learning enables computers to learn from data.",
                    "file_name": "ai.pdf",
                    "page": 1,
                    "chat_id": self.chat.id,
                    "user_id": self.user.id,
                }
            ]
        )

        config = RAGConfig(chat_id=self.chat.id, user_id=self.user.id)
        result = run_rag_pipeline(
            query="What is Machine Learning?",
            config=config,
            rag_service=mock_service,
        )

        self.assertIn("Machine Learning", result["answer"])
        self.assertTrue(len(result["sources"]) >= 1)
        self.assertIn("retrieved_chunks", result)

    def test_multi_turn_rag_with_memory_and_follow_up(self):
        mock_service = RAGService()
        mock_service._generate_answer = MagicMock(
            side_effect=[
                "Transformer is a neural network model using self-attention mechanisms.",
                "The main types of Transformer models are Encoder-only, Decoder-only, and Encoder-Decoder.",
            ]
        )
        mock_service.searcher.search = MagicMock(
            return_value=(
                [[0.15]],
                [[0]],
            )
        )
        mock_service.metadata_retriever.retrieve = MagicMock(
            return_value=[
                {
                    "chunk_text": "Transformers can be encoder-only (BERT), decoder-only (GPT), or both (T5).",
                    "file_name": "transformer.pdf",
                    "chat_id": self.chat.id,
                    "user_id": self.user.id,
                }
            ]
        )

        config = RAGConfig(chat_id=self.chat.id, user_id=self.user.id)

        # Turn 1: Initial Question
        res1 = run_rag_pipeline(
            query="What is Transformer architecture?",
            config=config,
            rag_service=mock_service,
        )
        self.assertIn("Transformer", res1["answer"])

        # Turn 2: Follow-up Question
        res2 = run_rag_pipeline(
            query="What are its types?",
            config=config,
            rag_service=mock_service,
        )

        # Check that follow-up was contextually rewritten
        self.assertIsNotNone(res2["rewritten_query"])
        self.assertIn("Transformer architecture", res2["rewritten_query"])
        self.assertIn("types", res2["rewritten_query"].lower())
        self.assertTrue(res2["memory_used"])

    def test_rag_service_delegates_to_pipeline_by_default(self):
        mock_service = RAGService()
        mock_service._generate_answer = MagicMock(return_value="Answer from memory RAG.")
        mock_service.searcher.search = MagicMock(
            return_value=([[0.2]], [[0]])
        )
        mock_service.metadata_retriever.retrieve = MagicMock(
            return_value=[
                {
                    "chunk_text": "Content",
                    "file_name": "doc.pdf",
                    "chat_id": self.chat.id,
                    "user_id": self.user.id,
                }
            ]
        )

        config = RAGConfig(chat_id=self.chat.id, user_id=self.user.id)
        # Calling RAGService.answer with default use_memory=True
        result = mock_service.answer("What is the content?", config=config)

        self.assertEqual(result["answer"], "Answer from memory RAG.")
        self.assertIn("search_query", result)
