import logging

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST
from apps.workspace.exceptions import UploadSaveError, UploadValidationError
from apps.workspace.services.upload_service import UploadService
from apps.RAG.retrieval.services.rag_service import RAGService, RAGConfig
from apps.RAG.retrieval.exceptions import (
    RetrievalError,
    EmbeddingError,
    LLMConnectionError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)


@login_required
def home(request):
    uploaded_files = request.session.get("uploaded_files", [])

    pdf_count = 0
    doc_count = 0
    image_count = 0
    audio_count = 0

    for item in uploaded_files:

        file_type = item.get("type", "").lower()

        if file_type == "pdf":
            pdf_count += 1

        elif file_type == "docx":
            doc_count += 1

        elif file_type == "image":
            image_count += 1

        elif file_type == "audio":
            audio_count += 1

    context = {
        "uploaded_files": uploaded_files,
        "pdf_count": pdf_count,
        "doc_count": doc_count,
        "image_count": image_count,
        "audio_count": audio_count,
    }

    return render(request, "workspace/index.html", context)


@login_required
@require_POST
def upload(request):
    try:
        payload = UploadService.process_upload(
            request,
            request.FILES.get("file"),
            request.POST.get("type"),
        )
        return JsonResponse(payload)
    except UploadValidationError as exc:
        return JsonResponse({"success": False, "error": exc.message}, status=exc.status)
    except UploadSaveError as exc:
        return JsonResponse({"success": False, "error": exc.message}, status=500)


@login_required
@require_POST
def remove_file(request):
    """Remove an uploaded file from backend storage and session."""
    stored_name = request.POST.get("stored_name")
    if not stored_name:
        return JsonResponse({"success": False, "error": "No stored_name provided."}, status=400)

    payload = UploadService.remove_file(request, stored_name)
    status = 200 if payload["success"] else 404
    return JsonResponse(payload, status=status)


@login_required
@require_POST
def done(request):
    """Start extraction for all remaining uploaded files."""
    payload = UploadService.process_done(request)
    status = 200 if payload["success"] else 400
    return JsonResponse(payload, status=status)


@login_required
def settings(request):
    # Settings is now a modal included in the workspace home page.
    # Keep the old URL working by redirecting to the home page
    # where the modal lives, instead of rendering a bare fragment.
    return redirect("workspace")


@login_required
@require_POST
def chat(request):
    """
    Answer a user question using the full RAG pipeline.

    The view is a thin adapter around ``RAGService`` — all retrieval and
    generation logic lives in ``apps.RAG.retrieval.services.rag_service``.

    Request body (form data): ``question``, optional ``top_k``.
    """
    question = (request.POST.get("question") or "").strip()
    if not question:
        return JsonResponse({"success": False, "error": "No question provided."}, status=400)

    try:
        top_k_raw = request.POST.get("top_k", "").strip()
        top_k = int(top_k_raw) if top_k_raw else 5
    except ValueError:
        return JsonResponse({"success": False, "error": "top_k must be an integer."}, status=400)

    config = RAGConfig(
        top_k=max(1, min(top_k, 20)),
        user_id=request.user.id if request.user.is_authenticated else None,
    )

    try:
        result = RAGService().answer(question, config)
    except EmbeddingError as exc:
        logger.exception("Embedding failed for user %s", request.user.id)
        return JsonResponse({"success": False, "error": str(exc)}, status=500)
    except LLMConnectionError as exc:
        logger.exception("Ollama offline for user %s", request.user.id)
        return JsonResponse(
            {"success": False, "error": "LLM backend offline. Please check that Ollama is running."},
            status=503,
        )
    except LLMTimeoutError as exc:
        logger.exception("Ollama timed out for user %s", request.user.id)
        return JsonResponse(
            {"success": False, "error": "LLM backend timed out. Please try again."},
            status=504,
        )
    except RetrievalError as exc:
        logger.exception("Retrieval failed for user %s", request.user.id)
        return JsonResponse({"success": False, "error": str(exc)}, status=500)
    except Exception as exc:  # noqa: BLE001 - last-resort guard
        logger.exception("Unexpected RAG error for user %s", request.user.id)
        return JsonResponse(
            {"success": False, "error": "An unexpected error occurred while answering."},
            status=500,
        )

    return JsonResponse({"success": True, **result})
