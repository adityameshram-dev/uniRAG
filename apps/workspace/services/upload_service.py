import logging
import uuid
from pathlib import Path
from typing import Any

from apps.documents.extractor import extract
from apps.RAG.pipeline import process_document

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.http import HttpRequest

from apps.workspace.exceptions import UploadSaveError, UploadValidationError

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    "pdf": {".pdf"},
    "docx": {".doc", ".docx"},
    "image": {".png", ".jpg", ".jpeg", ".webp"},
    "audio": {".wav", ".mp3", ".m4a", ".webm"},
}

SESSION_UPLOAD_LIMIT = 20


class UploadService:
    """Orchestrates file validation, storage, and upload metadata."""

    @classmethod
    def process_upload(
        cls,
        request: HttpRequest,
        uploaded_file: UploadedFile | None,
        file_type: str | None,
    ) -> dict[str, Any]:
        normalized_type = cls.validate_upload(uploaded_file, file_type)
        destination, stored_name = cls.save_file(uploaded_file, request.user.id)
        try:
            extracted_text  = extract(destination)
            process_document(
            text=extracted_text,
            file_path=destination,
            file_type=normalized_type,
            )
        except Exception:
            logger.exception("Document processing failed.")
            raise

        record = cls.build_upload_record(
            original_name=uploaded_file.name,
            file_type=normalized_type,
            relative_path=str(destination.relative_to(settings.MEDIA_ROOT)),
            stored_name=stored_name,
        )
        cls.store_in_session(request, record)
        return cls.build_response(record)

    @staticmethod
    def validate_upload(
        uploaded_file: UploadedFile | None,
        file_type: str | None,
    ) -> str:
        if not uploaded_file:
            raise UploadValidationError("No file provided.")

        normalized_type = (file_type or "").strip().lower()
        if normalized_type not in ALLOWED_EXTENSIONS:
            raise UploadValidationError("Invalid file type.")

        extension = Path(uploaded_file.name).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS[normalized_type]:
            raise UploadValidationError(
                f"File extension {extension} is not allowed for {normalized_type}."
            )

        return normalized_type

    @staticmethod
    def save_file(uploaded_file: UploadedFile, user_id: int) -> tuple[Path, str]:
        extension = Path(uploaded_file.name).suffix.lower()
        safe_name = Path(uploaded_file.name).stem.replace(" ", "_")
        stored_name = f"{safe_name}_{uuid.uuid4().hex[:8]}{extension}"
        destination = UploadService._upload_dir(user_id) / stored_name

        try:
            with destination.open("wb") as handle:
                for chunk in uploaded_file.chunks():
                    handle.write(chunk)
        except OSError:
            logger.exception("Failed to save upload for user %s", user_id)
            raise UploadSaveError() from None

        return destination, stored_name

    @staticmethod
    def build_upload_record(
        original_name: str,
        file_type: str,
        relative_path: str,
        stored_name: str,
    ) -> dict[str, Any]:
        return {
            "name": original_name,
            "type": file_type,
            "path": relative_path,
            "stored_as": stored_name,
        }

    @staticmethod
    def store_in_session(request: HttpRequest, record: dict[str, Any]) -> None:
        session_record = {
            "name": record["name"],
            "type": record["type"],
            "path": record["path"],
        }
        uploaded_files = request.session.get("uploaded_files", [])
        uploaded_files.insert(0, session_record)
        request.session["uploaded_files"] = uploaded_files[:SESSION_UPLOAD_LIMIT]
        request.session.modified = True

    @staticmethod
    def build_response(record: dict[str, Any]) -> dict[str, Any]:
        return {
            "success": True,
            "filename": record["name"],
            "type": record["type"],
            "stored_as": record["stored_as"],
        }

    @staticmethod
    def _upload_dir(user_id: int) -> Path:
        filepath = Path(settings.MEDIA_ROOT) / "uploads" / str(user_id)
        filepath.mkdir(parents=True, exist_ok=True) 
        return filepath
