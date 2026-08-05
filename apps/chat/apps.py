from django.apps import AppConfig


class ChatConfig(AppConfig):
    """App configuration for the chat API."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.chat"

