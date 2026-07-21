from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class AuthFlowTests(TestCase):
    def test_login_page_renders(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)

    def test_signup_creates_user_and_redirects_to_workspace(self):
        response = self.client.post(
            reverse('login'),
            {
                'form_type': 'signup',
                'fullname': 'Jane Doe',
                'username': 'janedoe',
                'email': 'jane@example.com',
                'password': 'strongpass123',
                'confirmPassword': 'strongpass123',
            },
        )

        self.assertRedirects(response, reverse('workspace'))
        self.assertTrue(get_user_model().objects.filter(email='jane@example.com').exists())

    def test_login_authenticates_existing_user(self):
        user = get_user_model().objects.create_user(
            username='demo',
            email='demo@example.com',
            password='strongpass123',
        )

        response = self.client.post(
            reverse('login'),
            {
                'form_type': 'login',
                'email': 'demo@example.com',
                'password': 'strongpass123',
            },
        )

        self.assertRedirects(response, reverse('workspace'))
        self.assertTrue(response.wsgi_request.user.is_authenticated)
