from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from django.urls import reverse

from apps.RAG.retrieval.filters import apply_filters
from apps.RAG.retrieval.rag_service import RAGConfig

User = get_user_model()


class WorkspacePageTests(SimpleTestCase):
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
