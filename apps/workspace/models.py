import re

from django.conf import settings
from django.db import models


class Chat(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chats",
    )
    title = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @staticmethod
    def generate_title_from_message(message):
        """Convert a user question into a concise, readable chat title."""
        cleaned = (message or "").replace("\r", " ").replace("\n", " ")
        cleaned = re.sub(r"\s+", " ", cleaned).strip()

        if not cleaned:
            return "New Chat"

        while True:
            lower = cleaned.lower()
            changed = False
            for prefix in (
                "what is ",
                "what are ",
                "what's ",
                "who is ",
                "who are ",
                "when is ",
                "when are ",
                "where is ",
                "where are ",
                "why is ",
                "why are ",
                "how is ",
                "how are ",
                "how do ",
                "how does ",
                "how ",
                "can you ",
                "could you ",
                "would you ",
                "should you ",
                "please ",
                "explain ",
                "describe ",
                "define ",
                "tell me about ",
                "tell me ",
                "give me ",
                "give an overview of ",
                "summarize ",
            ):
                if lower.startswith(prefix):
                    cleaned = cleaned[len(prefix):].strip()
                    changed = True
                    break
            if not changed:
                break

        cleaned = re.split(r"\s+(?:works?|means?|is|are|does|do)\b", cleaned, maxsplit=1)[0].strip()
        cleaned = re.sub(r"\b(?:in simple words|for beginners|in detail|in plain english|briefly|quickly|step by step)\b.*$", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"[\(\)\[\]\{\}]", "", cleaned)
        cleaned = cleaned.strip(" \t\n\r-—–_:;,.?!'\"")

        if not cleaned:
            return "New Chat"

        words = cleaned.split()
        if len(words) > 5:
            words = words[:5]
        title = " ".join(words).strip()
        title = re.sub(r"[\s\t\n\r]+", " ", title)
        title = title.strip(" \t\n\r-—–_:;,.?!'\"")

        if not title:
            return "New Chat"

        words = title.split()
        formatted_parts = []
        acronym_words = {"ai", "css", "rag", "api", "ui", "sql", "html", "xml", "json", "pdf", "docx", "ml"}
        for word in words:
            lower_word = word.lower()
            if lower_word in acronym_words:
                formatted_parts.append(lower_word.upper())
            elif word.isupper():
                formatted_parts.append(word)
            else:
                formatted_parts.append(word[:1].upper() + word[1:].lower())

        return " ".join(formatted_parts)

    def refresh_title_from_first_user_message(self):
        """Persist the chat title from the first user message when the default name is still in use."""
        first_message = self.messages.filter(role="user").order_by("created_at", "id").first()
        if first_message is None:
            return False

        generated = self.generate_title_from_message(first_message.content)
        if generated == "New Chat":
            return False

        normalized_existing = (self.title or "").strip()
        if normalized_existing.lower() == generated.lower():
            return False

        self.title = generated
        self.save(update_fields=["title"])
        return True

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.title} - {self.user.username}"


class ChatMessage(models.Model):
    ROLE_CHOICES = (
        ("user", "User"),
        ("assistant", "Assistant"),
    )

    chat = models.ForeignKey(
        Chat,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.role} - {self.chat.title}"