import json
import logging

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .services import ChatService

logger = logging.getLogger(__name__)

REQUEST_LIMIT = 5000


@csrf_exempt
@require_http_methods(["POST"])
def chat_view(request):
    """
    Handle POST /api/chat/.

    Reads a JSON body containing a ``question`` field and delegates the
    business logic to ``ChatService``. Keeps the view thin: no RAG/LLM
    logic lives here.
    """
    logger.info("Chat request received (method=%s)", request.method)

    if request.body:
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            logger.warning("Chat request rejected: invalid JSON body.")
            return JsonResponse(
                {"success": False, "error": "Request body is not valid JSON."},
                status=400,
            )
    else:
        payload = None

    if not isinstance(payload, dict):
        logger.warning("Chat request rejected: body must be a JSON object.")
        return JsonResponse(
            {"success": False, "error": "Request body must be a JSON object."},
            status=400,
        )

    question = payload.get("question")
    if not isinstance(question, str):
        logger.warning("Chat request rejected: 'question' must be a string.")
        return JsonResponse(
            {"success": False, "error": "Field 'question' must be a string."},
            status=400,
        )

    question = question.strip()
    if not question:
        logger.warning("Chat request rejected: empty question.")
        return JsonResponse(
            {"success": False, "error": "Question cannot be empty."},
            status=400,
        )

    logger.info("Chat question received: %r", question)

    response = ChatService.answer(question)
    logger.info("Chat response sent: success=%s", response.get("success"))

    return JsonResponse(response)

