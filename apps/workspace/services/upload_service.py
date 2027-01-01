import logging
import uuid
from pathlib import Path
from typing import Any

from apps.documents.extractor import extract, extract_pages
from apps.RAG.pipeline import process_document

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.http import HttpRequest

from apps.workspace.exceptions import UploadSaveError, UploadValidationError

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    "pdf": {".pdf"},
    "docx": {".docx"},
    "image": {".png", ".jpg", ".jpeg", ".webp"},
    "audio": {".wav", ".mp3", ".m4a", ".webm"},
}

SESSION_UPLOAD_LIMIT = 20


class UploadService:
    """Orchestrates file validation, storage, and upload metadata."""

    @staticmethod
    def _belongs_to_chat(rec: dict[str, Any], chat_id: int | None) -> bool:
        """True when a session upload record belongs to the active chat.

        Used to scope duplicate detection (and chat-owned lookups) to the active
        chat so that the same file identity in a different chat is not treated as
        a duplicate.
        """
        rec_chat = rec.get("chat_id")
        if chat_id is None:
            # No active chat context -> only legacy/no-chat records are considered,
            # never a record owned by another chat.
            return rec_chat is None
        return str(rec_chat) == str(chat_id)

    @classmethod
    def process_upload(
        cls,
        request: HttpRequest,
        uploaded_file: UploadedFile | None,
        file_type: str | None,
        chat_id: int | None = None,
    ) -> dict[str, Any]:
        normalized_type = cls.validate_upload(uploaded_file, file_type)

        uploaded_files = request.session.get("uploaded_files", [])

        # Duplicate detection is scoped to the ACTIVE CHAT. A file is a duplicate
        # only when the same file identity (name + type) already exists WITHIN THE
        # SAME chat. Re-uploading the same physical file into a different chat is
        # allowed, because each chat has an independent, isolated document context.
        for rec in uploaded_files:
            if not isinstance(rec, dict):
                continue
            if not cls._belongs_to_chat(rec, chat_id):
                continue
            if (
                rec.get("name") == uploaded_file.name
                and rec.get("type") == normalized_type
            ):
                raise UploadValidationError("This file has already been uploaded.")

        destination, stored_name = cls.save_file(uploaded_file, request.user.id)

        record = cls.build_upload_record(
            original_name=uploaded_file.name,
            file_type=normalized_type,
            relative_path=str(destination.relative_to(settings.MEDIA_ROOT)),
            stored_name=stored_name,
            chat_id=chat_id,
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
        chat_id: int | None = None,
    ) -> dict[str, Any]:
        return {
            "name": original_name,
            "type": file_type,
            "path": relative_path,
            "stored_as": stored_name,
            "chat_id": chat_id,
        }

    @staticmethod
    def store_in_session(request: HttpRequest, record: dict[str, Any]) -> None:
        session_record = {
            "name": record["name"],
            "type": record["type"],
            "path": record["path"],
            "stored_as": record["stored_as"],
            "chat_id": record.get("chat_id"),
            "status": "uploaded",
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
            "chat_id": record.get("chat_id"),
        }

    @classmethod
    def remove_file(
        cls,
        request: HttpRequest,
        stored_name: str,
        chat_id: int | None = None,
    ) -> dict[str, Any]:
        """Delete an uploaded file from disk and from session.

        The removal is scoped to the active chat: only a session record whose
        ``chat_id`` matches the active chat (and the authenticated user's own
        session) is removed, so one chat can never remove another chat's file.
        """
        uploaded_files = request.session.get("uploaded_files", [])
        record_to_remove = None
        remaining_files = []

        def _belongs_to_chat(rec: dict[str, Any]) -> bool:
            rec_chat = rec.get("chat_id")
            if chat_id is None:
                # No active chat context -> only legacy/no-chat records can be
                # removed, never a record owned by another chat.
                return rec_chat is None
            return str(rec_chat) == str(chat_id)

        for rec in uploaded_files:
            if rec.get("stored_as") == stored_name and _belongs_to_chat(rec):
                record_to_remove = rec
            else:
                remaining_files.append(rec)

        if not record_to_remove:
            return {"success": False, "error": "File not found in session."}

        # Delete file from disk (reject any path escaping MEDIA_ROOT)
        media_root = Path(settings.MEDIA_ROOT).resolve()
        file_path = (media_root / record_to_remove["path"]).resolve()
        if file_path == media_root or not file_path.is_relative_to(media_root):
            logger.warning("Blocked path traversal attempt during file removal: %r", record_to_remove["path"])
            return {"success": False, "error": "Invalid file path."}

        try:
            if file_path.exists():
                file_path.unlink()
                logger.info("Deleted file %s", file_path)
        except OSError:
            logger.exception("Failed to delete file %s", file_path)
            return {
                "success": False,
                "error": "Could not delete file from disk.",
                "disk_error": True,
            }

        # Update session
        request.session["uploaded_files"] = remaining_files
        request.session.modified = True

        return {"success": True, "filename": record_to_remove["name"]}

    @classmethod
    def process_done(cls, request: HttpRequest, chat_id: int | None = None) -> dict[str, Any]:
        """Extract text from all pending (uploaded) files of the active chat only."""
        uploaded_files = request.session.get("uploaded_files", [])

        # Filter only files with status "uploaded" (pending extraction) that
        # belong to the active chat. Files owned by other chats (or legacy
        # records without a chat) are never extracted here, guaranteeing the
        # active chat never ingests another chat's documents.
        pending_files = [
            rec for rec in uploaded_files
            if not rec.get("extracted", False)
            and chat_id is not None
            and str(rec.get("chat_id")) == str(chat_id)
        ]
        if not pending_files:
            return {"success": True, "no_pending": True, "no_new_files": True, "results": []}

        results = []
        all_success = True

        for rec in pending_files:
            file_path = Path(settings.MEDIA_ROOT) / rec["path"]
            if not file_path.exists():
                results.append({
                    "filename": rec["name"],
                    "status": "error",
                    "error": "File not found on disk.",
                })
                all_success = False
                continue

            chat_id = rec.get("chat_id")
            try:
                request.session.modified = True

                extracted = extract(file_path)
                # Page-aware extraction for PDFs (per-physical-page text) so
                # the pipeline can store page_start/page_end per chunk. Other
                # file types return None -> no page attribution.
                pages = extract_pages(file_path)

                # Image extraction returns a structured dict
                # (image_description / ocr_text / combined_text) so the pipeline
                # can keep the sources separate in metadata, while the combined
                # text still drives chunking -> embedding -> FAISS. Every other
                # file type returns a plain string.
                image_data = None
                if isinstance(extracted, dict):
                    extracted_text = extracted.get("combined_text", "")
                    image_data = extracted
                else:
                    extracted_text = extracted
            except Exception as exc:
                logger.exception("Extraction failed for %s", file_path)
                rec["extraction_error"] = True
                request.session.modified = True
                results.append({
                    "filename": rec["name"],
                    "status": "error",
                    "error": cls._safe_extraction_error(rec.get("type"), exc),
                })
                all_success = False
                continue

            try:
                indexed = process_document(
                    extracted_text,
                    file_path,
                    rec["type"],
                    user_id=request.user.id,
                    chat_id=chat_id,
                    pages=pages,
                    image_data=image_data,
                    original_name=rec.get("name"),
                )
            except Exception:
                logger.exception("Indexing failed for extracted document %s", file_path)
                rec["extraction_error"] = True
                request.session.modified = True
                results.append({
                    "filename": rec["name"],
                    "status": "error",
                    "error": "Document was extracted but could not be indexed. Please try again later.",
                })
                all_success = False
                continue

            rec["extracted"] = True
            if not indexed:
                rec["status"] = "no_text"
                request.session.modified = True
                results.append({
                    "filename": rec["name"],
                    "type": rec["type"],
                    "status": "no_text",
                    "error": "No extractable text was found; this file was not indexed.",
                    "text_preview": extracted_text[:200] if extracted_text else "",
                })
                continue

            rec["status"] = "completed"
            request.session.modified = True

            results.append({
                "filename": rec["name"],
                "type": rec["type"],
                "status": "completed",
                "text_preview": extracted_text[:200] if extracted_text else "",
            })

        return {
            "success": all_success,
            "results": results,
        }

    @staticmethod
    def _safe_extraction_error(file_type: str | None, exc: Exception) -> str:
        normalized_type = (file_type or "").lower()
        if normalized_type == "pdf":
            return "Could not read PDF. The file may be corrupt or password-protected."
        if normalized_type == "image" and type(exc).__name__ == "ImageModelUnavailableError":
            return "Image captioning model unavailable. Configure the local BLIP model directory."
        display_type = {"docx": "DOCX", "image": "image", "audio": "audio"}.get(
            normalized_type,
            "document",
        )
        return f"Could not read {display_type} file. Please verify that it is valid."

    @staticmethod
    def _upload_dir(user_id: int) -> Path:
        filepath = Path(settings.MEDIA_ROOT) / "uploads" / str(user_id)
        filepath.mkdir(parents=True, exist_ok=True) 
        return filepath
