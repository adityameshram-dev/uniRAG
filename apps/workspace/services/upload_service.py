import logging
import uuid
import zipfile
from pathlib import Path
from typing import Any

from apps.documents.extractor import extract_with_pages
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
                (rec.get("name") or "").casefold() == uploaded_file.name.casefold()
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
    def _max_upload_size_bytes() -> int:
        configured = getattr(settings, "MAX_UPLOAD_SIZE_BYTES", None)
        if configured is not None:
            return int(configured)
        max_mb = int(getattr(settings, "MAX_UPLOAD_SIZE_MB", 25))
        return max_mb * 1024 * 1024

    @staticmethod
    def _format_size_limit(max_bytes: int) -> str:
        mb = max_bytes / (1024 * 1024)
        if mb >= 1:
            return f"{mb:g} MB"
        return f"{max_bytes} bytes"

    @staticmethod
    def _validate_content_signature(uploaded_file: UploadedFile, extension: str) -> None:
        position = 0
        seekable = hasattr(uploaded_file, "seek")
        if hasattr(uploaded_file, "tell"):
            try:
                position = uploaded_file.tell()
            except Exception:
                position = 0

        try:
            if seekable:
                uploaded_file.seek(0)
            header = uploaded_file.read(1024) or b""

            if extension == ".pdf":
                if b"%PDF-" not in header:
                    raise UploadValidationError(
                        "Invalid PDF file content. The file signature does not match a PDF document."
                    )
                return

            if extension == ".docx":
                if not header.startswith(b"PK\x03\x04"):
                    raise UploadValidationError(
                        "Invalid DOCX file content. The file is not a valid DOCX archive."
                    )
                if seekable:
                    uploaded_file.seek(0)
                try:
                    with zipfile.ZipFile(uploaded_file) as archive:
                        names = set(archive.namelist())
                except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError):
                    raise UploadValidationError(
                        "Invalid DOCX file content. The file is corrupt or not a valid DOCX archive."
                    ) from None
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    raise UploadValidationError(
                        "Invalid DOCX file content. Required DOCX structure is missing."
                    )
                return

            if extension == ".png":
                if not header.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise UploadValidationError("Invalid PNG image content.")
                return

            if extension in {".jpg", ".jpeg"}:
                if not header.startswith(b"\xff\xd8\xff"):
                    raise UploadValidationError("Invalid JPEG image content.")
                return

            if extension == ".webp":
                if not (len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"):
                    raise UploadValidationError("Invalid WebP image content.")
                return

            if extension == ".wav":
                if not (len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE"):
                    raise UploadValidationError("Invalid WAV audio content.")
                return

            if extension == ".mp3":
                is_id3 = header.startswith(b"ID3")
                is_mpeg = len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0
                if not (is_id3 or is_mpeg):
                    raise UploadValidationError("Invalid MP3 audio content.")
                return

            if extension == ".m4a":
                if not (len(header) >= 8 and header[4:8] == b"ftyp"):
                    raise UploadValidationError("Invalid M4A audio content.")
                return

            if extension == ".webm":
                if not header.startswith(b"\x1a\x45\xdf\xa3"):
                    raise UploadValidationError("Invalid WebM audio content.")
                return
        finally:
            if seekable:
                try:
                    uploaded_file.seek(position)
                except Exception:
                    pass

    @classmethod
    def validate_upload(
        cls,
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

        max_bytes = cls._max_upload_size_bytes()
        reported_size = getattr(uploaded_file, "size", None)
        if reported_size is not None:
            if reported_size <= 0:
                raise UploadValidationError("Uploaded file is empty.")
            if reported_size > max_bytes:
                raise UploadValidationError(
                    f"File exceeds maximum upload size of {cls._format_size_limit(max_bytes)}.",
                    status=413,
                )

        cls._validate_content_signature(uploaded_file, extension)
        return normalized_type

    @classmethod
    def validate_profile_image(cls, uploaded_file: UploadedFile | None) -> None:
        """Validate profile photo uploads against image extensions, size, and magic bytes."""
        if not uploaded_file:
            raise UploadValidationError("No image file provided.")

        extension = Path(uploaded_file.name).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS["image"]:
            raise UploadValidationError(
                f"Profile image extension {extension or '(none)'} is not allowed. "
                "Supported formats: PNG, JPG, JPEG, WebP."
            )

        configured_max = getattr(settings, "MAX_PROFILE_IMAGE_SIZE_BYTES", None)
        if configured_max is not None:
            max_bytes = int(configured_max)
        else:
            max_mb = int(getattr(settings, "MAX_PROFILE_IMAGE_SIZE_MB", 5))
            max_bytes = max_mb * 1024 * 1024

        reported_size = getattr(uploaded_file, "size", None)
        if reported_size is not None:
            if reported_size <= 0:
                raise UploadValidationError("Uploaded image file is empty.")
            if reported_size > max_bytes:
                raise UploadValidationError(
                    f"Profile image exceeds maximum size of {cls._format_size_limit(max_bytes)}.",
                    status=413,
                )

        cls._validate_content_signature(uploaded_file, extension)

    @classmethod
    def save_file(cls, uploaded_file: UploadedFile, user_id: int) -> tuple[Path, str]:
        extension = Path(uploaded_file.name).suffix.lower()
        safe_name = Path(uploaded_file.name).stem.replace(" ", "_")
        stored_name = f"{safe_name}_{uuid.uuid4().hex[:8]}{extension}"
        destination = cls._upload_dir(user_id) / stored_name
        max_bytes = cls._max_upload_size_bytes()
        bytes_written = 0

        try:
            with destination.open("wb") as handle:
                for chunk in uploaded_file.chunks():
                    bytes_written += len(chunk)
                    if bytes_written > max_bytes:
                        raise UploadValidationError(
                            f"File exceeds maximum upload size of {cls._format_size_limit(max_bytes)}.",
                            status=413,
                        )
                    handle.write(chunk)
            if bytes_written == 0:
                raise UploadValidationError("Uploaded file is empty.")
        except UploadValidationError:
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not remove partial upload %s", destination)
            raise
        except OSError:
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not remove partial upload %s", destination)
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

                # Single-pass extraction: for PDFs this opens and parses the file
                # once, returning both combined text and per-physical-page text
                # for page_start/page_end metadata. Non-PDF types return pages=None.
                extracted, pages = extract_with_pages(file_path)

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
            from apps.documents.extractors.pdf_extractor import PDFExtractionError

            if isinstance(exc, PDFExtractionError):
                return str(exc)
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
