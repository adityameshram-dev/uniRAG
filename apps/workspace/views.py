from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from apps.workspace.exceptions import UploadSaveError, UploadValidationError
from apps.workspace.services.upload_service import UploadService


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
