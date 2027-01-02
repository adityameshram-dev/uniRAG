import io
import json
import os
import socket
import urllib.error
import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import faiss
import numpy as np
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings

from apps.RAG.memory.short_term import ShortTermMemory
from apps.RAG.memory.long_term import LongTermMemory
from apps.RAG.memory.memory_retriever import MemoryRetriever
from apps.RAG.memory.conversation import QueryRewriter, ConversationMemoryManager
from apps.RAG.pipeline import run_rag_pipeline, answer_query
from apps.RAG.retrieval.rag_service import RAGConfig, RAGService
from apps.RAG.retrieval.rag_service import _answer_validation_issue
from apps.RAG.retrieval.metadata_retriever import MetadataRetriever
from apps.RAG.retrieval.exceptions import (
    EmptyIndexError,
    EmbeddingError,
    EmbeddingModelMismatchError,
    LLMConnectionError,
    LLMResponseError,
    LLMTimeoutError,
    MetadataNotFoundError,
)
from apps.RAG.retrieval.llm.ollama_client import OllamaClient
from apps.RAG.retrieval.prompt.prompt_builder import (
    PromptBuilder,
    detect_response_language,
)
from apps.RAG.preprocessing.metadata import get_language
from apps.RAG.retrieval.search import SimilaritySearcher
from apps.RAG.retrieval.filters import (
    apply_filters,
    filter_by_document,
    filter_by_file_type,
)
from apps.RAG.retrieval.query_embedder import generate_query_embedding
from apps.RAG.vectorstore.faiss_store import FAISSStore
from apps.RAG.vectorstore.index import VectorIndexer
from apps.RAG.retrieval.loader import IndexLoader
from apps.workspace.models import Chat, ChatMessage

User = get_user_model()


class RetrievalUnitTests(TestCase):
    def test_faiss_store_indexer_and_loader_use_configured_path_outside_project_cwd(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with (
            tempfile.TemporaryDirectory() as store_directory,
            tempfile.TemporaryDirectory() as other_cwd,
        ):
            original_cwd = Path.cwd()
            store_path = Path(store_directory)
            try:
                with override_settings(VECTORSTORE_DIR=store_path):
                    os.chdir(other_cwd)
                    store = FAISSStore()
                    indexer = VectorIndexer()
                    indexer.add_embeddings(
                        np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32),
                        [{"chunk_text": "Stored in the configured directory"}],
                    )

                    loader = IndexLoader()
                    self.assertEqual(loader.get_index().ntotal, 1)
                    self.assertEqual(
                        loader.get_metadata()["0"]["chunk_text"],
                        "Stored in the configured directory",
                    )

                self.assertTrue((store_path / "index.faiss").exists())
                self.assertTrue((store_path / "metadata.json").exists())
                self.assertEqual(store.store_path, str(store_path))
                self.assertFalse(
                    Path(other_cwd, "apps", "RAG", "vectorstore_data").exists()
                )
            finally:
                os.chdir(original_cwd)

    def test_get_index_loader_retargets_when_vectorstore_dir_changes(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION
        from apps.RAG.retrieval.loader import get_index_loader

        previous_instance = IndexLoader._instance
        try:
            IndexLoader._instance = None
            with (
                tempfile.TemporaryDirectory() as dir_a,
                tempfile.TemporaryDirectory() as dir_b,
            ):
                path_a = Path(dir_a)
                path_b = Path(dir_b)

                with override_settings(VECTORSTORE_DIR=path_a):
                    VectorIndexer().add_embeddings(
                        np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32),
                        [{"chunk_text": "From store A"}],
                    )
                    loader_a = get_index_loader()
                    self.assertEqual(Path(loader_a.index_path).parent.resolve(), path_a.resolve())
                    self.assertEqual(loader_a.get_metadata()["0"]["chunk_text"], "From store A")

                with override_settings(VECTORSTORE_DIR=path_b):
                    VectorIndexer().add_embeddings(
                        np.full((1, EMBEDDING_DIMENSION), 2.0, dtype=np.float32),
                        [{"chunk_text": "From store B"}],
                    )
                    loader_b = get_index_loader()
                    self.assertEqual(Path(loader_b.index_path).parent.resolve(), path_b.resolve())
                    self.assertEqual(loader_b.get_metadata()["0"]["chunk_text"], "From store B")
        finally:
            IndexLoader._instance = previous_instance

    def test_chat_vector_purge_uses_configured_path_outside_project_cwd(self):
        from apps.workspace.views import _purge_chat_document_vectors

        with (
            tempfile.TemporaryDirectory() as store_directory,
            tempfile.TemporaryDirectory() as other_cwd,
        ):
            original_cwd = Path.cwd()
            store_path = Path(store_directory)
            index = faiss.IndexFlatL2(2)
            index.add(np.asarray([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32))
            faiss.write_index(index, str(store_path / "index.faiss"))
            (store_path / "metadata.json").write_text(
                json.dumps(
                    {
                        "0": {"user_id": 1, "chat_id": 10},
                        "1": {"user_id": 2, "chat_id": 20},
                    }
                ),
                encoding="utf-8",
            )

            try:
                with override_settings(VECTORSTORE_DIR=store_path):
                    os.chdir(other_cwd)
                    _purge_chat_document_vectors(user_id=1, chat_id=10)

                rebuilt_index = faiss.read_index(str(store_path / "index.faiss"))
                self.assertEqual(rebuilt_index.ntotal, 1)
                self.assertTrue(
                    np.allclose(
                        rebuilt_index.reconstruct(0),
                        np.asarray([0.0, 1.0], dtype=np.float32),
                    )
                )
                self.assertEqual(
                    json.loads((store_path / "metadata.json").read_text(encoding="utf-8")),
                    {"0": {"user_id": 2, "chat_id": 20}},
                )
            finally:
                os.chdir(original_cwd)

    def test_query_embedder_rejects_empty_query(self):
        with self.assertRaisesRegex(EmbeddingError, "Cannot embed an empty query"):
            generate_query_embedding("   ")

    def test_scoped_search_treats_missing_metadata_on_empty_index_as_no_documents(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as store_directory:
            store_path = Path(store_directory)
            loader = IndexLoader(
                index_path=store_path / "index.faiss",
                metadata_path=store_path / "metadata.json",
                dimension=EMBEDDING_DIMENSION,
            )
            searcher = SimilaritySearcher(loader=loader)

            self.assertFalse((store_path / "metadata.json").exists())
            with self.assertRaises(EmptyIndexError):
                searcher.search(
                    np.ones(EMBEDDING_DIMENSION, dtype=np.float32),
                    chat_id=123,
                    user_id=456,
                )

    def test_scoped_search_rejects_empty_metadata_for_nonempty_index(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as store_directory:
            store_path = Path(store_directory)
            loader = IndexLoader(
                index_path=store_path / "index.faiss",
                metadata_path=store_path / "metadata.json",
                dimension=EMBEDDING_DIMENSION,
            )
            loader.get_index().add(
                np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32)
            )
            (store_path / "metadata.json").write_text("{}", encoding="utf-8")
            searcher = SimilaritySearcher(loader=loader)

            with self.assertRaises(MetadataNotFoundError):
                searcher.search(
                    np.ones(EMBEDDING_DIMENSION, dtype=np.float32),
                    chat_id=123,
                    user_id=456,
                )

    def test_unscoped_search_rejects_empty_metadata_for_nonempty_index(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as store_directory:
            store_path = Path(store_directory)
            loader = IndexLoader(
                index_path=store_path / "index.faiss",
                metadata_path=store_path / "metadata.json",
                dimension=EMBEDDING_DIMENSION,
            )
            loader.get_index().add(
                np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32)
            )
            (store_path / "metadata.json").write_text("{}", encoding="utf-8")
            searcher = SimilaritySearcher(loader=loader)

            with self.assertRaises(MetadataNotFoundError):
                searcher.search(
                    np.ones(EMBEDDING_DIMENSION, dtype=np.float32)
                )

    def test_indexer_refuses_to_append_when_metadata_ids_are_misaligned(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as directory:
            store_path = Path(directory)
            index = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
            index.add(np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32))
            faiss.write_index(index, str(store_path / "index.faiss"))
            FAISSStore(store_path=store_path).save_manifest()
            (store_path / "metadata.json").write_text(
                json.dumps({"1": {"chunk_text": "Misaligned record"}}),
                encoding="utf-8",
            )

            with override_settings(VECTORSTORE_DIR=store_path):
                with self.assertRaises(MetadataNotFoundError):
                    VectorIndexer().add_embeddings(
                        np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32),
                        [{"chunk_text": "New record"}],
                    )

            persisted_index = faiss.read_index(str(store_path / "index.faiss"))
            persisted_metadata = json.loads(
                (store_path / "metadata.json").read_text(encoding="utf-8")
            )
            self.assertEqual(persisted_index.ntotal, 1)
            self.assertEqual(persisted_metadata, {"1": {"chunk_text": "Misaligned record"}})

    def test_indexer_rejects_non_dict_metadata_for_single_embedding(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as store_directory:
            store_path = Path(store_directory)
            with override_settings(VECTORSTORE_DIR=store_path):
                indexer = VectorIndexer()
                with self.assertRaisesRegex(MetadataNotFoundError, "metadata records must be dictionaries"):
                    indexer.add_embedding(
                        np.ones(EMBEDDING_DIMENSION, dtype=np.float32),
                        "invalid metadata",
                    )

            persisted_index = faiss.read_index(str(store_path / "index.faiss"))
            self.assertEqual(persisted_index.ntotal, 0)
            self.assertFalse((store_path / "metadata.json").exists())

    def test_indexer_rejects_non_dict_metadata_in_batch(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as store_directory:
            store_path = Path(store_directory)
            with override_settings(VECTORSTORE_DIR=store_path):
                indexer = VectorIndexer()
                with self.assertRaisesRegex(MetadataNotFoundError, "metadata records must be dictionaries"):
                    indexer.add_embeddings(
                        np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32),
                        ["invalid metadata"],
                    )

            persisted_index = faiss.read_index(str(store_path / "index.faiss"))
            self.assertEqual(persisted_index.ntotal, 0)
            self.assertFalse((store_path / "metadata.json").exists())

    def test_scoped_search_rejects_partial_metadata_for_nonempty_index(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as store_directory:
            store_path = Path(store_directory)
            loader = IndexLoader(
                index_path=store_path / "index.faiss",
                metadata_path=store_path / "metadata.json",
                dimension=EMBEDDING_DIMENSION,
            )
            loader.get_index().add(
                np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32)
            )
            (store_path / "metadata.json").write_text(
                json.dumps({"1": {"user_id": 9, "chat_id": 10}}),
                encoding="utf-8",
            )
            searcher = SimilaritySearcher(loader=loader)

            with self.assertRaises(MetadataNotFoundError):
                searcher.search(
                    np.ones(EMBEDDING_DIMENSION, dtype=np.float32),
                    chat_id=10,
                    user_id=9,
                )

    def test_search_rejects_non_dict_metadata_for_nonempty_index(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as store_directory:
            store_path = Path(store_directory)
            loader = IndexLoader(
                index_path=store_path / "index.faiss",
                metadata_path=store_path / "metadata.json",
                dimension=EMBEDDING_DIMENSION,
            )
            loader.get_index().add(
                np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32)
            )
            (store_path / "metadata.json").write_text(
                json.dumps({"0": "invalid record"}),
                encoding="utf-8",
            )
            searcher = SimilaritySearcher(loader=loader)

            with self.assertRaises(MetadataNotFoundError):
                searcher.search(np.ones(EMBEDDING_DIMENSION, dtype=np.float32))

    @patch(
        "apps.RAG.retrieval.query_embedder.generate_embeddings",
        return_value=np.ones((1, 1024), dtype=np.float32),
    )
    def test_query_embedder_returns_a_one_dimensional_vector(self, generate_embeddings):
        vector = generate_query_embedding("What is UniRAG?")

        generate_embeddings.assert_called_once_with(["What is UniRAG?"])
        self.assertEqual(vector.shape, (1024,))
        self.assertEqual(vector.dtype, np.float32)

    @patch(
        "apps.RAG.retrieval.query_embedder.generate_embeddings",
        return_value=np.asarray([[np.nan] * 1024], dtype=np.float32),
    )
    def test_query_embedder_rejects_non_finite_values(self, _generate_embeddings):
        with self.assertRaisesRegex(
            EmbeddingError,
            "contains non-finite values",
        ):
            generate_query_embedding("What is UniRAG?")

    @patch(
        "apps.RAG.retrieval.query_embedder.generate_embeddings",
        return_value=np.ones((1, 768), dtype=np.float32),
    )
    def test_query_embedder_rejects_wrong_embedding_shape(self, _generate_embeddings):
        with self.assertRaisesRegex(EmbeddingError, "1024-dimensional"):
            generate_query_embedding("What is UniRAG?")

    def test_filters_require_matching_owner_for_user_scope(self):
        records = [
            {"user_id": 1, "chat_id": 10},
            {"user_id": 2, "chat_id": 10},
            {"chat_id": 10},
        ]

        filtered = apply_filters(records, {"user_id": 1, "chat_id": 10})

        self.assertEqual(filtered, [{"user_id": 1, "chat_id": 10}])

    def test_document_filter_matches_filename_or_stored_name(self):
        record = {"filename": "notes.pdf", "stored_as": "notes_ab12.pdf"}

        self.assertTrue(filter_by_document(record, "NOTES.PDF"))
        self.assertTrue(filter_by_document(record, "ab12"))
        self.assertTrue(filter_by_document(record, ""))

    def test_file_type_filter_uses_extension_fallback(self):
        record = {"extension": ".pdf"}

        self.assertTrue(filter_by_file_type(record, "pdf"))
        self.assertFalse(filter_by_file_type(record, "docx"))

    def test_unknown_and_empty_filters_do_not_remove_records(self):
        records = [{"chat_id": 10}, {"chat_id": 20}]

        self.assertEqual(apply_filters(records, {"unknown": "value"}), records)
        self.assertEqual(apply_filters(records, {"chat_id": "  "}), records)


class OllamaUnitTests(TestCase):
    def test_client_rejects_non_positive_timeout(self):
        with self.assertRaisesRegex(ValueError, "timeout must be greater"):
            OllamaClient(timeout=0)

    def test_parse_response_accepts_exact_text_and_trims_whitespace(self):
        response = OllamaClient._parse_response(
            json.dumps({"response": "  grounded answer  "})
        )

        self.assertEqual(response, "grounded answer")

    def test_parse_response_rejects_empty_or_unexpected_payload(self):
        invalid_payloads = (
            "{}",
            '{"response": ""}',
            '{"response": 42}',
            '{"error": "model unavailable"}',
            "not-json",
        )

        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(LLMResponseError):
                    OllamaClient._parse_response(payload)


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

    def test_load_from_db_keeps_creation_order_when_message_timestamps_tie(self):
        expected = ["Question 1", "Answer 1", "Question 2", "Answer 2"]
        for role, content in zip(
            ("user", "assistant", "user", "assistant"),
            expected,
        ):
            ChatMessage.objects.create(chat=self.chat, role=role, content=content)

        first_timestamp = ChatMessage.objects.filter(chat=self.chat).first().created_at
        ChatMessage.objects.filter(chat=self.chat).update(created_at=first_timestamp)

        history = self.memory.get_history(self.chat.id, max_turns=2)

        self.assertEqual([message["content"] for message in history], expected)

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

    def test_default_long_term_memory_uses_configured_vectorstore_dir_outside_cwd(self):
        with (
            tempfile.TemporaryDirectory() as store_directory,
            tempfile.TemporaryDirectory() as other_cwd,
        ):
            original_cwd = Path.cwd()
            store_path = Path(store_directory)
            try:
                with override_settings(VECTORSTORE_DIR=store_path):
                    os.chdir(other_cwd)
                    ltm = LongTermMemory()
                    ltm.add_memory("Desktop mode memory item", user_id=42, chat_id=9)

                expected_file = store_path / "long_term_memory.json"
                self.assertTrue(expected_file.exists())
                self.assertFalse(
                    Path(other_cwd, "apps", "RAG", "vectorstore_data").exists()
                )
                saved = json.loads(expected_file.read_text(encoding="utf-8"))
                self.assertEqual(len(saved), 1)
                self.assertEqual(saved[0]["content"], "Desktop mode memory item")
            finally:
                os.chdir(original_cwd)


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
        client = MagicMock()
        client.generate.return_value = query
        rewriter = QueryRewriter(ollama_client=client)
        rewritten = rewriter.rewrite(query, formatted_history=history)
        self.assertIn("Transformer architecture", rewritten)
        self.assertIn("types", rewritten)
        client.generate.assert_called_once()

    def test_standalone_query_unmodified(self):
        history = "User: What is Machine Learning?\nAssistant: Machine learning is..."
        query = "What is Deep Learning?"
        client = MagicMock()
        self.rewriter.ollama_client = client
        rewritten = self.rewriter.rewrite(query, formatted_history=history)
        self.assertEqual(rewritten, query)
        client.generate.assert_not_called()

    def test_short_standalone_concept_question_does_not_trigger_rewrite(self):
        self.assertFalse(self.rewriter.is_follow_up("What is Machine Learning?"))
        self.assertFalse(self.rewriter.is_follow_up("What is the content?"))
        self.assertTrue(self.rewriter.is_follow_up("Why?"))
        self.assertTrue(self.rewriter.is_follow_up("types?"))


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

    def test_analysis_modes_return_no_result_for_fresh_store_without_metadata(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        for analysis_mode, query in (
            (True, "Give me a summary of my documents"),
            (False, "What is the average value in my documents?"),
        ):
            with self.subTest(analysis_mode=analysis_mode):
                with tempfile.TemporaryDirectory() as store_directory:
                    store_path = Path(store_directory)
                    loader = IndexLoader(
                        index_path=store_path / "index.faiss",
                        metadata_path=store_path / "metadata.json",
                        dimension=EMBEDDING_DIMENSION,
                    )
                    service = RAGService(
                        loader=loader,
                        searcher=SimilaritySearcher(loader=loader),
                        metadata_retriever=MetadataRetriever(loader=loader),
                    )

                    with patch(
                        "apps.RAG.retrieval.query_embedder.generate_query_embedding",
                        return_value=np.ones(EMBEDDING_DIMENSION, dtype=np.float32),
                    ):
                        result = run_rag_pipeline(
                            query=query,
                            config=RAGConfig(
                                chat_id=self.chat.id,
                                user_id=self.user.id,
                                analysis_mode=analysis_mode,
                            ),
                            rag_service=service,
                            use_memory=False,
                        )

                    self.assertEqual(
                        result["answer"],
                        "I can't find related content in the uploaded documents.",
                    )
                    self.assertEqual(result["sources"], [])
                    self.assertEqual(result["retrieved_chunks"], [])

    def test_analysis_mode_rejects_partial_faiss_metadata_before_using_tables(self):
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION
        from apps.RAG.retrieval.exceptions import MetadataNotFoundError

        valid_table = {
            "extension": ".docx",
            "user_id": self.user.id,
            "chat_id": self.chat.id,
            "chunk_text": (
                "[TABLE START]\n"
                "Header: Student Name | Roll Number | Percentage\n"
                "Row 1: Alpha Student | 101 | 80%\n"
                "Row 2: Beta Student | 102 | 95%\n"
                "[TABLE END]"
            ),
        }
        for analysis_mode, query in (
            (True, "Who scored the highest percentage?"),
            (False, "Who scored the highest percentage?"),
        ):
            with self.subTest(analysis_mode=analysis_mode):
                loader = MagicMock()
                loader.get_index.return_value = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
                loader.get_index.return_value.add(
                    np.ones((2, EMBEDDING_DIMENSION), dtype=np.float32)
                )
                loader.get_metadata.return_value = {"0": valid_table}
                loader.ensure_fresh.return_value = None
                service = RAGService(
                    loader=loader,
                    searcher=SimilaritySearcher(loader=loader),
                    metadata_retriever=MetadataRetriever(loader=loader),
                )

                with patch(
                    "apps.RAG.retrieval.query_embedder.generate_query_embedding",
                    return_value=np.ones(EMBEDDING_DIMENSION, dtype=np.float32),
                ):
                    with self.assertRaises(MetadataNotFoundError):
                        run_rag_pipeline(
                            query=query,
                            config=RAGConfig(
                                chat_id=self.chat.id,
                                user_id=self.user.id,
                                analysis_mode=analysis_mode,
                            ),
                            rag_service=service,
                            use_memory=False,
                        )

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

    @patch.object(QueryRewriter, "_rewrite_with_llm", return_value=None)
    def test_multi_turn_rag_with_memory_and_follow_up(self, rewrite_with_llm):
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
        rewrite_with_llm.assert_called_once()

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


class _FakeHTTPResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


class OllamaClientTests(TestCase):
    @patch("apps.RAG.retrieval.llm.ollama_client.urllib.request.urlopen")
    def test_generation_options_and_think_are_sent(self, urlopen):
        urlopen.return_value = _FakeHTTPResponse(
            b'{"response":"The meeting is Monday."}'
        )

        answer = OllamaClient().generate(
            "question",
            think=False,
            temperature=0.2,
            num_predict=48,
        )

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(answer, "The meeting is Monday.")
        self.assertIs(payload["think"], False)
        self.assertEqual(payload["options"]["temperature"], 0.2)
        self.assertEqual(payload["options"]["num_predict"], 48)

    @patch("apps.RAG.retrieval.llm.ollama_client.urllib.request.urlopen")
    def test_per_request_timeout_overrides_client_default(self, urlopen):
        urlopen.return_value = _FakeHTTPResponse(b'{"response":"Answer"}')

        OllamaClient(timeout=180).generate("question", request_timeout=15)

        self.assertEqual(urlopen.call_args.kwargs["timeout"], 15)

    @patch("apps.RAG.retrieval.llm.ollama_client.urllib.request.urlopen")
    def test_connection_failure_is_classified(self, urlopen):
        urlopen.side_effect = urllib.error.URLError(
            ConnectionRefusedError("connection refused")
        )
        with self.assertRaises(LLMConnectionError):
            OllamaClient().generate("question")

    @patch("apps.RAG.retrieval.llm.ollama_client.urllib.request.urlopen")
    def test_read_timeout_is_classified(self, urlopen):
        urlopen.return_value = _FakeHTTPResponse(socket.timeout("read timed out"))
        with self.assertRaises(LLMTimeoutError):
            OllamaClient(timeout=3).generate("question")

    @patch("apps.RAG.retrieval.llm.ollama_client.urllib.request.urlopen")
    def test_http_api_error_is_not_reported_as_connection_failure(self, urlopen):
        urlopen.side_effect = urllib.error.HTTPError(
            "http://localhost:11434/api/generate",
            404,
            "Not Found",
            {},
            io.BytesIO(b'{"error":"model not found"}'),
        )
        with self.assertRaisesRegex(LLMResponseError, "model not found"):
            OllamaClient().generate("question")

    def test_malformed_empty_and_unexpected_responses_are_rejected(self):
        for body in ("not json", "{}", '{"response":"  "}', "[]"):
            with self.subTest(body=body), self.assertRaises(LLMResponseError):
                OllamaClient._parse_response(body)


class MultilingualRAGRegressionTests(TestCase):
    def test_response_language_detection_for_required_queries(self):
        queries = (
            ("किशोरावस्था में स्वतंत्रता के साथ कौन-सी जिम्मेदारियाँ आती हैं?", "hi"),
            ("वृद्ध व्यक्तींना अर्थपूर्ण जीवन जगण्यासाठी कोणत्या गोष्टी मदत करतात?", "mr"),
            ("What responsibilities do adults need to balance?", "en"),
            ("Career choose karte time education aur abilities ka kya role hota hai?", "hinglish"),
            ("Mala madat havi aahe.", "mr_latn"),
            ("कृपया उत्तर हिंदी में दें।", "hi"),
            ("What can younger generations learn from older adults? उत्तर मराठीत द्या.", "mr"),
            ("जन्म के बाद बच्चे किन लोगों पर सबसे अधिक निर्भर रहते हैं? Answer in English.", "en"),
        )
        for question, expected_language in queries:
            with self.subTest(question=question):
                self.assertEqual(
                    detect_response_language(question),
                    expected_language,
                )

    def test_answer_validation_catches_corruption_without_rejecting_short_answers(self):
        self.assertIsNone(_answer_validation_issue("होय.", "mr"))
        self.assertEqual(
            _answer_validation_issue(
                "वृद्ध व्यक्तींना अनुभव मदत करतो, जैसा कि अपने जीवन में.",
                "mr",
            ),
            "Hindi and Marathi are mixed",
        )
        self.assertEqual(
            _answer_validation_issue("उत्तर अपूर्ण आहे आणि", "mr"),
            "incomplete ending",
        )
        self.assertEqual(
            _answer_validation_issue("माहिती निर्", "mr"),
            "incomplete ending",
        )

    def test_metadata_detection_does_not_mark_marathi_as_english(self):
        marathi = "मराठी भाषा सुंदर आहे आणि येथे काय आहे. हे उदाहरण मराठीमध्ये आहे."
        self.assertEqual(get_language(None, marathi), "marathi")

    def test_metadata_detection_handles_hindi_and_english(self):
        hindi = "यह हिंदी भाषा है और इसका उपयोग भारत में होता है। यह एक उदाहरण है।"
        english = "This document contains a sufficiently long English sentence."
        self.assertEqual(get_language(None, hindi), "hindi")
        self.assertEqual(get_language(None, english), "english")

    def test_mixed_latin_and_short_marathi_text_is_not_marked_english(self):
        text = (
            "मराठी आहे. This is supporting Latin text used for a filename "
            "and heading."
        )
        self.assertEqual(get_language(None, text), "marathi")

    def test_indic_follow_up_is_not_rewritten_with_english_pronoun_rules(self):
        rewriter = QueryRewriter()
        question = "इसके प्रकार क्या हैं?"
        self.assertTrue(rewriter.is_follow_up(question))
        rewritten = rewriter._heuristic_rewrite(
            question,
            "User: What is Transformer architecture?\n"
            "Assistant: A neural network architecture.",
        )
        self.assertIn(question.rstrip("?"), rewritten)
        self.assertIn("Transformer architecture", rewritten)

    def test_rewrite_failure_falls_back_without_changing_latest_language(self):
        client = MagicMock()
        client.generate.side_effect = TimeoutError("rewrite timeout")
        rewriter = QueryRewriter(ollama_client=client)
        question = "इसके प्रकार क्या हैं?"

        rewritten = rewriter.rewrite(
            question,
            formatted_history="User: What is Transformer architecture?",
        )

        self.assertIn(question.rstrip("?"), rewritten)
        self.assertIn("Transformer architecture", rewritten)

    def test_rewrite_preserves_names_numbers_and_writing_script(self):
        query = "What did Rahul say about it in 2024?"
        self.assertTrue(
            QueryRewriter._preserves_query_markers(
                query,
                "What did Rahul say about the topic in 2024?",
            )
        )
        self.assertFalse(
            QueryRewriter._preserves_query_markers(
                query,
                "What did Amit say about it in 2025?",
            )
        )
        self.assertFalse(
            QueryRewriter._preserves_query_markers(
                "Iske types kya hain?",
                "इसके प्रकार क्या हैं?",
            )
        )

    def test_injected_rewrite_client_uses_short_rewrite_timeout(self):
        client = MagicMock()
        client.generate.return_value = "What are Transformer architecture types?"
        rewriter = QueryRewriter(ollama_client=client)

        rewritten = rewriter._rewrite_with_llm(
            query="What are its types?",
            history="User: What is Transformer architecture?",
            model="qwen3:1.7b",
            base_url="http://localhost:11434",
            timeout=7,
        )

        self.assertEqual(rewritten, "What are Transformer architecture types?")
        self.assertEqual(
            client.generate.call_args.kwargs["request_timeout"],
            7,
        )

    def test_prompt_keeps_latest_original_question_and_limits_memory(self):
        question = "बैठक कधी आहे?"
        prompt = PromptBuilder().build(
            question,
            "The meeting is on Monday.",
            memory="A previous answer mentioned Tuesday.",
        )
        self.assertIn(question, prompt)
        self.assertIn("not as factual evidence", prompt)
        self.assertIn("Use <context> as the only source of factual information", prompt)
        self.assertIn("LANGUAGE: Marathi", prompt)
        self.assertIn("Do not use Hindi sentences", prompt)
        self.assertLess(prompt.index("</question>"), prompt.index("<answer_language>"))
        self.assertLess(prompt.index("<answer_language>"), prompt.index("<answer>"))

        romanized_prompt = PromptBuilder().build(
            "Aavedan ki aakhri tareekh kya hai?",
            "The application deadline is 15 August 2025.",
        )
        self.assertIn("LANGUAGE: Hinglish", romanized_prompt)
        self.assertIn("Do not answer in English alone", romanized_prompt)

    def test_rewritten_search_query_does_not_override_prompt_language(self):
        service = RAGService()
        service.searcher.search = MagicMock(return_value=([[0.1]], [[0]]))
        service.metadata_retriever.retrieve = MagicMock(
            return_value=[
                {
                    "chunk_text": "Older adults share experience.",
                    "file_name": "older-adults.pdf",
                }
            ]
        )
        service._generate_answer = MagicMock(return_value="ज्येष्ठांचा अनुभव महत्त्वाचा आहे.")
        service.prompt_builder = MagicMock(wraps=PromptBuilder())
        memory_manager = MagicMock()
        memory_manager.get_memory_context.return_value = {
            "rewritten_query": "What can generations learn from older people?",
            "combined_memory_prompt": "Earlier preference: concise answers.",
        }
        question = "What can younger generations learn from older adults? उत्तर मराठीत द्या."

        result = run_rag_pipeline(
            query=question,
            config=RAGConfig(),
            rag_service=service,
            memory_manager=memory_manager,
        )

        self.assertEqual(result["search_query"], "What can generations learn from older people?")
        prompt = service.prompt_builder.build.call_args.kwargs
        self.assertEqual(prompt["question"], question)
        self.assertIn("LANGUAGE: Marathi", service._generate_answer.call_args.args[0])

    @patch(
        "apps.RAG.retrieval.rag_service.generate_query_embedding",
        return_value=[0.0] * 1024,
    )
    def test_memory_disabled_generation_uses_original_question_language(self, _embed):
        client = MagicMock()
        client.generate.return_value = "वृद्धांना कुटुंबाचे प्रेम आणि सामाजिक सहभाग मदत करतात."
        service = RAGService(ollama_client=client)
        service.loader.ensure_fresh = MagicMock()
        service.searcher.search = MagicMock(return_value=([[0.1]], [[0]]))
        service.metadata_retriever.retrieve = MagicMock(
            return_value=[
                {
                    "chunk_text": "Family relationships and social participation help older adults.",
                    "file_name": "older-adults.pdf",
                }
            ]
        )
        question = "What can younger generations learn from older adults? उत्तर मराठीत द्या."

        result = service.answer(question, config=RAGConfig(), use_memory=False)

        self.assertEqual(
            result["answer"],
            "वृद्धांना कुटुंबाचे प्रेम आणि सामाजिक सहभाग मदत करतात.",
        )
        self.assertIn("LANGUAGE: Marathi", client.generate.call_args.args[0])
        self.assertIn(question, client.generate.call_args.args[0])

    def test_corrupt_answer_is_retried_once_with_explicit_language(self):
        service = RAGService()
        service._generate_answer = MagicMock(
            side_effect=[
                "Life experience and knowledge, life experience and knowledge.",
                "ज्येष्ठांचा अनुभव आणि ज्ञान तरुणांना मार्गदर्शन करतात.",
            ]
        )

        answer = service._generate_validated_answer(
            "base prompt",
            "ज्येष्ठ व्यक्तींना काय मदत होते?",
            RAGConfig(),
        )

        self.assertEqual(
            answer,
            "ज्येष्ठांचा अनुभव आणि ज्ञान तरुणांना मार्गदर्शन करतात.",
        )
        self.assertEqual(service._generate_answer.call_count, 2)
        self.assertIn("LANGUAGE: Marathi", service._generate_answer.call_args.args[0])

    def test_repeated_corrupt_answer_returns_safe_fallback_after_one_retry(self):
        repeated = "Life experience and knowledge, life experience and knowledge."
        service = RAGService()
        service._generate_answer = MagicMock(return_value=repeated)

        answer = service._generate_validated_answer(
            "base prompt",
            "What helps older adults?",
            RAGConfig(),
        )

        self.assertEqual(
            answer,
            "I couldn't generate a reliable answer from the uploaded documents.",
        )
        self.assertEqual(service._generate_answer.call_count, 2)

    @patch(
        "apps.RAG.retrieval.query_embedder.generate_query_embedding",
        return_value=[0.0] * 1024,
    )
    def test_no_document_evidence_returns_exact_fallback_without_llm(self, _embed):
        service = RAGService()
        service.loader.ensure_fresh = MagicMock()
        service.searcher.search = MagicMock(
            side_effect=EmptyIndexError("empty")
        )
        service._generate_answer = MagicMock()
        memory_manager = MagicMock()
        memory_manager.get_memory_context.return_value = {
            "rewritten_query": "rewritten",
            "combined_memory_prompt": "Previous conversation has a possible answer.",
        }

        result = run_rag_pipeline(
            query="What date is it?",
            config=RAGConfig(),
            rag_service=service,
            memory_manager=memory_manager,
        )

        self.assertEqual(
            result["answer"],
            "I can't find related content in the uploaded documents.",
        )
        self.assertEqual(result["sources"], [])
        service._generate_answer.assert_not_called()

    def test_rag_generation_receives_configured_options(self):
        client = MagicMock()
        client.generate.return_value = "Answer"
        service = RAGService(ollama_client=client)
        config = RAGConfig(
            ollama_think=False,
            ollama_temperature=0.1,
            ollama_num_predict=128,
        )

        service._generate_answer("prompt", config)

        client.generate.assert_called_once_with(
            "prompt",
            think=False,
            request_timeout=180,
            temperature=0.1,
            top_p=0.8,
            repeat_penalty=1.15,
            num_predict=128,
            num_ctx=4096,
        )

    def test_faiss_manifest_rejects_unknown_or_different_embedding_identity(self):
        with tempfile.TemporaryDirectory() as store_path:
            store = FAISSStore(store_path=store_path)
            store.validate_identity()

            with open(store.manifest_path, "w", encoding="utf-8") as file:
                json.dump(
                    {
                        "embedding_model": "different/model",
                        "dimension": 1024,
                        "normalized": False,
                    },
                    file,
                )
            with self.assertRaises(EmbeddingModelMismatchError):
                store.validate_identity()

    def test_faiss_search_enforces_chat_and_user_isolation(self):
        index = faiss.IndexFlatL2(2)
        index.add(
            np.asarray(
                [[1.0, 0.0], [0.0, 1.0]],
                dtype=np.float32,
            )
        )
        metadata = {
            "0": {"chat_id": 10, "user_id": 1},
            "1": {"chat_id": 20, "user_id": 2},
        }
        loader = MagicMock()
        loader.get_index.return_value = index
        loader.get_metadata.return_value = metadata
        loader.validate_query_dimension.side_effect = lambda dim: (
            None if dim == 2 else self.fail("unexpected query dimension")
        )
        searcher = SimilaritySearcher(loader=loader)

        _, user_one_ids = searcher.search(
            np.asarray([1.0, 0.0], dtype=np.float32),
            top_k=3,
            chat_id=10,
            user_id=1,
        )
        _, user_two_ids = searcher.search(
            np.asarray([1.0, 0.0], dtype=np.float32),
            top_k=3,
            chat_id=20,
            user_id=2,
        )

        self.assertEqual(list(user_one_ids[0]), [0])
        self.assertEqual(list(user_two_ids[0]), [1])
        with self.assertRaises(EmptyIndexError):
            searcher.search(
                np.asarray([1.0, 0.0], dtype=np.float32),
                top_k=3,
                chat_id=10,
                user_id=2,
            )

    def test_embedding_migration_initializes_configured_store_outside_cwd(self):
        import migrate_embeddings
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with (
            tempfile.TemporaryDirectory() as store_directory,
            tempfile.TemporaryDirectory() as other_cwd,
        ):
            store_path = Path(store_directory)
            original_cwd = Path.cwd()
            try:
                with override_settings(VECTORSTORE_DIR=store_path):
                    os.chdir(other_cwd)
                    migrate_embeddings.initialize()
            finally:
                os.chdir(original_cwd)

            self.assertTrue((store_path / "index.faiss").exists())
            self.assertEqual(faiss.read_index(str(store_path / "index.faiss")).d, EMBEDDING_DIMENSION)
            self.assertEqual(
                json.loads((store_path / "metadata.json").read_text(encoding="utf-8")),
                {},
            )
            self.assertTrue((store_path / "index_manifest.json").exists())
            self.assertFalse(Path(other_cwd, "apps", "RAG", "vectorstore_data").exists())

    def test_embedding_migration_initialization_rolls_back_partial_store(self):
        import migrate_embeddings

        with tempfile.TemporaryDirectory() as directory:
            store_path = Path(directory)
            metadata_path = store_path / "metadata.json"
            manifest_path = store_path / "index_manifest.json"
            original_manifest = b'{"previous": true}'
            manifest_path.write_bytes(original_manifest)
            original_replace = migrate_embeddings.os.replace

            def fail_metadata_replace(source, destination):
                if Path(destination) == metadata_path:
                    raise OSError("simulated metadata replace failure")
                return original_replace(source, destination)

            with (
                override_settings(VECTORSTORE_DIR=store_path),
                patch.object(migrate_embeddings.os, "replace", side_effect=fail_metadata_replace),
            ):
                with self.assertRaisesRegex(OSError, "metadata replace failure"):
                    migrate_embeddings.initialize()

            self.assertFalse((store_path / "index.faiss").exists())
            self.assertEqual(manifest_path.read_bytes(), original_manifest)
            self.assertFalse(metadata_path.exists())

            with override_settings(VECTORSTORE_DIR=store_path):
                migrate_embeddings.initialize()

            self.assertTrue((store_path / "index.faiss").exists())
            self.assertTrue((store_path / "index_manifest.json").exists())
            self.assertEqual(json.loads(metadata_path.read_text(encoding="utf-8")), {})

    def test_embedding_migration_rejects_noncontiguous_metadata_ids(self):
        import migrate_embeddings
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as directory:
            store_path = Path(directory)
            store = FAISSStore(store_path=store_path)
            store.get_index().add(
                np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32)
            )
            store.save_index()
            (store_path / "metadata.json").write_text(
                json.dumps({"1": {"chunk_text": "Stored chunk"}}),
                encoding="utf-8",
            )

            with override_settings(VECTORSTORE_DIR=store_path):
                with self.assertRaisesRegex(ValueError, "vector IDs and metadata records do not match"):
                    migrate_embeddings.initialize()

    def test_embedding_migration_rebuild_rejects_noncanonical_metadata_keys(self):
        import migrate_embeddings
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as directory:
            store_path = Path(directory)
            index = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
            index.add(np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32))
            faiss.write_index(index, str(store_path / "index.faiss"))
            (store_path / "metadata.json").write_text(
                json.dumps({"00": {"chunk_text": "Stored chunk"}}),
                encoding="utf-8",
            )

            with override_settings(VECTORSTORE_DIR=store_path):
                with self.assertRaisesRegex(ValueError, "canonical vector IDs"):
                    migrate_embeddings._rebuild_existing_index()

    def test_embedding_migration_rebuild_accepts_contiguous_ids_above_nine(self):
        import migrate_embeddings
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        class FakeEmbeddingModel:
            @staticmethod
            def get_embedding_dimension():
                return EMBEDDING_DIMENSION

            @staticmethod
            def encode(texts, **kwargs):
                return np.ones((len(texts), EMBEDDING_DIMENSION), dtype=np.float32)

        with tempfile.TemporaryDirectory() as directory:
            store_path = Path(directory)
            original = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
            original.add(np.zeros((11, EMBEDDING_DIMENSION), dtype=np.float32))
            faiss.write_index(original, str(store_path / "index.faiss"))
            metadata = {
                str(index): {"chunk_text": f"Stored chunk {index}"}
                for index in range(11)
            }
            (store_path / "metadata.json").write_text(
                json.dumps(metadata),
                encoding="utf-8",
            )

            with (
                override_settings(VECTORSTORE_DIR=store_path),
                patch.object(migrate_embeddings, "get_embedding_model", return_value=FakeEmbeddingModel()),
            ):
                migrate_embeddings._rebuild_existing_index()

            rebuilt = faiss.read_index(str(store_path / "index.faiss"))
            self.assertEqual(rebuilt.ntotal, 11)
            self.assertEqual(
                json.loads((store_path / "metadata.json").read_text(encoding="utf-8")),
                metadata,
            )

    def test_embedding_migration_refuses_missing_chunk_text_without_changing_store(self):
        import migrate_embeddings
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as directory:
            store_path = Path(directory)
            index_path = store_path / "index.faiss"
            metadata_path = store_path / "metadata.json"
            index = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
            index.add(np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32))
            faiss.write_index(index, str(index_path))
            metadata_path.write_text(
                json.dumps({"0": {"filename": "missing-text.pdf"}}),
                encoding="utf-8",
            )
            original_index = index_path.read_bytes()
            original_metadata = metadata_path.read_bytes()

            with (
                override_settings(VECTORSTORE_DIR=store_path),
                patch.object(migrate_embeddings, "get_embedding_model") as get_model,
            ):
                with self.assertRaisesRegex(ValueError, "no stored chunk text"):
                    migrate_embeddings._rebuild_existing_index()

            get_model.assert_not_called()
            self.assertEqual(index_path.read_bytes(), original_index)
            self.assertEqual(metadata_path.read_bytes(), original_metadata)
            self.assertEqual(list(store_path.glob("*.backup-*")), [])

    def test_explicit_rebuild_preserves_backups_and_reembeds_metadata_chunks(self):
        import migrate_embeddings
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        class FakeEmbeddingModel:
            @staticmethod
            def get_embedding_dimension():
                return EMBEDDING_DIMENSION

            @staticmethod
            def encode(texts, **kwargs):
                self.assertFalse(kwargs["normalize_embeddings"])
                return np.ones(
                    (len(texts), EMBEDDING_DIMENSION),
                    dtype=np.float32,
                )

        with tempfile.TemporaryDirectory() as directory:
            store_path = Path(directory)
            index_path = store_path / "index.faiss"
            metadata_path = store_path / "metadata.json"
            manifest_path = store_path / "index_manifest.json"
            original_index = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
            original_index.add(
                np.zeros((2, EMBEDDING_DIMENSION), dtype=np.float32)
            )
            faiss.write_index(original_index, str(index_path))
            metadata = {
                "0": {"chunk_text": "First stored chunk"},
                "1": {"chunk_text": "Second stored chunk"},
            }
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

            with tempfile.TemporaryDirectory() as other_cwd:
                original_cwd = Path.cwd()
                try:
                    with (
                        override_settings(VECTORSTORE_DIR=store_path),
                        patch.object(
                            migrate_embeddings,
                            "get_embedding_model",
                            return_value=FakeEmbeddingModel(),
                        ),
                    ):
                        os.chdir(other_cwd)
                        migrate_embeddings._rebuild_existing_index()
                finally:
                    os.chdir(original_cwd)

            rebuilt = faiss.read_index(str(index_path))
            self.assertEqual(rebuilt.ntotal, 2)
            self.assertEqual(json.loads(metadata_path.read_text(encoding="utf-8")), metadata)
            self.assertTrue(list(store_path.glob("index.faiss.backup-*")))
            self.assertTrue(list(store_path.glob("metadata.json.backup-*")))
            self.assertEqual(
                json.loads(manifest_path.read_text(encoding="utf-8"))[
                    "embedding_model"
                ],
                "BAAI/bge-m3",
            )


class MetadataPageCountTests(SimpleTestCase):
    @staticmethod
    def _make_pdf(path: Path, page_count: int, text: str = "Page text", **save_kwargs) -> Path:
        import pymupdf

        doc = pymupdf.open()
        for i in range(1, page_count + 1):
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), f"{text} {i}")
        doc.save(str(path), **save_kwargs)
        doc.close()
        return path

    def test_generate_metadata_counts_pdf_pages_once(self):
        import pymupdf
        from apps.RAG.preprocessing import metadata as metadata_mod

        with tempfile.TemporaryDirectory() as directory:
            single = self._make_pdf(Path(directory) / "single.pdf", 1)
            multi = self._make_pdf(Path(directory) / "multi.pdf", 4)
            empty = self._make_pdf(Path(directory) / "empty.pdf", 1, text="")

            for pdf_path, expected in ((single, 1), (multi, 4), (empty, 1)):
                real_open = pymupdf.open
                open_calls = 0

                def counting_open(*args, **kwargs):
                    nonlocal open_calls
                    open_calls += 1
                    return real_open(*args, **kwargs)

                with patch("pymupdf.open", side_effect=counting_open):
                    meta = metadata_mod.generate_metadata("sample text", pdf_path, "pdf")

                self.assertEqual(open_calls, 1, f"Expected 1 open for {pdf_path.name}, got {open_calls}")
                self.assertEqual(meta["pages"], expected)
                self.assertEqual(meta["total_pages"], expected)

    def test_count_pages_handles_corrupt_and_encrypted_pdfs_safely(self):
        import pymupdf
        from apps.RAG.preprocessing.metadata import count_pages

        with tempfile.TemporaryDirectory() as directory:
            corrupt = Path(directory) / "corrupt.pdf"
            corrupt.write_bytes(b"not a pdf")
            locked = self._make_pdf(
                Path(directory) / "locked.pdf",
                2,
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw="secret",
                owner_pw="owner",
            )

            self.assertIsNone(count_pages(corrupt))
            self.assertIsNone(count_pages(locked))

            restricted = self._make_pdf(
                Path(directory) / "restricted.pdf",
                2,
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                owner_pw="owner",
                permissions=0,
            )
            self.assertIsNone(count_pages(restricted))

    def test_process_document_reuses_extracted_page_count_without_reopening_pdf(self):
        import pymupdf
        from apps.RAG import pipeline
        from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = self._make_pdf(Path(directory) / "reuse.pdf", 3)
            pages = ["Page 1 content", "Page 2 content", "Page 3 content"]

            real_open = pymupdf.open
            open_calls = 0

            def counting_open(*args, **kwargs):
                nonlocal open_calls
                open_calls += 1
                return real_open(*args, **kwargs)

            with (
                patch("pymupdf.open", side_effect=counting_open),
                patch.object(
                    pipeline,
                    "create_embeddings",
                    return_value=np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32),
                ),
                patch.object(pipeline, "store_DB") as mock_store,
            ):
                ok = pipeline.process_document(
                    "\n\n".join(pages),
                    pdf_path,
                    "pdf",
                    pages=pages,
                )

        self.assertTrue(ok)
        self.assertEqual(open_calls, 0)
        stored_meta = mock_store.call_args.args[1]
        self.assertEqual(stored_meta["pages"], 3)
        self.assertEqual(stored_meta["total_pages"], 3)


class EmbeddingModelCachingTests(SimpleTestCase):
    def setUp(self):
        from apps.RAG.embeddings import embedding_model

        embedding_model._embedding_model = None
        if hasattr(embedding_model, "_embedding_model_pid"):
            embedding_model._embedding_model_pid = None

    def tearDown(self):
        from apps.RAG.embeddings import embedding_model

        embedding_model._embedding_model = None
        if hasattr(embedding_model, "_embedding_model_pid"):
            embedding_model._embedding_model_pid = None

    def test_module_does_not_eagerly_import_sentence_transformers(self):
        import subprocess, sys

        code = (
            "import apps.RAG.embeddings.embedding_model; "
            "import sys; "
            "assert 'sentence_transformers' not in sys.modules, 'sentence_transformers imported eagerly!'"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_concurrent_calls_initialize_model_only_once_offline(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading
        import time
        from apps.RAG.embeddings import embedding_model

        init_calls = 0
        init_lock = threading.Lock()
        fake_instance = MagicMock()
        fake_instance.get_embedding_dimension.return_value = 1024

        def fake_ctor(name, local_files_only=False):
            nonlocal init_calls
            self.assertEqual(name, "BAAI/bge-m3")
            self.assertTrue(local_files_only)
            time.sleep(0.05)
            with init_lock:
                init_calls += 1
            return fake_instance

        with patch("sentence_transformers.SentenceTransformer", side_effect=fake_ctor):
            with ThreadPoolExecutor(max_workers=6) as pool:
                models = list(pool.map(lambda _: embedding_model.get_embedding_model(), range(6)))

        self.assertEqual(init_calls, 1)
        self.assertTrue(all(model is fake_instance for model in models))

    def test_model_load_failure_resets_cache_and_allows_retry(self):
        from apps.RAG.embeddings import embedding_model

        fake_instance = MagicMock()
        fake_instance.get_embedding_dimension.return_value = 1024

        with patch(
            "sentence_transformers.SentenceTransformer",
            side_effect=[OSError("missing local model"), fake_instance],
        ) as mock_ctor:
            with self.assertRaises(RuntimeError):
                embedding_model.get_embedding_model()
            self.assertIsNone(embedding_model._embedding_model)
            loaded = embedding_model.get_embedding_model()

        self.assertIs(loaded, fake_instance)
        self.assertEqual(mock_ctor.call_count, 2)

    def test_pid_change_reloads_model_in_child_process(self):
        from apps.RAG.embeddings import embedding_model

        first = MagicMock()
        first.get_embedding_dimension.return_value = 1024
        second = MagicMock()
        second.get_embedding_dimension.return_value = 1024
        current = {"pid": 100}

        with (
            patch("sentence_transformers.SentenceTransformer", side_effect=[first, second]) as mock_ctor,
            patch("apps.RAG.embeddings.embedding_model.os.getpid", side_effect=lambda: current["pid"]),
        ):
            m1 = embedding_model.get_embedding_model()
            m2 = embedding_model.get_embedding_model()
            current["pid"] = 200
            m3 = embedding_model.get_embedding_model()
            m4 = embedding_model.get_embedding_model()

        self.assertIs(m1, first)
        self.assertIs(m2, first)
        self.assertIs(m3, second)
        self.assertIs(m4, second)
        self.assertEqual(mock_ctor.call_count, 2)

    def test_wrong_dimension_raises_and_clears_cache(self):
        from apps.RAG.embeddings import embedding_model

        bad_model = MagicMock()
        bad_model.get_embedding_dimension.return_value = 768

        with patch("sentence_transformers.SentenceTransformer", return_value=bad_model):
            with self.assertRaisesRegex(RuntimeError, "768"):
                embedding_model.get_embedding_model()
            self.assertIsNone(embedding_model._embedding_model)
