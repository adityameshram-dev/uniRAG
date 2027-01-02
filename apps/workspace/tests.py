import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch
from unittest import skipUnless

import faiss
import numpy as np
import pymupdf
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.RAG.embeddings.embedding_model import EMBEDDING_DIMENSION
from apps.RAG.memory.long_term import LongTermMemory
from apps.RAG.memory.short_term import get_short_term_memory
from apps.RAG.retrieval.filters import apply_filters
from apps.RAG.retrieval.rag_service import RAGConfig
from apps.RAG.vectorstore.index import VectorIndexer
from apps.workspace.exceptions import UploadValidationError
from apps.workspace.models import Chat, ChatMessage
from apps.workspace.services.upload_service import UploadService

User = get_user_model()


class LegacyChatApiRemovalTests(TestCase):
    def test_anonymous_post_to_removed_chat_api_does_not_return_dummy_success(self):
        response = self.client.post(
            "/api/chat/",
            data='{"question":"hello"}',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 404)
        self.assertNotContains(response, "Chat API is working.", status_code=404)

    def test_authenticated_requests_to_removed_chat_api_return_404(self):
        user = User.objects.create_user(
            username="legacycheck",
            email="legacycheck@example.com",
            password="secret123",
        )
        self.client.force_login(user)

        post_response = self.client.post(
            "/api/chat/",
            data='{"question":"hello"}',
            content_type="application/json",
        )
        get_response = self.client.get("/api/chat/")

        self.assertEqual(post_response.status_code, 404)
        self.assertEqual(get_response.status_code, 404)
        self.assertNotContains(post_response, "Chat API is working.", status_code=404)


class WorkspacePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester", email="tester@example.com", password="secret123")
        self.client.login(username="tester", password="secret123")

    def test_workspace_page_renders(self):
        response = self.client.get(reverse('workspace'))
        self.assertEqual(response.status_code, 200)

    def test_rag_config_allows_chat_scoped_filters(self):
        config = RAGConfig(chat_id=7)
        self.assertEqual(config.chat_id, 7)

        records = [
            {"chat_id": 1, "text": "wrong chat"},
            {"chat_id": 7, "text": "right chat"},
        ]

        filtered = apply_filters(records, {"chat_id": 7})
        self.assertEqual([record["text"] for record in filtered], ["right chat"])

    def test_chat_with_fresh_store_returns_no_document_response(self):
        from apps.RAG.retrieval.loader import IndexLoader

        chat = Chat.objects.create(user=self.user, title="Fresh chat")
        memory_manager = MagicMock()
        memory_manager.get_memory_context.return_value = {
            "rewritten_query": None,
            "combined_memory_prompt": "",
        }

        with tempfile.TemporaryDirectory() as vector_dir:
            with (
                override_settings(VECTORSTORE_DIR=Path(vector_dir)),
                patch.object(IndexLoader, "_instance", None),
                patch(
                    "apps.RAG.memory.get_memory_manager",
                    return_value=memory_manager,
                ),
                patch(
                    "apps.RAG.retrieval.query_embedder.generate_embeddings",
                    return_value=np.ones(
                        (1, EMBEDDING_DIMENSION), dtype=np.float32
                    ),
                ),
            ):
                response = self.client.post(
                    reverse("workspace_chat"),
                    {
                        "question": "What information is in my documents?",
                        "chat_id": chat.id,
                    },
                )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            payload["answer"],
            "I can't find related content in the uploaded documents.",
        )
        self.assertEqual(payload["sources"], [])
        self.assertEqual(payload["retrieved_chunks"], [])

    def test_done_reports_empty_pdf_as_no_text_not_completed(self):
        chat = Chat.objects.create(user=self.user, title="Empty PDF chat")
        with tempfile.TemporaryDirectory() as directory:
            media_root = Path(directory)
            upload_path = media_root / "uploads" / str(self.user.id) / "empty.pdf"
            upload_path.parent.mkdir(parents=True)
            upload_path.write_bytes(b"empty pdf fixture")

            with override_settings(MEDIA_ROOT=media_root):
                session = self.client.session
                session["uploaded_files"] = [
                    {
                        "name": "empty.pdf",
                        "type": "pdf",
                        "path": str(upload_path.relative_to(media_root)),
                        "stored_as": "empty.pdf",
                        "chat_id": chat.id,
                        "status": "uploaded",
                    }
                ]
                session.save()

                with (
                    patch("apps.workspace.services.upload_service.extract_with_pages", return_value=("", [])),
                    patch("apps.RAG.pipeline.generate_metadata", return_value={}),
                ):
                    response = self.client.post(
                        reverse("workspace_done"),
                        {"chat_id": chat.id},
                    )

                self.assertEqual(response.status_code, 200)
                result = response.json()["results"][0]
                self.assertEqual(result["status"], "no_text")
                self.assertNotIn("completed", [result["status"]])
                self.assertIn("No extractable text", result["error"])

                session = self.client.session
                self.assertTrue(session["uploaded_files"][0]["extracted"])
                self.assertEqual(session["uploaded_files"][0]["status"], "no_text")

                second_response = self.client.post(
                    reverse("workspace_done"),
                    {"chat_id": chat.id},
                )
                self.assertTrue(second_response.json()["no_new_files"])

    def test_done_keeps_successfully_indexed_document_completed(self):
        chat = Chat.objects.create(user=self.user, title="Indexed document chat")
        with tempfile.TemporaryDirectory() as directory:
            media_root = Path(directory)
            upload_path = media_root / "uploads" / str(self.user.id) / "notes.docx"
            upload_path.parent.mkdir(parents=True)
            upload_path.write_bytes(b"valid extraction fixture")

            with override_settings(MEDIA_ROOT=media_root):
                session = self.client.session
                session["uploaded_files"] = [
                    {
                        "name": "notes.docx",
                        "type": "docx",
                        "path": str(upload_path.relative_to(media_root)),
                        "stored_as": "notes.docx",
                        "chat_id": chat.id,
                        "status": "uploaded",
                    }
                ]
                session.save()

                with (
                    patch(
                        "apps.workspace.services.upload_service.extract_with_pages",
                        return_value=("A non-empty document with extractable content.", None),
                    ),
                    patch(
                        "apps.workspace.services.upload_service.process_document",
                        return_value=True,
                    ),
                ):
                    response = self.client.post(
                        reverse("workspace_done"),
                        {"chat_id": chat.id},
                    )

                self.assertEqual(response.status_code, 200)
                result = response.json()["results"][0]
                self.assertEqual(result["status"], "completed")
                self.assertIn("extractable content", result["text_preview"])

    def test_chat_reports_embedding_infrastructure_failure_separately(self):
        from apps.RAG.retrieval.exceptions import EmbeddingError

        chat = Chat.objects.create(user=self.user, title="Embedding failure chat")
        with patch(
            "apps.workspace.views.RAGService.answer",
            side_effect=EmbeddingError("model weights unavailable"),
        ):
            response = self.client.post(
                reverse("workspace_chat"),
                {"question": "What is in my documents?", "chat_id": chat.id},
            )

        self.assertEqual(response.status_code, 503)
        error = response.json()["error"]
        self.assertIn("Embedding service unavailable", error)
        self.assertNotEqual(error, "I can't find related content in the uploaded documents.")

    def test_done_sanitizes_corrupt_pdf_exception_path(self):
        chat = Chat.objects.create(user=self.user, title="Corrupt PDF chat")
        with tempfile.TemporaryDirectory() as directory:
            media_root = Path(directory)
            upload_path = media_root / "uploads" / str(self.user.id) / "corrupt.pdf"
            upload_path.parent.mkdir(parents=True)
            upload_path.write_bytes(b"not a PDF document")

            with override_settings(MEDIA_ROOT=media_root):
                session = self.client.session
                session["uploaded_files"] = [
                    {
                        "name": "corrupt.pdf",
                        "type": "pdf",
                        "path": str(upload_path.relative_to(media_root)),
                        "stored_as": "corrupt.pdf",
                        "chat_id": chat.id,
                        "status": "uploaded",
                    }
                ]
                session.save()

                response = self.client.post(
                    reverse("workspace_done"),
                    {"chat_id": chat.id},
                )

        self.assertEqual(response.status_code, 400)
        body = response.content.decode("utf-8")
        result = response.json()["results"][0]
        self.assertEqual(result["status"], "error")
        self.assertEqual(
            result["error"],
            "Could not read PDF. The file may be corrupt or password-protected.",
        )
        self.assertNotIn(str(media_root), body)
        self.assertNotIn("Temp", body)

    def test_done_does_not_label_pdf_indexing_failure_as_corruption(self):
        chat = Chat.objects.create(user=self.user, title="PDF indexing failure chat")
        with tempfile.TemporaryDirectory() as directory:
            media_root = Path(directory)
            upload_path = media_root / "uploads" / str(self.user.id) / "valid.pdf"
            upload_path.parent.mkdir(parents=True)
            upload_path.write_bytes(b"valid PDF fixture")

            with override_settings(MEDIA_ROOT=media_root):
                session = self.client.session
                session["uploaded_files"] = [
                    {
                        "name": "valid.pdf",
                        "type": "pdf",
                        "path": str(upload_path.relative_to(media_root)),
                        "stored_as": "valid.pdf",
                        "chat_id": chat.id,
                        "status": "uploaded",
                    }
                ]
                session.save()
                with (
                    patch(
                        "apps.workspace.services.upload_service.extract_with_pages",
                        return_value=(
                            "Valid PDF extracted text for indexing.",
                            ["Valid PDF extracted text for indexing."],
                        ),
                    ),
                    patch(
                        "apps.workspace.services.upload_service.process_document",
                        side_effect=RuntimeError(f"vector write failed for {upload_path}"),
                    ),
                ):
                    with self.assertLogs(
                        "apps.workspace.services.upload_service",
                        level="ERROR",
                    ) as captured:
                        response = self.client.post(
                            reverse("workspace_done"),
                            {"chat_id": chat.id},
                        )

        self.assertEqual(response.status_code, 400)
        body = response.content.decode("utf-8")
        self.assertEqual(
            response.json()["results"][0]["error"],
            "Document was extracted but could not be indexed. Please try again later.",
        )
        self.assertNotIn(str(media_root), body)
        self.assertIn(str(upload_path), "\n".join(captured.output))

    def test_done_sanitizes_non_pdf_extraction_exception_path(self):
        chat = Chat.objects.create(user=self.user, title="DOCX extraction failure chat")
        with tempfile.TemporaryDirectory() as directory:
            media_root = Path(directory)
            upload_path = media_root / "uploads" / str(self.user.id) / "broken.docx"
            upload_path.parent.mkdir(parents=True)
            upload_path.write_bytes(b"broken document")

            with override_settings(MEDIA_ROOT=media_root):
                session = self.client.session
                session["uploaded_files"] = [
                    {
                        "name": "broken.docx",
                        "type": "docx",
                        "path": str(upload_path.relative_to(media_root)),
                        "stored_as": "broken.docx",
                        "chat_id": chat.id,
                        "status": "uploaded",
                    }
                ]
                session.save()
                with patch(
                    "apps.workspace.services.upload_service.extract_with_pages",
                    side_effect=ValueError(f"parser failed on {upload_path}"),
                ):
                    response = self.client.post(
                        reverse("workspace_done"),
                        {"chat_id": chat.id},
                    )

        body = response.content.decode("utf-8")
        self.assertEqual(response.status_code, 400)
        self.assertNotIn(str(media_root), body)
        self.assertIn("Could not read DOCX", response.json()["results"][0]["error"])

    def test_done_handles_password_protected_pdf_and_continues_valid_pdf(self):
        chat = Chat.objects.create(user=self.user, title="Mixed PDFs chat")
        with tempfile.TemporaryDirectory() as directory:
            media_root = Path(directory)
            upload_dir = media_root / "uploads" / str(self.user.id)
            upload_dir.mkdir(parents=True)

            locked_path = upload_dir / "locked.pdf"
            doc_locked = pymupdf.open()
            page_locked = doc_locked.new_page()
            page_locked.insert_text((72, 72), "Protected content")
            doc_locked.save(
                str(locked_path),
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw="secret123",
                owner_pw="owner123",
            )
            doc_locked.close()

            valid_path = upload_dir / "valid.pdf"
            doc_valid = pymupdf.open()
            page_valid = doc_valid.new_page()
            page_valid.insert_text((72, 72), "Readable content in valid PDF")
            doc_valid.save(str(valid_path))
            doc_valid.close()

            with override_settings(MEDIA_ROOT=media_root):
                session = self.client.session
                session["uploaded_files"] = [
                    {
                        "name": "locked.pdf",
                        "type": "pdf",
                        "path": str(locked_path.relative_to(media_root)),
                        "stored_as": "locked.pdf",
                        "chat_id": chat.id,
                        "status": "uploaded",
                    },
                    {
                        "name": "valid.pdf",
                        "type": "pdf",
                        "path": str(valid_path.relative_to(media_root)),
                        "stored_as": "valid.pdf",
                        "chat_id": chat.id,
                        "status": "uploaded",
                    },
                ]
                session.save()

                with patch(
                    "apps.workspace.services.upload_service.process_document",
                    return_value=True,
                ) as mock_process:
                    response = self.client.post(
                        reverse("workspace_done"),
                        {"chat_id": chat.id},
                    )

        self.assertEqual(response.status_code, 400)
        body = response.content.decode("utf-8")
        self.assertNotIn(str(media_root), body)
        self.assertNotIn("document closed or encrypted", body.lower())

        results = {item["filename"]: item for item in response.json()["results"]}
        self.assertEqual(results["locked.pdf"]["status"], "error")
        self.assertEqual(
            results["locked.pdf"]["error"],
            "This PDF is password-protected and cannot be processed without the correct password.",
        )
        self.assertNotIn("may be corrupt", results["locked.pdf"]["error"].lower())
        self.assertEqual(results["valid.pdf"]["status"], "completed")
        self.assertIn("Readable content", results["valid.pdf"]["text_preview"])
        mock_process.assert_called_once()

        session = self.client.session
        session_by_name = {item["name"]: item for item in session["uploaded_files"]}
        self.assertFalse(session_by_name["locked.pdf"].get("extracted", False))
        self.assertTrue(session_by_name["locked.pdf"].get("extraction_error", False))
        self.assertTrue(session_by_name["valid.pdf"].get("extracted", False))

    def test_done_opens_each_pdf_only_once_during_extraction(self):
        chat = Chat.objects.create(user=self.user, title="Single extraction chat")
        with tempfile.TemporaryDirectory() as directory:
            media_root = Path(directory)
            upload_dir = media_root / "uploads" / str(self.user.id)
            upload_dir.mkdir(parents=True)

            files = []
            for name in ("first.pdf", "second.pdf"):
                pdf_path = upload_dir / name
                doc = pymupdf.open()
                page = doc.new_page()
                page.insert_text((72, 72), f"Content for {name}")
                doc.save(str(pdf_path))
                doc.close()
                files.append(
                    {
                        "name": name,
                        "type": "pdf",
                        "path": str(pdf_path.relative_to(media_root)),
                        "stored_as": name,
                        "chat_id": chat.id,
                        "status": "uploaded",
                    }
                )

            real_open = pymupdf.open
            open_calls = []

            def counting_open(*args, **kwargs):
                open_calls.append(Path(args[0]).name)
                return real_open(*args, **kwargs)

            with override_settings(MEDIA_ROOT=media_root):
                session = self.client.session
                session["uploaded_files"] = files
                session.save()

                with (
                    patch("pymupdf.open", side_effect=counting_open),
                    patch(
                        "apps.workspace.services.upload_service.process_document",
                        return_value=True,
                    ),
                ):
                    response = self.client.post(
                        reverse("workspace_done"),
                        {"chat_id": chat.id},
                    )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(open_calls.count("first.pdf"), 1)
        self.assertEqual(open_calls.count("second.pdf"), 1)


@skipUnless(
    os.getenv("UNIRAG_RUN_LIVE_RAG_TESTS") == "1",
    "Requires a running local Ollama service and installed configured model.",
)
class LiveRAGIntegrationTests(TestCase):
    """Real upload-to-Ollama RAG acceptance test; no model/search mocks."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.media_root = self.temp_dir / "media"
        self.vectorstore_dir = self.temp_dir / "vectorstore"
        self.media_root.mkdir()
        self.vectorstore_dir.mkdir()
        self.settings_override = override_settings(
            MEDIA_ROOT=self.media_root,
            VECTORSTORE_DIR=self.vectorstore_dir,
        )
        self.settings_override.enable()
        self.user = User.objects.create_user(
            username="live_rag_owner",
            email="live-rag-owner@example.com",
            password="live-rag-test-password",
        )
        self.client.force_login(self.user)

    def tearDown(self):
        self.settings_override.disable()
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    @staticmethod
    def _pdf_bytes(content: str) -> bytes:
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((72, 72), content, fontsize=12)
        payload = document.tobytes()
        document.close()
        return payload

    def _upload_and_process(self, name: str, content: str, chat_id: int | None = None):
        data = {
            "type": "pdf",
            "file": SimpleUploadedFile(
                name,
                self._pdf_bytes(content),
                content_type="application/pdf",
            ),
        }
        if chat_id is not None:
            data["chat_id"] = str(chat_id)
        upload_response = self.client.post(reverse("workspace_upload"), data)
        self.assertEqual(upload_response.status_code, 200, upload_response.content)
        uploaded = upload_response.json()
        self.assertTrue(uploaded["success"])
        completed = self.client.post(
            reverse("workspace_done"),
            {"chat_id": uploaded["chat_id"]},
        )
        self.assertEqual(completed.status_code, 200, completed.content)
        result = completed.json()["results"][0]
        self.assertEqual(result["status"], "completed", result)
        return uploaded, result

    def test_real_pdf_upload_same_chat_retrieval_and_ollama_grounding(self):
        first_text = (
            "Aurora calibration report. The unique recovery code is "
            "ORCHID-PLUM-7319. The instrument owner is the North Observatory. "
            "Use this code only for Aurora calibration."
        )
        first_upload, extraction = self._upload_and_process(
            "aurora-report.pdf",
            first_text,
        )
        chat_id = first_upload["chat_id"]
        self.assertIn("Aurora calibration", extraction["text_preview"])

        index_path = self.vectorstore_dir / "index.faiss"
        metadata_path = self.vectorstore_dir / "metadata.json"
        index = faiss.read_index(str(index_path))
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        manifest = json.loads(
            (self.vectorstore_dir / "index_manifest.json").read_text(encoding="utf-8")
        )
        self.assertGreater(index.ntotal, 0)
        self.assertEqual(index.d, EMBEDDING_DIMENSION)
        self.assertEqual(manifest["embedding_model"], "BAAI/bge-m3")
        self.assertEqual(manifest["dimension"], EMBEDDING_DIMENSION)
        self.assertEqual(set(metadata), {str(i) for i in range(index.ntotal)})
        first_records = [
            record
            for record in metadata.values()
            if record.get("chat_id") == chat_id
            and record.get("user_id") == self.user.id
        ]
        self.assertTrue(first_records)
        self.assertTrue(
            any("ORCHID-PLUM-7319" in record.get("chunk_text", "") for record in first_records)
        )

        second_text = (
            "Cedar greenhouse note. The restricted specimen tag is "
            "CEDAR-GLASS-2846. The plant is stored in greenhouse seven."
        )
        second_upload, _ = self._upload_and_process(
            "cedar-note.pdf",
            second_text,
            chat_id=chat_id,
        )
        self.assertEqual(second_upload["chat_id"], chat_id)
        index = faiss.read_index(str(index_path))
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(index.ntotal, len(metadata))
        self.assertTrue(
            any("CEDAR-GLASS-2846" in record.get("chunk_text", "") for record in metadata.values())
        )

        first_answer = self.client.post(
            reverse("workspace_chat"),
            {
                "question": "What is the exact recovery code in the Aurora calibration report?",
                "chat_id": chat_id,
            },
        )
        self.assertEqual(first_answer.status_code, 200, first_answer.content)
        first_payload = first_answer.json()
        self.assertIn("ORCHID-PLUM-7319", first_payload["answer"])
        self.assertTrue(first_payload["retrieved_chunks"])
        self.assertTrue(
            all(chunk.get("chat_id") == chat_id for chunk in first_payload["retrieved_chunks"])
        )
        self.assertTrue(
            any(
                source.get("file_name") == first_upload["stored_as"]
                for source in first_payload["sources"]
            )
        )

        repeated = self.client.post(
            reverse("workspace_chat"),
            {
                "question": "What is the exact recovery code in the Aurora calibration report?",
                "chat_id": chat_id,
            },
        )
        self.assertEqual(repeated.status_code, 200, repeated.content)
        self.assertIn("ORCHID-PLUM-7319", repeated.json()["answer"])

        unrelated = self.client.post(
            reverse("workspace_chat"),
            {
                "question": "What is the launch window for the Europa mission?",
                "chat_id": chat_id,
            },
        )
        self.assertEqual(unrelated.status_code, 200, unrelated.content)
        unrelated_payload = unrelated.json()
        self.assertEqual(
            unrelated_payload["answer"],
            "I can't find related content in the uploaded documents.",
        )
        self.assertEqual(unrelated_payload["sources"], [])

        other_chat_upload, _ = self._upload_and_process(
            "isolated-chat.pdf",
            "Isolated record token MAPLE-EMBER-9062 belongs only to a separate chat.",
        )
        self.assertNotEqual(other_chat_upload["chat_id"], chat_id)
        cross_chat = self.client.post(
            reverse("workspace_chat"),
            {
                "question": "What is the isolated record token MAPLE-EMBER-9062?",
                "chat_id": chat_id,
            },
        )
        self.assertEqual(cross_chat.status_code, 200, cross_chat.content)
        self.assertEqual(
            cross_chat.json()["answer"],
            "I can't find related content in the uploaded documents.",
        )
        self.assertEqual(cross_chat.json()["sources"], [])

        other_user = User.objects.create_user(
            username="live_rag_other",
            email="live-rag-other@example.com",
            password="another-live-rag-password",
        )
        self.client.force_login(other_user)
        other_user_response = self.client.post(
            reverse("workspace_chat"),
            {
                "question": "What is the Aurora recovery code?",
                "chat_id": chat_id,
            },
        )
        self.assertEqual(other_user_response.status_code, 404)


class UploadValidationUnitTests(TestCase):
    def test_validate_upload_accepts_matching_extension_and_type(self):
        file = SimpleUploadedFile("notes.pdf", b"%PDF-1.4", content_type="application/pdf")

        self.assertEqual(
            UploadService.validate_upload(file, "pdf"), "pdf"
        )

    @staticmethod
    def _valid_pdf_bytes() -> bytes:
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Valid PDF upload test content")
        data = doc.tobytes()
        doc.close()
        return data

    @staticmethod
    def _valid_docx_bytes() -> bytes:
        import io
        from docx import Document

        doc = Document()
        doc.add_paragraph("Valid DOCX upload test content")
        buffer = io.BytesIO()
        doc.save(buffer)
        return buffer.getvalue()

    @staticmethod
    def _plain_zip_bytes() -> bytes:
        import io
        import zipfile

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            zf.writestr("notes.txt", "Not a DOCX document")
        return buffer.getvalue()

    def test_validate_upload_accepts_real_pdf_and_docx(self):
        pdf = SimpleUploadedFile("valid.pdf", self._valid_pdf_bytes(), content_type="application/pdf")
        docx = SimpleUploadedFile(
            "valid.docx",
            self._valid_docx_bytes(),
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        self.assertEqual(UploadService.validate_upload(pdf, "pdf"), "pdf")
        self.assertEqual(UploadService.validate_upload(docx, "docx"), "docx")

    def test_validate_upload_rejects_empty_file(self):
        empty = SimpleUploadedFile("empty.pdf", b"", content_type="application/pdf")
        with self.assertRaisesRegex(UploadValidationError, "empty"):
            UploadService.validate_upload(empty, "pdf")

    @override_settings(MAX_UPLOAD_SIZE_BYTES=1024)
    def test_validate_upload_rejects_oversized_file_with_413(self):
        oversized = SimpleUploadedFile(
            "big.pdf",
            b"%PDF-1.4\n" + b"0" * 2048,
            content_type="application/pdf",
        )
        with self.assertRaises(UploadValidationError) as ctx:
            UploadService.validate_upload(oversized, "pdf")
        self.assertEqual(ctx.exception.status, 413)
        self.assertIn("size", ctx.exception.message.lower())

    @override_settings(MAX_UPLOAD_SIZE_BYTES=1024)
    def test_save_file_enforces_limit_on_spoofed_size_and_cleans_partial(self):
        payload = b"%PDF-1.4\n" + b"A" * 2048
        spoofed = SimpleUploadedFile("spoofed.pdf", payload, content_type="application/pdf")
        spoofed.size = 100
        with tempfile.TemporaryDirectory() as directory:
            media_root = Path(directory)
            with override_settings(MEDIA_ROOT=media_root):
                with self.assertRaises(UploadValidationError) as ctx:
                    UploadService.save_file(spoofed, user_id=1)
                self.assertEqual(ctx.exception.status, 413)
                upload_dir = media_root / "uploads" / "1"
                self.assertEqual(list(upload_dir.glob("*")), [])

    def test_validate_upload_rejects_txt_and_pdf_renamed_as_txt(self):
        txt = SimpleUploadedFile("notes.txt", b"plain text", content_type="text/plain")
        disguised = SimpleUploadedFile(
            "fake.txt",
            self._valid_pdf_bytes(),
            content_type="application/pdf",
        )
        for bad_file in (txt, disguised):
            with self.assertRaises(UploadValidationError):
                UploadService.validate_upload(bad_file, "pdf")

    def test_validate_upload_rejects_txt_renamed_as_pdf(self):
        disguised = SimpleUploadedFile(
            "notes.pdf",
            b"This is plain text disguised as a PDF.",
            content_type="application/pdf",
        )
        with self.assertRaisesRegex(UploadValidationError, "content|signature|valid"):
            UploadService.validate_upload(disguised, "pdf")

    def test_validate_upload_rejects_invalid_docx_bytes_and_non_docx_zip(self):
        plain = SimpleUploadedFile(
            "fake.docx",
            b"not a zip archive at all",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        wrong_zip = SimpleUploadedFile(
            "wrong.docx",
            self._plain_zip_bytes(),
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        for bad_file in (plain, wrong_zip):
            with self.assertRaisesRegex(UploadValidationError, "docx|content|valid"):
                UploadService.validate_upload(bad_file, "docx")

    def test_upload_endpoint_handles_duplicates_and_mixed_valid_invalid(self):
        user = User.objects.create_user(
            username="uploadtester",
            email="uploadtester@example.com",
            password="secret123",
        )
        self.client.force_login(user)

        with tempfile.TemporaryDirectory() as directory:
            with override_settings(MEDIA_ROOT=Path(directory)):
                valid_resp = self.client.post(
                    reverse("workspace_upload"),
                    {
                        "type": "pdf",
                        "file": SimpleUploadedFile(
                            "report.pdf",
                            self._valid_pdf_bytes(),
                            content_type="application/pdf",
                        ),
                    },
                )
                self.assertEqual(valid_resp.status_code, 200)
                chat_id = valid_resp.json()["chat_id"]

                # Duplicate in the same chat is rejected.
                dup_resp = self.client.post(
                    reverse("workspace_upload"),
                    {
                        "type": "pdf",
                        "chat_id": chat_id,
                        "file": SimpleUploadedFile(
                            "report.pdf",
                            self._valid_pdf_bytes(),
                            content_type="application/pdf",
                        ),
                    },
                )
                self.assertEqual(dup_resp.status_code, 400)
                self.assertIn("already been uploaded", dup_resp.json()["error"].lower())

                # Same filename in a different chat is allowed.
                other_chat_resp = self.client.post(
                    reverse("workspace_upload"),
                    {
                        "type": "pdf",
                        "file": SimpleUploadedFile(
                            "report.pdf",
                            self._valid_pdf_bytes(),
                            content_type="application/pdf",
                        ),
                    },
                )
                self.assertEqual(other_chat_resp.status_code, 200)
                self.assertNotEqual(other_chat_resp.json()["chat_id"], chat_id)

                # Disguised invalid file in the same chat is rejected without saving.
                bad_resp = self.client.post(
                    reverse("workspace_upload"),
                    {
                        "type": "pdf",
                        "chat_id": chat_id,
                        "file": SimpleUploadedFile(
                            "disguised.pdf",
                            b"hello world not a pdf",
                            content_type="application/pdf",
                        ),
                    },
                )
                self.assertEqual(bad_resp.status_code, 400)

                # Corrupt PDF with a PDF header fails safely during processing.
                corrupt_upload = self.client.post(
                    reverse("workspace_upload"),
                    {
                        "type": "pdf",
                        "chat_id": chat_id,
                        "file": SimpleUploadedFile(
                            "corrupt_header.pdf",
                            b"%PDF-1.4\n%%corrupted garbage bytes",
                            content_type="application/pdf",
                        ),
                    },
                )
                self.assertEqual(corrupt_upload.status_code, 200)
                with patch(
                    "apps.workspace.services.upload_service.process_document",
                    return_value=True,
                ):
                    done_resp = self.client.post(
                        reverse("workspace_done"),
                        {"chat_id": chat_id},
                    )
                self.assertEqual(done_resp.status_code, 400)
                results = {item["filename"]: item for item in done_resp.json()["results"]}
                self.assertEqual(results["report.pdf"]["status"], "completed")
                self.assertEqual(results["corrupt_header.pdf"]["status"], "error")

    def test_validate_upload_rejects_missing_file(self):
        with self.assertRaises(UploadValidationError):
            UploadService.validate_upload(None, "pdf")

    def test_validate_upload_rejects_unknown_file_type(self):
        file = SimpleUploadedFile("notes.pdf", b"%PDF-1.4", content_type="application/pdf")

        with self.assertRaisesRegex(UploadValidationError, "Invalid file type"):
            UploadService.validate_upload(file, "spreadsheet")

    def test_validate_upload_rejects_extension_not_allowed_for_type(self):
        file = SimpleUploadedFile("notes.exe", b"MZ", content_type="application/octet-stream")

        with self.assertRaisesRegex(UploadValidationError, "not allowed"):
            UploadService.validate_upload(file, "pdf")

    def test_upload_rejects_invalid_file_without_creating_orphan_chat(self):
        user = User.objects.create_user(
            username="orphancheck",
            email="orphancheck@example.com",
            password="secret123",
        )
        self.client.force_login(user)
        before_count = Chat.objects.filter(user=user).count()

        with tempfile.TemporaryDirectory() as directory:
            with override_settings(MEDIA_ROOT=Path(directory)):
                resp = self.client.post(
                    reverse("workspace_upload"),
                    {
                        "type": "pdf",
                        "file": SimpleUploadedFile(
                            "disguised.pdf",
                            b"plain text not a pdf",
                            content_type="application/pdf",
                        ),
                    },
                )

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Chat.objects.filter(user=user).count(), before_count)

    def test_upload_duplicate_check_is_case_insensitive(self):
        user = User.objects.create_user(
            username="dupcase",
            email="dupcase@example.com",
            password="secret123",
        )
        self.client.force_login(user)
        with tempfile.TemporaryDirectory() as directory:
            with override_settings(MEDIA_ROOT=Path(directory)):
                first = self.client.post(
                    reverse("workspace_upload"),
                    {
                        "type": "pdf",
                        "file": SimpleUploadedFile(
                            "report.pdf",
                            self._valid_pdf_bytes(),
                            content_type="application/pdf",
                        ),
                    },
                )
                self.assertEqual(first.status_code, 200)
                chat_id = first.json()["chat_id"]

                second = self.client.post(
                    reverse("workspace_upload"),
                    {
                        "type": "pdf",
                        "chat_id": chat_id,
                        "file": SimpleUploadedFile(
                            "REPORT.pdf",
                            self._valid_pdf_bytes(),
                            content_type="application/pdf",
                        ),
                    },
                )
                self.assertEqual(second.status_code, 400)
                self.assertIn("already been uploaded", second.json()["error"].lower())

    @override_settings(MAX_PROFILE_IMAGE_SIZE_BYTES=1024)
    def test_update_profile_rejects_invalid_and_oversized_profile_image(self):
        user = User.objects.create_user(
            username="profcheck",
            email="profcheck@example.com",
            password="secret123",
        )
        self.client.force_login(user)
        with tempfile.TemporaryDirectory() as directory:
            with override_settings(MEDIA_ROOT=Path(directory)):
                # Disguised PHP script
                php_resp = self.client.post(
                    reverse("update_profile"),
                    {
                        "username": "profcheck",
                        "email": "profcheck@example.com",
                        "profile_image": SimpleUploadedFile(
                            "avatar.php",
                            b"<?php echo 1; ?>",
                            content_type="image/png",
                        ),
                    },
                )
                self.assertEqual(php_resp.status_code, 400)
                self.assertFalse(php_resp.json()["success"])

                # Non-image bytes disguised as PNG
                fake_png = self.client.post(
                    reverse("update_profile"),
                    {
                        "username": "profcheck",
                        "email": "profcheck@example.com",
                        "profile_image": SimpleUploadedFile(
                            "avatar.png",
                            b"not actually a png",
                            content_type="image/png",
                        ),
                    },
                )
                self.assertEqual(fake_png.status_code, 400)

                # Oversized PNG
                big_png = self.client.post(
                    reverse("update_profile"),
                    {
                        "username": "profcheck",
                        "email": "profcheck@example.com",
                        "profile_image": SimpleUploadedFile(
                            "big.png",
                            b"\x89PNG\r\n\x1a\n" + b"\x00" * 2048,
                            content_type="image/png",
                        ),
                    },
                )
                self.assertEqual(big_png.status_code, 413)

                # Valid small PNG succeeds
                ok_png = self.client.post(
                    reverse("update_profile"),
                    {
                        "username": "profcheck",
                        "email": "profcheck@example.com",
                        "profile_image": SimpleUploadedFile(
                            "valid.png",
                            b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
                            content_type="image/png",
                        ),
                    },
                )
                self.assertEqual(ok_png.status_code, 200)
                self.assertTrue(ok_png.json()["success"])

    def test_validate_upload_image_and_audio_content_signatures(self):
        valid_samples = [
            ("photo.png", "image", b"\x89PNG\r\n\x1a\n" + b"\x00" * 16),
            ("photo.jpg", "image", b"\xff\xd8\xff\xe0" + b"\x00" * 16),
            ("photo.jpeg", "image", b"\xff\xd8\xff\xe1" + b"\x00" * 16),
            ("photo.webp", "image", b"RIFF\x10\x00\x00\x00WEBP" + b"\x00" * 8),
            ("clip.wav", "audio", b"RIFF\x10\x00\x00\x00WAVE" + b"\x00" * 8),
            ("clip.mp3", "audio", b"ID3\x03\x00\x00" + b"\x00" * 16),
            ("frame.mp3", "audio", b"\xff\xfb\x90\x00" + b"\x00" * 16),
            ("clip.m4a", "audio", b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 8),
            ("clip.webm", "audio", b"\x1a\x45\xdf\xa3" + b"\x00" * 16),
        ]
        for filename, file_type, payload in valid_samples:
            f_ok = SimpleUploadedFile(filename, payload, content_type="application/octet-stream")
            self.assertEqual(UploadService.validate_upload(f_ok, file_type), file_type)

            f_bad = SimpleUploadedFile(filename, b"BADHEADER" * 4, content_type="application/octet-stream")
            with self.assertRaises(UploadValidationError, msg=f"Expected rejection for invalid {filename}"):
                UploadService.validate_upload(f_bad, file_type)


class ChatMessageEditTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="editer", email="editer@example.com", password="secret123")
        self.client.login(username="editer", password="secret123")
        self.chat = Chat.objects.create(user=self.user, title="Edit demo")
        self.message = ChatMessage.objects.create(chat=self.chat, role="user", content="Original message")

    def test_edit_chat_message_updates_content(self):
        response = self.client.post(
            reverse("edit_chat_message", kwargs={"chat_id": self.chat.id, "message_id": self.message.id}),
            {"content": "Updated message"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.message.refresh_from_db()
        self.assertEqual(self.message.content, "Updated message")


class ChatTitleGenerationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="titleuser", email="titleuser@example.com", password="secret123")

    def test_generate_title_from_first_user_message(self):
        self.assertEqual(Chat.generate_title_from_message("What is CSS?"), "CSS")
        self.assertEqual(Chat.generate_title_from_message("What is AI?"), "AI")
        self.assertEqual(Chat.generate_title_from_message("Explain Django"), "Django")
        self.assertEqual(
            Chat.generate_title_from_message(
                "Can you explain how retrieval augmented generation works and how documents are retrieved from the vector database?"
            ),
            "Retrieval Augmented Generation",
        )

    def test_chat_title_persists_from_first_user_message(self):
        chat = Chat.objects.create(user=self.user, title="New Chat")
        ChatMessage.objects.create(chat=chat, role="user", content="What is CSS?")

        chat.refresh_from_db()
        self.assertEqual(chat.title, "New Chat")

        updated = chat.refresh_title_from_first_user_message()
        self.assertTrue(updated)
        self.assertEqual(chat.title, "CSS")

        chat.refresh_from_db()
        self.assertEqual(chat.title, "CSS")


class CleanupIntegrationTests(TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.media_dir = self.temp_dir / "media"
        self.vector_dir = self.temp_dir / "vectorstore"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.vector_dir.mkdir(parents=True, exist_ok=True)

        self.settings_override = override_settings(
            MEDIA_ROOT=self.media_dir,
            VECTORSTORE_DIR=self.vector_dir,
        )
        self.settings_override.enable()

        self.owner = User.objects.create_user(
            username="cleanup_owner",
            email="cleanup_owner@example.com",
            password="secret123",
        )
        self.other = User.objects.create_user(
            username="cleanup_other",
            email="cleanup_other@example.com",
            password="secret123",
        )
        self.client.force_login(self.owner)

    def tearDown(self):
        self.settings_override.disable()
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _seed_vectors(self, items):
        """Seed a real EMBEDDING_DIMENSION FAISS index via VectorIndexer."""
        indexer = VectorIndexer()
        vectors = []
        metadata = []
        for idx, meta in enumerate(items):
            vec = np.zeros(EMBEDDING_DIMENSION, dtype=np.float32)
            vec[idx % EMBEDDING_DIMENSION] = float(idx + 1)
            vectors.append(vec)
            metadata.append(meta)
        indexer.add_embeddings(np.asarray(vectors, dtype=np.float32), metadata)
        return vectors

    def _write_upload(self, user, stored_name, content=b"%PDF-1.4\nhello"):
        rel = Path("uploads") / str(user.id) / stored_name
        full = self.media_dir / rel
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(content)
        return str(rel), full

    def _read_store(self):
        index = faiss.read_index(str(self.vector_dir / "index.faiss"))
        metadata = json.loads(
            (self.vector_dir / "metadata.json").read_text(encoding="utf-8")
        )
        return index, metadata

    def test_purge_reindexes_contiguous_ids_and_allows_subsequent_indexing(self):
        from apps.workspace.services.cleanup_service import CleanupService

        vectors = self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": 1, "filename": "a.pdf", "chunk_text": "A"},
                {"user_id": self.other.id, "chat_id": 2, "filename": "b.pdf", "chunk_text": "B"},
                {"user_id": self.owner.id, "chat_id": 3, "filename": "c.pdf", "chunk_text": "C"},
            ]
        )

        removed = CleanupService.purge_vectors(self.owner.id, chat_id=1)
        self.assertEqual(removed, 1)

        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 2)
        self.assertEqual(sorted(metadata.keys()), ["0", "1"])
        self.assertEqual(metadata["0"]["chunk_text"], "B")
        self.assertEqual(metadata["1"]["chunk_text"], "C")
        self.assertTrue(np.allclose(index.reconstruct(0), vectors[1]))
        self.assertTrue(np.allclose(index.reconstruct(1), vectors[2]))

        # Subsequent indexing must succeed with contiguous IDs.
        new_vec = np.zeros((1, EMBEDDING_DIMENSION), dtype=np.float32)
        new_vec[0, 10] = 5.0
        VectorIndexer().add_embeddings(
            new_vec,
            [{"user_id": self.owner.id, "chat_id": 4, "filename": "d.pdf", "chunk_text": "D"}],
        )
        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 3)
        self.assertEqual(metadata["2"]["chunk_text"], "D")

    def test_purge_handles_empty_store_and_rejects_missing_metadata_for_nonempty_index(self):
        from apps.workspace.services.cleanup_service import CleanupError, CleanupService

        self.assertEqual(CleanupService.purge_vectors(self.owner.id), 0)

        index = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
        index.add(np.ones((1, EMBEDDING_DIMENSION), dtype=np.float32))
        faiss.write_index(index, str(self.vector_dir / "index.faiss"))
        with self.assertRaises(CleanupError):
            CleanupService.purge_vectors(self.owner.id)

    def test_clear_history_cleans_db_faiss_files_session_and_memory_with_isolation(self):
        owner_chat = Chat.objects.create(user=self.owner, title="Owner Chat")
        ChatMessage.objects.create(chat=owner_chat, role="user", content="hi")
        other_chat = Chat.objects.create(user=self.other, title="Other Chat")
        ChatMessage.objects.create(chat=other_chat, role="user", content="keep")

        owner_rel, owner_file = self._write_upload(self.owner, "owner_doc.pdf")
        other_rel, other_file = self._write_upload(self.other, "other_doc.pdf")

        self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": owner_chat.id, "filename": "owner_doc.pdf", "chunk_text": "owner"},
                {"user_id": self.other.id, "chat_id": other_chat.id, "filename": "other_doc.pdf", "chunk_text": "other"},
            ]
        )

        ltm = LongTermMemory()
        ltm.add_memory("Owner memory", user_id=self.owner.id, chat_id=owner_chat.id)
        ltm.add_memory("Other memory", user_id=self.other.id, chat_id=other_chat.id)
        get_short_term_memory().add_turn(owner_chat.id, "q", "a")

        session = self.client.session
        session["uploaded_files"] = [
            {
                "name": "owner_doc.pdf",
                "type": "pdf",
                "path": owner_rel,
                "stored_as": "owner_doc.pdf",
                "chat_id": owner_chat.id,
                "extracted": True,
            }
        ]
        session["uni_activity"] = [{"type": "upload", "title": "owner_doc.pdf"}]
        session.save()

        response = self.client.post(reverse("clear_history"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.assertFalse(Chat.objects.filter(user=self.owner).exists())
        self.assertTrue(Chat.objects.filter(id=other_chat.id).exists())
        self.assertFalse(owner_file.exists())
        self.assertTrue(other_file.exists())
        self.assertEqual(self.client.session.get("uploaded_files"), [])
        self.assertEqual(self.client.session.get("uni_activity"), [])
        self.assertEqual(ltm.get_memories(user_id=self.owner.id), [])
        self.assertEqual(len(ltm.get_memories(user_id=self.other.id)), 1)
        self.assertEqual(get_short_term_memory().get_history(owner_chat.id), [])

        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 1)
        self.assertEqual(list(metadata.keys()), ["0"])
        self.assertEqual(metadata["0"]["user_id"], self.other.id)

    def test_delete_chat_cleans_only_target_chat_across_stores(self):
        chat_a = Chat.objects.create(user=self.owner, title="Chat A")
        chat_b = Chat.objects.create(user=self.owner, title="Chat B")
        rel_a, file_a = self._write_upload(self.owner, "doc_a.pdf")
        rel_b, file_b = self._write_upload(self.owner, "doc_b.pdf")

        self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": chat_a.id, "filename": "doc_a.pdf", "chunk_text": "A"},
                {"user_id": self.owner.id, "chat_id": chat_b.id, "filename": "doc_b.pdf", "chunk_text": "B"},
            ]
        )

        ltm = LongTermMemory()
        ltm.add_memory("Memory A", user_id=self.owner.id, chat_id=chat_a.id)
        ltm.add_memory("Memory B", user_id=self.owner.id, chat_id=chat_b.id)
        get_short_term_memory().add_turn(chat_a.id, "qA", "aA")
        get_short_term_memory().add_turn(chat_b.id, "qB", "aB")

        session = self.client.session
        session["uploaded_files"] = [
            {"name": "doc_a.pdf", "type": "pdf", "path": rel_a, "stored_as": "doc_a.pdf", "chat_id": chat_a.id},
            {"name": "doc_b.pdf", "type": "pdf", "path": rel_b, "stored_as": "doc_b.pdf", "chat_id": chat_b.id},
        ]
        session.save()

        response = self.client.post(reverse("delete_chat", kwargs={"chat_id": chat_a.id}))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.assertFalse(Chat.objects.filter(id=chat_a.id).exists())
        self.assertTrue(Chat.objects.filter(id=chat_b.id).exists())
        self.assertFalse(file_a.exists())
        self.assertTrue(file_b.exists())
        remaining = self.client.session.get("uploaded_files", [])
        self.assertEqual([item["stored_as"] for item in remaining], ["doc_b.pdf"])
        self.assertEqual(ltm.get_memories(user_id=self.owner.id, chat_id=chat_a.id), [])
        self.assertEqual(len(ltm.get_memories(user_id=self.owner.id, chat_id=chat_b.id)), 1)
        self.assertEqual(get_short_term_memory().get_history(chat_a.id), [])
        self.assertEqual(len(get_short_term_memory().get_history(chat_b.id)), 2)

        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 1)
        self.assertEqual(list(metadata.keys()), ["0"])
        self.assertEqual(metadata["0"]["chat_id"], chat_b.id)

    def test_delete_chat_aborts_and_preserves_db_when_vector_purge_fails(self):
        chat_a = Chat.objects.create(user=self.owner, title="Protected Chat")
        rel_a, file_a = self._write_upload(self.owner, "doc_a.pdf")
        self._seed_vectors(
            [{"user_id": self.owner.id, "chat_id": chat_a.id, "filename": "doc_a.pdf", "chunk_text": "A"}]
        )
        (self.vector_dir / "metadata.json").write_text("{corrupt-json", encoding="utf-8")

        session = self.client.session
        session["uploaded_files"] = [
            {"name": "doc_a.pdf", "type": "pdf", "path": rel_a, "stored_as": "doc_a.pdf", "chat_id": chat_a.id},
        ]
        session.save()

        response = self.client.post(reverse("delete_chat", kwargs={"chat_id": chat_a.id}))
        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.json()["success"])
        self.assertTrue(Chat.objects.filter(id=chat_a.id).exists())
        self.assertTrue(file_a.exists())
        self.assertEqual(len(self.client.session.get("uploaded_files", [])), 1)

    def test_clear_history_aborts_and_preserves_db_when_vector_purge_fails(self):
        chat_a = Chat.objects.create(user=self.owner, title="History Chat")
        self._seed_vectors(
            [{"user_id": self.owner.id, "chat_id": chat_a.id, "filename": "doc_a.pdf", "chunk_text": "A"}]
        )
        (self.vector_dir / "metadata.json").write_text("{corrupt-json", encoding="utf-8")

        response = self.client.post(reverse("clear_history"))
        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.json()["success"])
        self.assertTrue(Chat.objects.filter(id=chat_a.id).exists())

    def test_remove_file_purges_vectors_and_aborts_on_purge_failure(self):
        chat = Chat.objects.create(user=self.owner, title="Remove Chat")
        rel_1, file_1 = self._write_upload(self.owner, "doc_1.pdf")
        rel_2, file_2 = self._write_upload(self.owner, "doc_2.pdf")
        self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": chat.id, "filename": "doc_1.pdf", "chunk_text": "One"},
                {"user_id": self.owner.id, "chat_id": chat.id, "filename": "doc_2.pdf", "chunk_text": "Two"},
            ]
        )

        session = self.client.session
        session["uploaded_files"] = [
            {"name": "doc_1.pdf", "type": "pdf", "path": rel_1, "stored_as": "doc_1.pdf", "chat_id": chat.id},
            {"name": "doc_2.pdf", "type": "pdf", "path": rel_2, "stored_as": "doc_2.pdf", "chat_id": chat.id},
        ]
        session.save()

        # Corrupt metadata -> remove must fail and keep doc_1 intact.
        original_meta = (self.vector_dir / "metadata.json").read_text(encoding="utf-8")
        (self.vector_dir / "metadata.json").write_text("{bad", encoding="utf-8")
        failed = self.client.post(
            reverse("workspace_remove"),
            {"stored_name": "doc_1.pdf", "chat_id": chat.id},
        )
        self.assertEqual(failed.status_code, 500)
        self.assertTrue(file_1.exists())
        self.assertEqual(len(self.client.session.get("uploaded_files", [])), 2)

        # Restore metadata -> remove succeeds and re-indexes doc_2 to "0".
        (self.vector_dir / "metadata.json").write_text(original_meta, encoding="utf-8")
        ok = self.client.post(
            reverse("workspace_remove"),
            {"stored_name": "doc_1.pdf", "chat_id": chat.id},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertFalse(file_1.exists())
        self.assertTrue(file_2.exists())
        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 1)
        self.assertEqual(list(metadata.keys()), ["0"])
        self.assertEqual(metadata["0"]["filename"], "doc_2.pdf")

    def test_delete_account_cleans_all_user_data_including_profile_image_and_preserves_other(self):
        from apps.accounts.models import UserProfile

        owner_chat = Chat.objects.create(user=self.owner, title="Account Chat")
        other_chat = Chat.objects.create(user=self.other, title="Other Chat")
        _, owner_file = self._write_upload(self.owner, "stale_other_session.pdf")
        _, other_file = self._write_upload(self.other, "other_keep.pdf")

        profile, _ = UserProfile.objects.get_or_create(user=self.owner)
        profile.profile_image.save("avatar.png", SimpleUploadedFile("avatar.png", b"png"), save=True)
        avatar_path = Path(profile.profile_image.path)
        self.assertTrue(avatar_path.exists())

        self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": owner_chat.id, "filename": "stale_other_session.pdf", "chunk_text": "Owner"},
                {"user_id": self.other.id, "chat_id": other_chat.id, "filename": "other_keep.pdf", "chunk_text": "Other"},
            ]
        )
        ltm = LongTermMemory()
        ltm.add_memory("Owner fact", user_id=self.owner.id, chat_id=owner_chat.id)
        ltm.add_memory("Other fact", user_id=self.other.id, chat_id=other_chat.id)

        response = self.client.post(reverse("delete_account"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.assertFalse(User.objects.filter(id=self.owner.id).exists())
        self.assertTrue(User.objects.filter(id=self.other.id).exists())
        self.assertFalse(owner_file.exists())
        self.assertFalse(avatar_path.exists())
        self.assertTrue(other_file.exists())
        self.assertEqual(ltm.get_memories(user_id=self.owner.id), [])
        self.assertEqual(len(ltm.get_memories(user_id=self.other.id)), 1)

        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 1)
        self.assertEqual(list(metadata.keys()), ["0"])
        self.assertEqual(metadata["0"]["user_id"], self.other.id)

    def test_delete_account_aborts_when_vector_purge_fails(self):
        owner_chat = Chat.objects.create(user=self.owner, title="Account Chat")
        self._seed_vectors(
            [{"user_id": self.owner.id, "chat_id": owner_chat.id, "filename": "doc.pdf", "chunk_text": "Owner"}]
        )
        (self.vector_dir / "metadata.json").write_text("{corrupt", encoding="utf-8")

        response = self.client.post(reverse("delete_account"))
        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.json()["success"])
        self.assertTrue(User.objects.filter(id=self.owner.id).exists())

    def test_delete_user_data_cleans_owner_and_preserves_other(self):
        owner_chat = Chat.objects.create(user=self.owner, title="Data Chat")
        other_chat = Chat.objects.create(user=self.other, title="Other Data Chat")
        _, owner_file = self._write_upload(self.owner, "owner_data.pdf")
        _, other_file = self._write_upload(self.other, "other_data.pdf")
        self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": owner_chat.id, "filename": "owner_data.pdf", "chunk_text": "Owner"},
                {"user_id": self.other.id, "chat_id": other_chat.id, "filename": "other_data.pdf", "chunk_text": "Other"},
            ]
        )
        ltm = LongTermMemory()
        ltm.add_memory("Owner data mem", user_id=self.owner.id, chat_id=owner_chat.id)
        ltm.add_memory("Other data mem", user_id=self.other.id, chat_id=other_chat.id)

        response = self.client.post(reverse("delete_user_data"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertFalse(Chat.objects.filter(user=self.owner).exists())
        self.assertTrue(Chat.objects.filter(id=other_chat.id).exists())
        self.assertFalse(owner_file.exists())
        self.assertTrue(other_file.exists())
        self.assertEqual(ltm.get_memories(user_id=self.owner.id), [])
        self.assertEqual(len(ltm.get_memories(user_id=self.other.id)), 1)
        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 1)
        self.assertEqual(list(metadata.keys()), ["0"])
        self.assertEqual(metadata["0"]["user_id"], self.other.id)

    def test_purge_vectors_rolls_back_index_atomically_when_metadata_replace_fails(self):
        import os as _os
        from unittest.mock import patch

        from apps.workspace.services.cleanup_service import CleanupError, CleanupService

        vectors = self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": 1, "filename": "a.pdf", "chunk_text": "A"},
                {"user_id": self.other.id, "chat_id": 2, "filename": "b.pdf", "chunk_text": "B"},
            ]
        )
        original_replace = _os.replace
        calls = {"count": 0}

        def failing_replace(src, dst):
            calls["count"] += 1
            if str(dst).endswith("metadata.json"):
                raise OSError("simulated metadata replace failure")
            return original_replace(src, dst)

        with patch("apps.workspace.services.cleanup_service.os.replace", side_effect=failing_replace):
            with self.assertRaises(CleanupError):
                CleanupService.purge_vectors(self.owner.id, chat_id=1)

        # index.faiss and metadata.json must BOTH still reflect the pre-purge state.
        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 2)
        self.assertEqual(sorted(metadata.keys()), ["0", "1"])
        self.assertEqual(metadata["0"]["chunk_text"], "A")
        self.assertEqual(metadata["1"]["chunk_text"], "B")
        self.assertTrue(np.allclose(index.reconstruct(0), vectors[0]))
        self.assertTrue(np.allclose(index.reconstruct(1), vectors[1]))
        # Rollback must use os.replace (at least 3 replace calls: index, failed metadata, rollback index).
        self.assertGreaterEqual(calls["count"], 3)

    def test_delete_chat_removes_previous_session_upload_tracked_in_faiss_metadata(self):
        chat_a = Chat.objects.create(user=self.owner, title="Old Session Chat")
        chat_b = Chat.objects.create(user=self.owner, title="Keep Chat")
        _, file_a = self._write_upload(self.owner, "old_session_doc.pdf")
        _, file_b = self._write_upload(self.owner, "keep_doc.pdf")

        self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": chat_a.id, "filename": "old_session_doc.pdf", "chunk_text": "A"},
                {"user_id": self.owner.id, "chat_id": chat_b.id, "filename": "keep_doc.pdf", "chunk_text": "B"},
            ]
        )

        # Intentionally leave active session empty to simulate a previous browser session.
        response = self.client.post(reverse("delete_chat", kwargs={"chat_id": chat_a.id}))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Chat.objects.filter(id=chat_a.id).exists())
        self.assertFalse(file_a.exists())
        self.assertTrue(file_b.exists())
        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 1)
        self.assertEqual(metadata["0"]["filename"], "keep_doc.pdf")

    def test_delete_document_removes_previous_session_doc_tracked_in_faiss_metadata(self):
        chat = Chat.objects.create(user=self.owner, title="History Doc Chat")
        _, file_1 = self._write_upload(self.owner, "hist_doc_1.pdf")
        _, file_2 = self._write_upload(self.owner, "hist_doc_2.pdf")

        self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": chat.id, "filename": "hist_doc_1.pdf", "chunk_text": "One"},
                {"user_id": self.owner.id, "chat_id": chat.id, "filename": "hist_doc_2.pdf", "chunk_text": "Two"},
            ]
        )

        response = self.client.post(
            reverse("workspace_remove"),
            {"stored_name": "hist_doc_1.pdf", "chat_id": chat.id},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertFalse(file_1.exists())
        self.assertTrue(file_2.exists())
        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 1)
        self.assertEqual(metadata["0"]["filename"], "hist_doc_2.pdf")

    def test_remove_file_returns_500_on_disk_unlink_failure(self):
        from unittest.mock import patch

        chat = Chat.objects.create(user=self.owner, title="Unlink Fail Chat")
        rel_1, file_1 = self._write_upload(self.owner, "locked.pdf")
        self._seed_vectors(
            [{"user_id": self.owner.id, "chat_id": chat.id, "filename": "locked.pdf", "chunk_text": "Locked"}]
        )
        session = self.client.session
        session["uploaded_files"] = [
            {"name": "locked.pdf", "type": "pdf", "path": rel_1, "stored_as": "locked.pdf", "chat_id": chat.id},
        ]
        session.save()

        with patch("pathlib.Path.unlink", side_effect=OSError("file busy")):
            response = self.client.post(
                reverse("workspace_remove"),
                {"stored_name": "locked.pdf", "chat_id": chat.id},
            )

        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.json()["success"])
        self.assertTrue(file_1.exists())

    def test_upload_service_remove_file_blocks_path_traversal(self):
        from django.test import RequestFactory

        outside = self.temp_dir / "outside_secret.txt"
        outside.write_text("do not delete", encoding="utf-8")

        session = self.client.session
        session["uploaded_files"] = [
            {
                "name": "evil.pdf",
                "type": "pdf",
                "path": "../outside_secret.txt",
                "stored_as": "evil.pdf",
                "chat_id": 1,
            }
        ]
        session.save()

        request = RequestFactory().post("/workspace/remove/")
        request.session = session

        payload = UploadService.remove_file(request, "evil.pdf", chat_id=1)
        self.assertFalse(payload["success"])
        self.assertTrue(outside.exists())

    def test_delete_account_keeps_user_authenticated_when_user_delete_fails(self):
        from unittest.mock import patch

        owner_chat = Chat.objects.create(user=self.owner, title="Account Chat")
        self._seed_vectors(
            [{"user_id": self.owner.id, "chat_id": owner_chat.id, "filename": "doc.pdf", "chunk_text": "Owner"}]
        )

        with patch.object(User, "delete", side_effect=RuntimeError("db failure")):
            response = self.client.post(reverse("delete_account"))

        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.json()["success"])
        self.assertTrue(User.objects.filter(id=self.owner.id).exists())
        # Session must remain authenticated when account deletion fails.
        profile_resp = self.client.get(reverse("profile_data"))
        self.assertEqual(profile_resp.status_code, 200)

    def test_long_term_memory_clear_raises_cleanup_error_on_write_failure(self):
        from unittest.mock import patch

        from django.test import RequestFactory
        from apps.workspace.services.cleanup_service import CleanupError, CleanupService

        chat = Chat.objects.create(user=self.owner, title="Mem Fail Chat")
        LongTermMemory().add_memory("Remember me", user_id=self.owner.id, chat_id=chat.id)

        request = RequestFactory().post(reverse("clear_history"))
        request.session = self.client.session
        with patch("apps.RAG.memory.long_term.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(CleanupError):
                CleanupService.clear_history(request, self.owner)

    def test_concurrent_vector_add_and_purge_maintain_consistency(self):
        from concurrent.futures import ThreadPoolExecutor

        from apps.workspace.services.cleanup_service import CleanupService

        self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": 100, "filename": "seed.pdf", "chunk_text": "Seed"},
                {"user_id": self.other.id, "chat_id": 200, "filename": "keep.pdf", "chunk_text": "Keep"},
            ]
        )

        errors = []

        def add_worker(worker_idx):
            try:
                vec = np.zeros((1, EMBEDDING_DIMENSION), dtype=np.float32)
                vec[0, (worker_idx + 5) % EMBEDDING_DIMENSION] = float(worker_idx + 1)
                VectorIndexer().add_embeddings(
                    vec,
                    [
                        {
                            "user_id": self.other.id,
                            "chat_id": 200,
                            "filename": f"w_{worker_idx}.pdf",
                            "chunk_text": f"Worker {worker_idx}",
                        }
                    ],
                )
            except Exception as exc:
                errors.append(exc)

        def purge_worker():
            try:
                CleanupService.purge_vectors(self.owner.id, chat_id=100)
            except Exception as exc:
                errors.append(exc)

        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = [pool.submit(add_worker, i) for i in range(4)]
            futures.append(pool.submit(purge_worker))
            for future in futures:
                future.result()

        self.assertEqual(errors, [])
        index, metadata = self._read_store()
        self.assertEqual(index.ntotal, 5)
        self.assertEqual(len(metadata), 5)
        self.assertEqual(sorted(int(k) for k in metadata.keys()), [0, 1, 2, 3, 4])
        self.assertTrue(
            all(rec["user_id"] == self.other.id for rec in metadata.values())
        )

    def test_similarity_searcher_returns_reindexed_vector_metadata_after_purge(self):
        from apps.RAG.retrieval.loader import IndexLoader
        from apps.RAG.retrieval.search import SimilaritySearcher
        from apps.workspace.services.cleanup_service import CleanupService

        vectors = self._seed_vectors(
            [
                {"user_id": self.owner.id, "chat_id": 1, "filename": "a.pdf", "chunk_text": "Delete Me"},
                {"user_id": self.other.id, "chat_id": 2, "filename": "b.pdf", "chunk_text": "Surviving Vector"},
            ]
        )
        CleanupService.purge_vectors(self.owner.id, chat_id=1)

        loader = IndexLoader(
            index_path=self.vector_dir / "index.faiss",
            metadata_path=self.vector_dir / "metadata.json",
            dimension=EMBEDDING_DIMENSION,
        )
        searcher = SimilaritySearcher(loader=loader)
        distances, indices = searcher.search(
            vectors[1],
            top_k=1,
            chat_id=2,
            user_id=self.other.id,
        )
        self.assertEqual(len(indices[0]), 1)
        hit_id = str(int(indices[0][0]))
        self.assertEqual(hit_id, "0")
        self.assertEqual(loader.get_metadata()[hit_id]["chunk_text"], "Surviving Vector")
        self.assertLess(float(distances[0][0]), 1e-4)


class ChatInputValidationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="chatvalidator",
            email="chatvalidator@example.com",
            password="secret123",
        )
        self.client.force_login(self.user)
        self.chat = Chat.objects.create(user=self.user, title="Validation chat")

    def _mock_rag_response(self):
        return {
            "answer": "Grounded answer.",
            "sources": [],
            "document_sources": [],
            "retrieved_chunks": [],
        }

    def test_empty_and_whitespace_questions_rejected_before_rag(self):
        with patch("apps.workspace.views.RAGService.answer") as mock_answer:
            for value in ("", "   \n\t  "):
                response = self.client.post(
                    reverse("workspace_chat"),
                    {"question": value, "chat_id": self.chat.id},
                )
                self.assertEqual(response.status_code, 400)
                self.assertFalse(response.json()["success"])
            mock_answer.assert_not_called()

    @override_settings(MAX_CHAT_QUESTION_LENGTH=4000)
    def test_question_length_boundaries(self):
        with patch(
            "apps.workspace.views.RAGService.answer",
            return_value=self._mock_rag_response(),
        ) as mock_answer:
            ok_resp = self.client.post(
                reverse("workspace_chat"),
                {"question": "a" * 4000, "chat_id": self.chat.id},
            )
            self.assertEqual(ok_resp.status_code, 200)
            self.assertEqual(mock_answer.call_count, 1)

            for oversized in ("a" * 4001, "x" * 100000):
                bad_resp = self.client.post(
                    reverse("workspace_chat"),
                    {"question": oversized, "chat_id": self.chat.id},
                )
                self.assertEqual(bad_resp.status_code, 400)
                self.assertFalse(bad_resp.json()["success"])
                self.assertIn("4000", bad_resp.json()["error"])

            # Oversized questions must never reach RAG.
            self.assertEqual(mock_answer.call_count, 1)

    @override_settings(MAX_CHAT_QUESTION_LENGTH=500)
    def test_oversized_question_does_not_create_new_chat(self):
        before_count = Chat.objects.filter(user=self.user).count()
        with patch("apps.workspace.views.RAGService.answer") as mock_answer:
            response = self.client.post(
                reverse("workspace_chat"),
                {"question": "q" * 501},
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Chat.objects.filter(user=self.user).count(), before_count)
        mock_answer.assert_not_called()

    def test_top_k_valid_and_missing_values(self):
        with patch(
            "apps.workspace.views.RAGService.answer",
            return_value=self._mock_rag_response(),
        ) as mock_answer:
            for raw, expected in [(None, 5), ("", 5), ("1", 1), ("5", 5), ("20", 20)]:
                data = {"question": "Valid question?", "chat_id": self.chat.id}
                if raw is not None:
                    data["top_k"] = raw
                response = self.client.post(reverse("workspace_chat"), data)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(mock_answer.call_args.args[1].top_k, expected)

    def test_top_k_out_of_range_and_invalid_values_return_400(self):
        with patch("apps.workspace.views.RAGService.answer") as mock_answer:
            for bad_value in ("0", "-1", "-50", "21", "100", "null", "abc", "3.5"):
                response = self.client.post(
                    reverse("workspace_chat"),
                    {
                        "question": "Valid question?",
                        "chat_id": self.chat.id,
                        "top_k": bad_value,
                    },
                )
                self.assertEqual(
                    response.status_code,
                    400,
                    f"Expected 400 for top_k={bad_value!r}, got {response.status_code}",
                )
                self.assertFalse(response.json()["success"])
            mock_answer.assert_not_called()

    @override_settings(MAX_CHAT_QUESTION_LENGTH=4000)
    def test_multilingual_questions_accepted(self):
        questions = [
            "What is the main topic of the document?",
            "इस दस्तावेज़ का मुख्य विषय क्या है?",
            "या दस्तऐवजाचा मुख्य विषय काय आहे?",
            "Is document ka main summary batao please?",
        ]
        with patch(
            "apps.workspace.views.RAGService.answer",
            return_value=self._mock_rag_response(),
        ):
            for question in questions:
                response = self.client.post(
                    reverse("workspace_chat"),
                    {"question": question, "chat_id": self.chat.id},
                )
                self.assertEqual(response.status_code, 200)

    @override_settings(MAX_CHAT_QUESTION_LENGTH=4000)
    def test_edit_chat_message_rejects_oversized_content(self):
        message = ChatMessage.objects.create(
            chat=self.chat,
            role="user",
            content="Original message",
        )
        response = self.client.post(
            reverse(
                "edit_chat_message",
                kwargs={"chat_id": self.chat.id, "message_id": message.id},
            ),
            {"content": "x" * 4001},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["success"])
        message.refresh_from_db()
        self.assertEqual(message.content, "Original message")

    def test_chat_maps_llm_offline_timeout_and_retrieval_errors(self):
        from apps.RAG.retrieval.exceptions import (
            LLMConnectionError,
            LLMTimeoutError,
            RetrievalError,
        )

        cases = [
            (LLMConnectionError("refused"), 503, "offline"),
            (LLMTimeoutError("timed out"), 504, "timed out"),
            (RetrievalError("secret /internal/path faiss id=42"), 500, "can't find related content"),
            (RuntimeError("unexpected boom"), 500, "unexpected error"),
        ]
        for exc, expected_status, expected_snippet in cases:
            with patch("apps.workspace.views.RAGService.answer", side_effect=exc):
                resp = self.client.post(
                    reverse("workspace_chat"),
                    {"question": "Valid question?", "chat_id": self.chat.id},
                )
            self.assertEqual(resp.status_code, expected_status)
            body = resp.json()["error"].lower()
            self.assertIn(expected_snippet, body)
            self.assertNotIn("/internal/path", body)

    def test_update_profile_replaces_old_profile_image_and_removes_photo(self):
        png_1 = b"\x89PNG\r\n\x1a\n" + b"\x01" * 24
        png_2 = b"\x89PNG\r\n\x1a\n" + b"\x02" * 24
        with tempfile.TemporaryDirectory() as directory:
            media_root = Path(directory)
            with override_settings(MEDIA_ROOT=media_root):
                r1 = self.client.post(
                    reverse("update_profile"),
                    {
                        "username": self.user.username,
                        "email": self.user.email,
                        "profile_image": SimpleUploadedFile("first.png", png_1, content_type="image/png"),
                    },
                )
                self.assertEqual(r1.status_code, 200)
                first_url = r1.json()["profile"]["profile_image"]
                first_name = Path(first_url).name
                self.assertTrue((media_root / "profile_photos" / first_name).exists())

                r2 = self.client.post(
                    reverse("update_profile"),
                    {
                        "username": self.user.username,
                        "email": self.user.email,
                        "profile_image": SimpleUploadedFile("second.png", png_2, content_type="image/png"),
                    },
                )
                self.assertEqual(r2.status_code, 200)
                second_name = Path(r2.json()["profile"]["profile_image"]).name
                self.assertFalse((media_root / "profile_photos" / first_name).exists())
                self.assertTrue((media_root / "profile_photos" / second_name).exists())

                r3 = self.client.post(
                    reverse("update_profile"),
                    {
                        "username": self.user.username,
                        "email": self.user.email,
                        "remove_photo": "true",
                    },
                )
                self.assertEqual(r3.status_code, 200)
                self.assertTrue(r3.json()["profile"]["photo_removed"])
                self.assertFalse((media_root / "profile_photos" / second_name).exists())

    def test_workspace_settings_privacy_rename_and_password_api_contracts(self):
        # Settings save/get
        self.assertEqual(self.client.post(reverse("save_user_settings"), {}).status_code, 400)
        s_ok = self.client.post(
            reverse("save_user_settings"),
            {"theme": "dark", "font_size": "large", "accent_color": "green"},
        )
        self.assertEqual(s_ok.status_code, 200)
        self.assertEqual(self.client.get(reverse("get_user_settings")).json()["settings"]["theme"], "dark")

        # Privacy save/get
        p_ok = self.client.post(reverse("save_privacy"), {"analytics": "0", "training": "1"})
        self.assertEqual(p_ok.status_code, 200)
        p_get = self.client.get(reverse("get_privacy")).json()["privacy"]
        self.assertFalse(p_get["analytics"])
        self.assertTrue(p_get["training"])

        # Rename chat validation & success
        rename_url = reverse("rename_chat", kwargs={"chat_id": self.chat.id})
        self.assertEqual(self.client.post(rename_url, {"title": ""}).status_code, 400)
        self.assertEqual(self.client.post(rename_url, {"title": "a" * 256}).status_code, 400)
        self.assertEqual(self.client.post(rename_url, {"title": "Renamed"}).status_code, 200)
        self.chat.refresh_from_db()
        self.assertEqual(self.chat.title, "Renamed")

        # Change password validation & success
        pw_url = reverse("change_password")
        self.assertEqual(
            self.client.post(pw_url, {"current_password": "wrong", "new_password": "newstrongpassword", "confirm_password": "newstrongpassword"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(pw_url, {"current_password": "secret123", "new_password": "short", "confirm_password": "short"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(pw_url, {"current_password": "secret123", "new_password": "newstrongpassword", "confirm_password": "mismatchpassword"}).status_code,
            400,
        )
        ok_pw = self.client.post(
            pw_url,
            {"current_password": "secret123", "new_password": "newstrongpassword", "confirm_password": "newstrongpassword"},
        )
        self.assertEqual(ok_pw.status_code, 200)
        self.assertTrue(ok_pw.json()["success"])
