from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Iterable

import faiss
import numpy as np
from django.conf import settings as django_settings
from django.db import transaction

from apps.RAG.memory.long_term import get_long_term_memory
from apps.RAG.memory.short_term import get_short_term_memory
from apps.RAG.retrieval.loader import IndexLoader
from apps.RAG.vectorstore.locking import fsync_path, vectorstore_lock
from apps.RAG.vectorstore.paths import get_vectorstore_path
from apps.workspace.models import Chat
from apps.workspace.services.upload_service import UploadService

logger = logging.getLogger(__name__)


class CleanupError(Exception):
    """Raised when persistent cleanup across FAISS, disk, or DB cannot complete."""


class CleanupService:
    """Single orchestration layer for deleting documents, chats, history, and user data."""

    @staticmethod
    def _matches_scope(
        record: Any,
        user_id: int | str,
        chat_id: int | str | None = None,
        stored_name: str | None = None,
    ) -> bool:
        if not isinstance(record, dict):
            return False
        if str(record.get("user_id")) != str(user_id):
            return False
        if chat_id is not None and str(record.get("chat_id")) != str(chat_id):
            return False
        if stored_name is not None and str(record.get("filename")) != str(stored_name):
            return False
        return True

    @classmethod
    def _collect_scoped_filenames(
        cls,
        user_id: int | str,
        chat_id: int | str | None = None,
        stored_name: str | None = None,
    ) -> list[str]:
        """Collect distinct safe basenames matching scope from FAISS metadata."""
        store_path = get_vectorstore_path()
        metadata_path = store_path / "metadata.json"
        if not metadata_path.exists():
            return []

        with vectorstore_lock(store_path):
            if not metadata_path.exists():
                return []
            try:
                with open(metadata_path, "r", encoding="utf-8") as handle:
                    all_metadata = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                logger.exception("Failed to read FAISS metadata while collecting scoped filenames.")
                raise CleanupError("Could not read vector metadata for cleanup.") from exc

        if not isinstance(all_metadata, dict):
            raise CleanupError("Vector metadata is invalid; cleanup aborted.")

        seen: set[str] = set()
        filenames: list[str] = []
        for record in all_metadata.values():
            if not cls._matches_scope(record, user_id, chat_id=chat_id, stored_name=stored_name):
                continue
            raw_name = record.get("filename")
            if not isinstance(raw_name, str) or not raw_name:
                continue
            if Path(raw_name).name != raw_name:
                logger.warning("Skipping unsafe filename in metadata during cleanup: %r", raw_name)
                continue
            if raw_name not in seen:
                seen.add(raw_name)
                filenames.append(raw_name)
        return filenames

    @classmethod
    def purge_vectors(
        cls,
        user_id: int | str,
        chat_id: int | str | None = None,
        stored_name: str | None = None,
    ) -> int:
        """Remove matching vectors and metadata from the shared FAISS store.

        Rebuilds the index keeping non-matching vectors with **contiguous**
        zero-based vector IDs so FAISS indices and ``metadata.json`` keys stay
        synchronized for subsequent retrieval and indexing.

        Raises :class:`CleanupError` if the existing store is corrupt or cannot
        be safely updated.
        """
        store_path = get_vectorstore_path()
        index_path = store_path / "index.faiss"
        metadata_path = store_path / "metadata.json"

        with vectorstore_lock(store_path):
            if not index_path.exists() and not metadata_path.exists():
                return 0

            index = None
            if index_path.exists():
                try:
                    index = faiss.read_index(str(index_path))
                except Exception as exc:
                    logger.exception("Failed to read FAISS index during cleanup.")
                    raise CleanupError("Could not read vector index for cleanup.") from exc

            if not metadata_path.exists():
                if index is not None and index.ntotal > 0:
                    logger.error(
                        "Vector metadata missing for non-empty FAISS index (ntotal=%s).",
                        index.ntotal,
                    )
                    raise CleanupError(
                        "Vector metadata is missing for a non-empty index; cleanup aborted."
                    )
                return 0

            try:
                with open(metadata_path, "r", encoding="utf-8") as handle:
                    all_metadata = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                logger.exception("Failed to read FAISS metadata during cleanup.")
                raise CleanupError("Could not read vector metadata for cleanup.") from exc

            if not isinstance(all_metadata, dict):
                logger.error("FAISS metadata root is not a dict during cleanup.")
                raise CleanupError("Vector metadata is invalid; cleanup aborted.")

            if index is None:
                if all_metadata:
                    logger.error(
                        "FAISS index file missing while metadata has %s records.",
                        len(all_metadata),
                    )
                    raise CleanupError("Vector index file is missing; cleanup aborted.")
                return 0

            total = index.ntotal
            if total == 0 and not all_metadata:
                return 0

            if len(all_metadata) != total:
                logger.error(
                    "FAISS/metadata count mismatch during cleanup (ntotal=%s, metadata=%s).",
                    total,
                    len(all_metadata),
                )
                raise CleanupError("Vector index and metadata are out of sync; cleanup aborted.")

            parsed_records: list[tuple[int, Any]] = []
            for raw_id, record in all_metadata.items():
                try:
                    vector_id = int(raw_id)
                except (TypeError, ValueError) as exc:
                    raise CleanupError("Vector metadata contains an invalid vector id.") from exc
                if vector_id < 0 or vector_id >= total:
                    raise CleanupError("Vector metadata contains an out-of-range vector id.")
                parsed_records.append((vector_id, record))

            parsed_records.sort(key=lambda item: item[0])

            keep_ids: list[int] = []
            keep_metadata: dict[str, Any] = {}
            for vector_id, record in parsed_records:
                if cls._matches_scope(record, user_id, chat_id=chat_id, stored_name=stored_name):
                    continue
                new_id = len(keep_ids)
                keep_ids.append(vector_id)
                keep_metadata[str(new_id)] = record

            removed = total - len(keep_ids)
            if removed <= 0:
                return 0

            try:
                all_vectors = index.reconstruct_n(0, total)
                new_index = faiss.IndexFlatL2(index.d)
                if keep_ids:
                    keep_vectors = np.asarray(
                        [all_vectors[i] for i in keep_ids],
                        dtype="float32",
                    )
                    new_index.add(keep_vectors)

                store_path.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=store_path) as tmp_dir:
                    tmp_path = Path(tmp_dir)
                    temp_index = tmp_path / "index.faiss"
                    temp_metadata = tmp_path / "metadata.json"
                    backup_index = tmp_path / "index.faiss.bak"

                    faiss.write_index(new_index, str(temp_index))
                    fsync_path(temp_index)

                    with open(temp_metadata, "w", encoding="utf-8") as handle:
                        json.dump(keep_metadata, handle, indent=4, ensure_ascii=False)
                        handle.flush()
                        os.fsync(handle.fileno())

                    shutil.copy2(index_path, backup_index)
                    fsync_path(backup_index)

                    os.replace(temp_index, index_path)
                    try:
                        os.replace(temp_metadata, metadata_path)
                    except OSError:
                        try:
                            os.replace(backup_index, index_path)
                        except OSError as rollback_exc:
                            logger.critical(
                                "CRITICAL: Failed to roll back index.faiss after metadata replace failure: %s",
                                rollback_exc,
                            )
                        raise
            except CleanupError:
                raise
            except Exception as exc:
                logger.exception("Failed to atomically rebuild FAISS index during cleanup.")
                raise CleanupError("Could not update vector index during cleanup.") from exc

        try:
            if IndexLoader._instance is not None:
                IndexLoader._instance.reload()
        except Exception as exc:  # noqa: BLE001 - cache refresh is post-commit
            logger.warning(
                "Could not invalidate IndexLoader cache after cleanup (%s). %s",
                type(exc).__name__,
                exc,
            )

        logger.info(
            "Purged %s vectors (user=%s, chat=%s, stored_name=%s).",
            removed,
            user_id,
            chat_id,
            stored_name,
        )
        return removed

    @staticmethod
    def _safe_unlink_media_path(relative_path: str | None) -> None:
        if not relative_path:
            return
        media_root = Path(django_settings.MEDIA_ROOT).resolve()
        target = (media_root / relative_path).resolve()
        if target == media_root or not target.is_relative_to(media_root):
            logger.warning("Skipping media cleanup outside MEDIA_ROOT: %r", relative_path)
            return
        try:
            if target.exists() and target.is_file():
                target.unlink()
        except OSError as exc:
            logger.exception("Failed to delete uploaded file during cleanup.")
            raise CleanupError("Could not remove uploaded files from disk.") from exc

    @staticmethod
    def _remove_user_upload_dir(user_id: int | str) -> None:
        media_root = Path(django_settings.MEDIA_ROOT).resolve()
        user_upload_dir = (media_root / "uploads" / str(user_id)).resolve()
        if user_upload_dir == media_root or not user_upload_dir.is_relative_to(media_root):
            return
        if not user_upload_dir.exists():
            return
        try:
            shutil.rmtree(user_upload_dir)
        except OSError as exc:
            logger.exception("Failed to remove user upload directory for user %s.", user_id)
            raise CleanupError("Could not remove uploaded files from disk.") from exc

    @staticmethod
    def _clear_memories(
        user_id: int | str,
        chat_id: int | str | None = None,
        chat_ids: Iterable[int | str] | None = None,
    ) -> None:
        long_term = get_long_term_memory()
        short_term = get_short_term_memory()

        try:
            if chat_id is not None:
                long_term.clear_chat_memories(user_id, chat_id, raise_on_error=True)
                short_term.clear(chat_id)
            else:
                long_term.clear_user_memories(user_id, raise_on_error=True)
                for cid in chat_ids or ():
                    short_term.clear(cid)
        except OSError as exc:
            logger.exception("Failed to clear long-term memories for user %s.", user_id)
            raise CleanupError("Could not clear saved memory data.") from exc

    @classmethod
    def _remove_chat_session_files(cls, request, chat_id: int | str) -> None:
        uploaded_files = request.session.get("uploaded_files", [])
        if not isinstance(uploaded_files, list):
            return
        chat_str = str(chat_id)
        remaining = []
        for rec in uploaded_files:
            if isinstance(rec, dict) and str(rec.get("chat_id")) == chat_str:
                cls._safe_unlink_media_path(rec.get("path"))
            else:
                remaining.append(rec)
        request.session["uploaded_files"] = remaining
        request.session.modified = True

    @classmethod
    def delete_document(cls, request, user_id: int | str, chat_id: int | str, stored_name: str) -> dict[str, Any]:
        """Purge a document's vectors first, then delete the disk file and session entry.

        Supports documents tracked in either the active session or persistent
        FAISS metadata (e.g., files uploaded in an earlier browser session).
        """
        uploaded_files = request.session.get("uploaded_files", [])
        chat_str = str(chat_id)
        has_session_record = any(
            isinstance(rec, dict)
            and rec.get("stored_as") == stored_name
            and str(rec.get("chat_id")) == chat_str
            for rec in uploaded_files
        )
        metadata_filenames = (
            []
            if has_session_record
            else cls._collect_scoped_filenames(user_id, chat_id=chat_id, stored_name=stored_name)
        )
        if not has_session_record and not metadata_filenames:
            return {"success": False, "error": "File not found in session."}

        cls.purge_vectors(user_id, chat_id=chat_id, stored_name=stored_name)
        if has_session_record:
            return UploadService.remove_file(request, stored_name, chat_id=chat_id)

        for filename in metadata_filenames:
            cls._safe_unlink_media_path(str(Path("uploads") / str(user_id) / filename))
        return {"success": True, "filename": stored_name}

    @classmethod
    def delete_chat(cls, request, user, chat_obj: Chat) -> None:
        """Purge a chat's vectors, files (including prior-session files), memories, and DB row."""
        chat_id = chat_obj.id
        metadata_filenames = cls._collect_scoped_filenames(user.id, chat_id=chat_id)
        # Purge vectors before modifying DB/session/disk so failures stay retryable.
        cls.purge_vectors(user.id, chat_id=chat_id)
        cls._remove_chat_session_files(request, chat_id)
        for filename in metadata_filenames:
            cls._safe_unlink_media_path(str(Path("uploads") / str(user.id) / filename))
        cls._clear_memories(user.id, chat_id=chat_id)
        with transaction.atomic():
            chat_obj.delete()

    @classmethod
    def clear_history(cls, request, user) -> bool:
        """Clear all owned chats, messages, uploaded files, session history, vectors, and memories."""
        chat_ids = list(Chat.objects.filter(user=user).values_list("id", flat=True))
        had_history = (
            bool(request.session.get("uni_activity"))
            or bool(chat_ids)
            or bool(request.session.get("uploaded_files"))
        )

        # Purge vectors first so a failure aborts without leaving orphaned vectors.
        cls.purge_vectors(user.id)

        uploaded_files = request.session.get("uploaded_files", [])
        if isinstance(uploaded_files, list):
            for rec in uploaded_files:
                if isinstance(rec, dict):
                    cls._safe_unlink_media_path(rec.get("path"))
        cls._remove_user_upload_dir(user.id)
        cls._clear_memories(user.id, chat_ids=chat_ids)

        with transaction.atomic():
            Chat.objects.filter(user=user).delete()

        request.session["uploaded_files"] = []
        request.session["uni_activity"] = []
        request.session.modified = True
        return had_history

    @classmethod
    def clear_user_data(
        cls,
        request,
        user,
        *,
        delete_chats: bool = True,
        delete_profile_image: bool = False,
        default_privacy: dict[str, Any] | None = None,
        default_settings: dict[str, Any] | None = None,
    ) -> None:
        """Purge all user-owned vectors, files, memories, optional DB chats/avatar, and session data."""
        chat_ids = list(Chat.objects.filter(user=user).values_list("id", flat=True))

        # Purge vectors first so failures leave the account/data recoverable for retry.
        cls.purge_vectors(user.id)

        uploaded_files = request.session.get("uploaded_files", [])
        if isinstance(uploaded_files, list):
            for rec in uploaded_files:
                if isinstance(rec, dict):
                    cls._safe_unlink_media_path(rec.get("path"))
        cls._remove_user_upload_dir(user.id)

        if delete_profile_image and hasattr(user, "profile"):
            profile = user.profile
            if profile.profile_image and profile.profile_image.name:
                try:
                    profile.profile_image.delete(save=False)
                except OSError as exc:
                    logger.exception("Failed to remove profile image for user %s.", user.id)
                    raise CleanupError("Could not remove profile image from disk.") from exc

        cls._clear_memories(user.id, chat_ids=chat_ids)

        if delete_chats:
            with transaction.atomic():
                Chat.objects.filter(user=user).delete()

        request.session["uploaded_files"] = []
        request.session["uni_activity"] = []
        if default_privacy is not None:
            request.session["uni_privacy"] = dict(default_privacy)
        if default_settings is not None:
            request.session["uni_settings"] = dict(default_settings)
        request.session.modified = True
