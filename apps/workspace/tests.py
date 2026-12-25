from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.RAG.retrieval.filters import apply_filters
from apps.RAG.retrieval.rag_service import RAGConfig
from apps.workspace.models import Chat, ChatMessage
from apps.workspace.services.upload_service import UploadService
from apps.workspace.exceptions import UploadValidationError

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


class UploadValidationUnitTests(TestCase):
    def test_validate_upload_accepts_matching_extension_and_type(self):
        file = SimpleUploadedFile("notes.pdf", b"%PDF-1.4", content_type="application/pdf")

        self.assertEqual(UploadService.validate_upload(file, "pdf"), "pdf")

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
