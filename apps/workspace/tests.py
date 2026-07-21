from django.test import SimpleTestCase
from django.urls import reverse


class WorkspacePageTests(SimpleTestCase):
    def test_workspace_page_renders(self):
        response = self.client.get(reverse('workspace'))
        self.assertEqual(response.status_code, 200)
