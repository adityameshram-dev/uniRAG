import logging
from datetime import datetime
from pathlib import Path
import os
import json

from django.conf import settings as django_settings
from django.contrib.auth import get_user_model, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password
from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.views.decorators.http import require_GET, require_POST

from apps.workspace.exceptions import UploadSaveError, UploadValidationError
from apps.workspace.services.upload_service import UploadService
from apps.RAG.retrieval.rag_service import (
    RAGService,
    RAGConfig,
    NO_RESULT_MESSAGE,
)
from apps.workspace.models import Chat, ChatMessage
from apps.RAG.retrieval.exceptions import (
    RetrievalError,
    EmbeddingError,
    EmptyIndexError,
    LLMConnectionError,
    LLMTimeoutError,
)
from apps.RAG.vectorstore.paths import get_vectorstore_path

logger = logging.getLogger(__name__)

User = get_user_model()

# ------------------------------------------------------------------
# Fragment pages used by the dynamic profile popup
# ------------------------------------------------------------------
FRAGMENT_PAGES = {
    "myprofile": "workspace/myprofile.html",
    "editprofile": "workspace/editprofile.html",
    "settings": "workspace/settings.html",
    "history": "workspace/history.html",
    "dataprivacy": "workspace/dataprivacy.html",
    "help": "workspace/help.html",
    "about": "workspace/about.html",
}

DEFAULT_SETTINGS = {
    "theme": "system",
    "font_size": "medium",
    "accent_color": "blue",
}

DEFAULT_PRIVACY = {
    "analytics": True,
    "training": False,
    "thirdParty": False,
    "functionalCookies": True,
    "analyticsCookies": False,
}


# ------------------------------------------------------------------
# Activity log helper (session-backed, no extra DB tables)
# ------------------------------------------------------------------
def _log_activity(request, activity_type, title, meta=""):
    try:
        log = request.session.get("uni_activity", [])
        log.insert(
            0,
            {
                "type": activity_type,
                "title": title,
                "meta": meta,
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
        )
        request.session["uni_activity"] = log[:100]
        request.session.modified = True
    except Exception:
        # Logging must never break core upload/workflow functionality.
        pass

# ------------------------------------------------------------------
# Core dashboard pages (existing behaviour preserved)
# ------------------------------------------------------------------
@login_required
def home(request):
    # A fresh page load always starts a brand-new chat (frontend
    # ``state.currentChatId`` is ``null``), so the active-chat document scope is
    # empty. Previously the whole per-user session list was shown, which leaked
    # every chat's uploaded files into the UI. With per-chat isolation the data
    # ingestion panel starts empty; a chat's documents are restored when the
    # user opens that chat from History.
    uploaded_files = []
    profile_image_exists = False

    if hasattr(request.user, "profile"):
        image = request.user.profile.profile_image

        if image and image.name:
            try:
                profile_image_exists = image.storage.exists(image.name)
            except Exception:
                profile_image_exists = False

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
        "profile_image_exists": profile_image_exists,
    }

    return render(request, "workspace/index.html", context)


@login_required
@require_POST
def upload(request):
    chat_id = request.POST.get("chat_id")
    if chat_id:
        try:
            current_chat = Chat.objects.get(id=chat_id, user=request.user)
        except Chat.DoesNotExist:
            return JsonResponse({"success": False, "error": "Chat not found."}, status=404)
    else:
        current_chat = Chat.objects.create(
            user=request.user,
            title="New Chat",
        )

    try:
        payload = UploadService.process_upload(
            request,
            request.FILES.get("file"),
            request.POST.get("type"),
            chat_id=current_chat.id,
        )
        payload["chat_id"] = current_chat.id
        if payload.get("success"):
            _log_activity(
                request,
                "upload",
                payload.get("filename", "File"),
                "Uploaded",
            )
        return JsonResponse(payload)
    except UploadValidationError as exc:
        return JsonResponse({"success": False, "error": exc.message}, status=exc.status)
    except UploadSaveError as exc:
        return JsonResponse({"success": False, "error": exc.message}, status=500)


@login_required
@require_POST
def remove_file(request):
    """Remove an uploaded file belonging to the active chat, scoped by user+chat."""
    stored_name = request.POST.get("stored_name")
    if not stored_name:
        return JsonResponse({"success": False, "error": "No stored_name provided."}, status=400)

    chat_id = request.POST.get("chat_id")
    if not chat_id:
        return JsonResponse({"success": False, "error": "Missing active chat."}, status=400)

    # Verify the user owns the active chat before any removal.
    try:
        current_chat = Chat.objects.get(id=chat_id, user=request.user)
    except Chat.DoesNotExist:
        return JsonResponse({"success": False, "error": "Chat not found."}, status=404)

    payload = UploadService.remove_file(request, stored_name, chat_id=current_chat.id)
    if payload.get("success"):
        # Also purge this chat+document's vectors so RAG stops retrieving it.
        _purge_chat_document_vectors(request.user.id, current_chat.id, stored_name)
        _log_activity(
            request,
            "upload",
            payload.get("filename", "File"),
            "Removed",
        )
        return JsonResponse(payload)
    return JsonResponse(payload, status=404)


@login_required
@require_POST
def done(request):
    """Start extraction for the active chat's pending uploaded files only."""
    chat_id = request.POST.get("chat_id")
    if not chat_id:
        # No active chat -> there is nothing to extract. Keep the existing
        # friendly "no new files" UX instead of erroring out.
        return JsonResponse(
            {"success": True, "no_pending": True, "no_new_files": True, "results": []}
        )

    try:
        current_chat = Chat.objects.get(id=chat_id, user=request.user)
    except Chat.DoesNotExist:
        return JsonResponse({"success": False, "error": "Chat not found."}, status=404)

    payload = UploadService.process_done(request, chat_id=current_chat.id)
    status = 200 if payload["success"] else 400
    if payload.get("success"):
        for result in payload.get("results", []):
            if result.get("status") == "completed":
                _log_activity(
                    request,
                    "extraction",
                    result.get("filename", "File"),
                    "Completed",
                )
    return JsonResponse(payload, status=status)


@login_required
def about(request):
    return render(request, "workspace/about.html")


@login_required
def myprofile(request):
    user = request.user

    profile_image_exists = False

    if hasattr(user, "profile"):
        image = user.profile.profile_image

        if image and image.name:
            try:
                profile_image_exists = image.storage.exists(image.name)
            except Exception:
                profile_image_exists = False

    profile_data = {
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
    }

    return render(
        request,
        "workspace/myprofile.html",
        {
            "profile": profile_data,
            "profile_image_exists": profile_image_exists,
        }
    )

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
    Answer a user question using the full RAG pipeline
    and save the conversation in the database.
    """

    question = (request.POST.get("question") or "").strip()

    if not question:
        return JsonResponse(
            {"success": False, "error": "No question provided."},
            status=400,
        )

    analysis_mode_raw = (request.POST.get("analysis_mode") or "off").strip().casefold()
    if analysis_mode_raw not in {"on", "off", "true", "false", "1", "0", "yes", "no"}:
        return JsonResponse(
            {"success": False, "error": "analysis_mode must be on or off."},
            status=400,
        )
    analysis_mode = analysis_mode_raw in {"on", "true", "1", "yes"}

    chat_id = request.POST.get("chat_id")

    if chat_id:
        try:
            current_chat = Chat.objects.get(
                id=chat_id,
                user=request.user,
            )
            if current_chat.title.strip().lower() == "new chat":
                current_chat.refresh_title_from_first_user_message()
        except Chat.DoesNotExist:
            return JsonResponse(
                {"success": False, "error": "Chat not found."},
                status=404,
            )
    else:
        current_chat = Chat.objects.create(
            user=request.user,
            title=Chat.generate_title_from_message(question),
        )
        
    try:
        top_k_raw = request.POST.get("top_k", "").strip()
        top_k = int(top_k_raw) if top_k_raw else 5
    except ValueError:
        return JsonResponse(
            {"success": False, "error": "top_k must be an integer."},
            status=400,
        )

    config = RAGConfig(
        top_k=max(1, min(top_k, 20)),
        user_id=request.user.id if request.user.is_authenticated else None,
        chat_id=current_chat.id if current_chat is not None else None,
        analysis_mode=analysis_mode,
    )

    try:
        result = RAGService().answer(question, config)

    except EmptyIndexError as exc:
        # No vectors/documents exist for this chat (e.g. the user asked about a
        # document that belongs to a different chat). This is a normal "no
        # related content" situation, NOT something to expose to the user. Log
        # the internal detail for developers, but return a clean no-result
        # answer with no sources and no chat/vector/FAISS internals.
        logger.warning(
            "No retrievable content for user %s, chat %s: %s",
            request.user.id,
            current_chat.id if current_chat is not None else None,
            exc,
        )
        result = {
            "answer": NO_RESULT_MESSAGE,
            "sources": [],
            "document_sources": [],
            "retrieved_chunks": [],
        }

    except EmbeddingError as exc:
        logger.exception("Embedding failed for user %s", request.user.id)
        return JsonResponse(
            {"success": False, "error": NO_RESULT_MESSAGE},
            status=500,
        )

    except LLMConnectionError as exc:
        logger.exception("Ollama offline for user %s", request.user.id)
        return JsonResponse(
            {
                "success": False,
                "error": "LLM backend offline. Please check that Ollama is running.",
            },
            status=503,
        )

    except LLMTimeoutError as exc:
        logger.exception("Ollama timed out for user %s", request.user.id)
        return JsonResponse(
            {
                "success": False,
                "error": "LLM backend timed out. Please try again.",
            },
            status=504,
        )

    except RetrievalError as exc:
        # Never surface the raw internal message (it can contain chat ids,
        # vector ids, FAISS/index details, etc.). Log it for developers and
        # return a sanitized generic no-result message.
        logger.exception("Retrieval failed for user %s", request.user.id)
        return JsonResponse(
            {"success": False, "error": NO_RESULT_MESSAGE},
            status=500,
        )

    except Exception as exc:
        logger.exception(
            "Unexpected RAG error for user %s",
            request.user.id,
        )
        return JsonResponse(
            {
                "success": False,
                "error": "An unexpected error occurred while answering.",
            },
            status=500,
        )

    # ------------------------------------------------------------
    # Save conversation in database
    # ------------------------------------------------------------

    # ------------------------------------------------------------
    # Save conversation in database
    # ------------------------------------------------------------

    answer = result.get("answer", "")
    user_message_id = None
    assistant_message_id = None

    try:
        # Save user's question
        user_message = ChatMessage.objects.create(
            chat=current_chat,
            role="user",
            content=question,
        )
        user_message_id = user_message.id

        if current_chat.title.strip().lower() == "new chat":
            current_chat.refresh_title_from_first_user_message()

        # Save AI's answer
        assistant_message = ChatMessage.objects.create(
            chat=current_chat,
            role="assistant",
            content=answer,
        )
        assistant_message_id = assistant_message.id

    except Exception:
        logger.exception(
            "Failed to save chat history for user %s",
            request.user.id,
        )

        # Do not break the actual chat response if history saving fails.

    response_payload = {
        "success": True,
        "chat_id": current_chat.id,
        **result,
    }
    if user_message_id is not None:
        response_payload["user_message_id"] = user_message_id
    if assistant_message_id is not None:
        response_payload["assistant_message_id"] = assistant_message_id

    return JsonResponse(response_payload)


# ------------------------------------------------------------------
# Dynamic profile popup fragment endpoint
@login_required
def profile_page(request, page_name):

    template = FRAGMENT_PAGES.get(page_name)

    if not template:
        return JsonResponse(
            {
                "success": False,
                "error": "Unknown page."
            },
            status=404
        )

    profile_image_exists = False

    if hasattr(request.user, "profile"):
       image = request.user.profile.profile_image

       if image and image.name:
         try:
            profile_image_exists = image.storage.exists(image.name)
         except Exception:
            profile_image_exists = False

    return render(
        request,
        template,
        {
            "profile_image_exists": profile_image_exists
        }
    )
# ------------------------------------------------------------------
# My Profile + Edit Profile
# ------------------------------------------------------------------
@login_required
@require_GET
def profile_data(request):
    user = request.user
    return JsonResponse(
        {
            "success": True,
            "profile": {
                "id": user.id,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "full_name": user.get_full_name(),
                "username": user.username,
                "email": user.email,
           
                "date_joined": user.date_joined.isoformat(),
            },
        }
    )


@login_required
@require_POST
def update_profile(request):
    user = request.user
    first_name = (request.POST.get("first_name") or "").strip()
    last_name = (request.POST.get("last_name") or "").strip()
    username = (request.POST.get("username") or "").strip()
    email = (request.POST.get("email") or "").strip()
    profile_image = request.FILES.get("profile_image")
    remove_photo = request.POST.get("remove_photo") in ("1", "true", "yes", "on")

    errors = []

    if not username:
        errors.append("Username is required.")
    if not email:
        errors.append("Email is required.")
    else:
        try:
            EmailValidator()(email)
        except ValidationError:
            errors.append("Please enter a valid email address.")

    if User.objects.filter(username=username).exclude(pk=user.pk).exists():
        errors.append("This username is already taken.")
    if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
        errors.append("An account with this email already exists.")

    if errors:
        return JsonResponse({"success": False, "errors": errors}, status=400)

    # Update core user fields
    user.first_name = first_name
    user.last_name = last_name
    user.username = username
    user.email = email
    user.save()

    from apps.accounts.models import UserProfile

    profile, _ = UserProfile.objects.get_or_create(user=user)

    photo_removed = False

    # Explicit user action to remove the existing photo
    if remove_photo and profile.profile_image:
        profile.profile_image.delete(save=False)
        profile.profile_image = None
        profile.save(update_fields=["profile_image"])
        photo_removed = True

    # Save a newly uploaded photo
    if profile_image:
        profile.profile_image = profile_image
        profile.save(update_fields=["profile_image"])
        profile.refresh_from_db()

    _log_activity(request, "search", "Profile", "Updated profile")

    current_image = None
    if not photo_removed and profile.profile_image and profile.profile_image.name:
        current_image = profile.profile_image.url

    return JsonResponse(
        {
            "success": True,
            "message": "Profile updated successfully.",
            "profile": {
                "first_name": user.first_name,
                "last_name": user.last_name,
                "full_name": user.get_full_name(),
                "username": user.username,
                "email": user.email,
                "profile_image": current_image,
                "photo_removed": photo_removed,
                "date_joined": user.date_joined.strftime("%d %b %Y"),
                "last_login": (
                    user.last_login.strftime("%d %b %Y")
                    if user.last_login
                    else "-"
                ),
            },
        }
    )


@login_required
@require_POST
def change_password(request):
    user = request.user
    current_password = request.POST.get("current_password") or ""
    new_password = request.POST.get("new_password") or ""
    confirm_password = request.POST.get("confirm_password") or ""

    if not check_password(current_password, user.password):
        return JsonResponse(
            {"success": False, "error": "Current password is incorrect."}, status=400
        )
    if not new_password:
        return JsonResponse({"success": False, "error": "New password is required."}, status=400)
    if len(new_password) < 8:
        return JsonResponse(
            {"success": False, "error": "New password must be at least 8 characters."},
            status=400,
        )
    if new_password != confirm_password:
        return JsonResponse(
            {"success": False, "error": "New passwords do not match."}, status=400
        )

    user.set_password(new_password)
    user.save(update_fields=["password"])
    update_session_auth_hash(request, user)

    _log_activity(request, "search", "Profile", "Changed password")

    return JsonResponse({"success": True})


def _clear_user_files(request):
    uploaded_files = request.session.get("uploaded_files", [])
    for rec in uploaded_files:
        file_path = Path(django_settings.MEDIA_ROOT) / rec.get("path", "")
        try:
            if file_path.exists():
                file_path.unlink()
        except OSError:
            pass
    request.session["uploaded_files"] = []
    request.session["uni_activity"] = []
    request.session["uni_privacy"] = DEFAULT_PRIVACY
    request.session["uni_settings"] = DEFAULT_SETTINGS
    request.session.modified = True


@login_required
@require_POST
def delete_account(request):
    user = request.user
    _clear_user_files(request)
    logout(request)
    user.delete()
    return JsonResponse({"success": True})


# ------------------------------------------------------------------
# Settings
# ------------------------------------------------------------------
@login_required
@require_GET
def get_user_settings(request):
    settings_value = request.session.get("uni_settings", DEFAULT_SETTINGS)
    return JsonResponse({"success": True, "settings": settings_value})


@login_required
@require_POST
def save_user_settings(request):
    theme = request.POST.get("theme")
    font_size = request.POST.get("font_size")
    accent_color = request.POST.get("accent_color")

    if not theme or not font_size or not accent_color:
        return JsonResponse({"success": False, "error": "Missing settings."}, status=400)

    settings_value = {
        "theme": theme,
        "font_size": font_size,
        "accent_color": accent_color,
    }
    request.session["uni_settings"] = settings_value
    request.session.modified = True

    _log_activity(request, "search", "Settings", "Updated settings")

    return JsonResponse({"success": True, "settings": settings_value})


# ------------------------------------------------------------------
# History
# ------------------------------------------------------------------
VALID_ACTIVITY_TYPES = {"search", "upload", "extraction", "chat"}

@login_required
@require_GET
def get_history(request):
    raw_history = request.session.get("uni_activity", [])

    history = []

    if isinstance(raw_history, list):
        for entry in raw_history:
            if not isinstance(entry, dict):
                continue

            activity_type = entry.get("type")

            if activity_type not in VALID_ACTIVITY_TYPES:
                activity_type = "search"

            history.append(
                {
                    "type": activity_type,
                    "title": str(entry.get("title") or "Activity"),
                    "meta": str(entry.get("meta") or ""),
                    "time": str(entry.get("time") or ""),
                }
            )

    # ------------------------------------------------------------
    # Chat history from database
    # ------------------------------------------------------------

    chats = Chat.objects.filter(user=request.user).order_by("-updated_at")

    for chat_obj in chats:
        if chat_obj.title.strip().lower() == "new chat":
            chat_obj.refresh_title_from_first_user_message()

        history.append(
            {
                "type": "chat",
                "title": chat_obj.title,
                "meta": "Chat",
                "time": chat_obj.updated_at.strftime("%Y-%m-%d %H:%M:%S"),
                "chat_id": chat_obj.id,
            }
        )

    # Newest first
    history.sort(key=lambda item: item.get("time", ""), reverse=True)

    # Keep last 100 entries
    history = history[:100]

    return JsonResponse({"success": True, "history": history})


def _purge_chat_document_vectors(user_id, chat_id, stored_name=None):
    """Remove FAISS vectors/metadata for a (user, chat) scope, optionally limited
    to a single stored document name.

    The FAISS store is a single shared index for all users/chats, so we rebuild
    it keeping only rows that do NOT match the given scope.
    """
    import faiss as _faiss
    import numpy as _np

    from apps.RAG.retrieval.loader import IndexLoader

    store_path = get_vectorstore_path()
    index_path = store_path / "index.faiss"
    metadata_path = store_path / "metadata.json"

    if not index_path.exists() or not metadata_path.exists():
        return

    try:
        index = _faiss.read_index(str(index_path))
        with open(metadata_path, "r", encoding="utf-8") as handle:
            all_metadata = json.load(handle)
    except Exception as exc:  # noqa: BLE001 - best-effort purge
        logger.warning(
            "Could not read FAISS index/metadata for chat purge (%s). %s",
            type(exc).__name__,
            exc,
        )
        return

    if not isinstance(all_metadata, dict) or not all_metadata:
        return

    def _matches_scope(record):
        if not isinstance(record, dict):
            return False
        if str(record.get("user_id")) != str(user_id):
            return False
        if str(record.get("chat_id")) != str(chat_id):
            return False
        if stored_name is not None and str(record.get("filename")) != str(stored_name):
            return False
        return True

    keep_ids = []
    keep_metadata = {}
    for raw_id, record in all_metadata.items():
        try:
            vector_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        if _matches_scope(record):
            continue
        keep_ids.append(vector_id)
        keep_metadata[str(vector_id)] = record

    total = index.ntotal
    removed = total - len(keep_ids)

    if removed <= 0:
        return

    try:
        all_vectors = index.reconstruct_n(0, total)
        keep_vectors = _np.asarray(
            [all_vectors[i] for i in keep_ids], dtype="float32"
        )

        new_index = _faiss.IndexFlatL2(index.d)
        if len(keep_vectors) > 0:
            new_index.add(keep_vectors)
        _faiss.write_index(new_index, str(index_path))
    except Exception as exc:  # noqa: BLE001 - best-effort purge
        logger.warning(
            "Could not rebuild FAISS index while purging chat %s (%s). %s",
            chat_id,
            type(exc).__name__,
            exc,
        )
        return

    with open(metadata_path, "w", encoding="utf-8") as handle:
        json.dump(keep_metadata, handle, indent=4, ensure_ascii=False)

    # Drop the shared loader cache so retrieval sees the updated index.
    try:
        if IndexLoader._instance is not None:
            IndexLoader._instance.reload()
    except Exception as exc:  # noqa: BLE001 - best-effort
        logger.warning(
            "Could not invalidate IndexLoader cache after chat purge (%s). %s",
            type(exc).__name__,
            exc,
        )

    logger.info("Purged %s vectors for chat %s (user %s).", removed, chat_id, user_id)


def _documents_for_chat(request, chat_obj):
    """Return the documents that belong to a specific chat (user + chat scoped).

    Primary source is the user's own session records tagged with the chat id
    (these carry full UI data: display name, type, stored name, status). We then
    merge in persistent FAISS metadata rows (user + chat scoped) so that a chat's
    documents are still restored when reopening it from History even if the
    session records were cleared. Rows are de-duplicated by stored name.
    """
    documents: list[dict] = []
    seen_stored: set = set()

    def _add(name, doc_type, stored_as, status="extracted", path=None):
        if not stored_as or stored_as in seen_stored:
            return
        seen_stored.add(stored_as)
        documents.append(
            {
                "name": name,
                "type": doc_type,
                "stored_as": stored_as,
                "status": status,
                "path": path,
            }
        )

    # 1) Session records belonging to this chat (rich UI data).
    for rec in request.session.get("uploaded_files", []):
        if not isinstance(rec, dict):
            continue
        if str(rec.get("chat_id")) != str(chat_obj.id):
            continue
        _add(
            rec.get("name"),
            rec.get("type"),
            rec.get("stored_as"),
            status=rec.get("status") or ("extracted" if rec.get("extracted") else "uploaded"),
            path=rec.get("path"),
        )

    # 2) Persistent FAISS metadata rows for this user + chat.
    try:
        metadata_path = get_vectorstore_path("metadata.json")
        if metadata_path.exists():
            with open(metadata_path, "r", encoding="utf-8") as handle:
                all_metadata = json.load(handle)
            if isinstance(all_metadata, dict):
                for record in all_metadata.values():
                    if not isinstance(record, dict):
                        continue
                    if str(record.get("user_id")) != str(request.user.id):
                        continue
                    if str(record.get("chat_id")) != str(chat_obj.id):
                        continue
                    stored_as = record.get("filename")
                    if not stored_as:
                        continue
                    _add(
                        record.get("original_name") or stored_as,
                        record.get("document_type"),
                        stored_as,
                        status="extracted",
                    )
    except Exception as exc:  # noqa: BLE001 - best-effort metadata read
        logger.warning("Could not read FAISS metadata for chat docs (%s). %s",
                       type(exc).__name__, exc)

    return documents


@login_required
@require_GET
def get_chat_conversation(request, chat_id):
    try:
        chat_obj = Chat.objects.prefetch_related("messages").get(id=chat_id, user=request.user)
    except Chat.DoesNotExist:
        return JsonResponse({"success": False, "error": "Chat not found."}, status=404)

    if chat_obj.title.strip().lower() == "new chat":
        chat_obj.refresh_title_from_first_user_message()

    messages = [
        {
            "id": message.id,
            "role": message.role,
            "content": message.content,
            "time": message.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        }
        for message in chat_obj.messages.all()
    ]

    documents = _documents_for_chat(request, chat_obj)

    return JsonResponse(
        {
            "success": True,
            "chat_id": chat_obj.id,
            "title": chat_obj.title,
            "messages": messages,
            "documents": documents,
        }
    )

@login_required
@require_POST
def edit_chat_message(request, chat_id, message_id):
    """Edit a user-authored chat message owned by the active user."""
    try:
        chat_obj = Chat.objects.get(id=chat_id, user=request.user)
    except Chat.DoesNotExist:
        return JsonResponse({"success": False, "error": "Chat not found."}, status=404)

    try:
        message = chat_obj.messages.get(id=message_id)
    except ChatMessage.DoesNotExist:
        return JsonResponse({"success": False, "error": "Message not found."}, status=404)

    if message.role != "user":
        return JsonResponse({"success": False, "error": "Only user messages can be edited."}, status=400)

    content = (request.POST.get("content") or "").strip()
    if not content:
        return JsonResponse({"success": False, "error": "Message cannot be empty."}, status=400)

    message.content = content
    message.save(update_fields=["content"])

    return JsonResponse({"success": True, "message_id": message.id, "content": message.content})


@login_required
@require_POST
def clear_history(request):
    had_history = bool(request.session.get("uni_activity")) or Chat.objects.filter(user=request.user).exists()

    request.session["uni_activity"] = []
    request.session.modified = True

    try:
        Chat.objects.filter(user=request.user).delete()
    except Exception:
        logger.exception("Failed to clear chat history for user %s", request.user.id)

    return JsonResponse(
        {
            "success": True,
            "message": "History cleared successfully." if had_history else "No history to clear.",
        }
    )

@login_required
@require_POST
def rename_chat(request, chat_id):
    """Rename a single chat conversation owned by the current user."""
    try:
        chat_obj = Chat.objects.get(id=chat_id, user=request.user)
    except Chat.DoesNotExist:
        return JsonResponse({"success": False, "error": "Chat not found."}, status=404)

    title = (request.POST.get("title") or "").strip()
    if not title:
        return JsonResponse({"success": False, "error": "Chat name is required."}, status=400)
    if len(title) > 255:
        return JsonResponse({"success": False, "error": "Chat name is too long."}, status=400)

    chat_obj.title = title
    chat_obj.save(update_fields=["title"])

    return JsonResponse({"success": True, "chat_id": chat_obj.id, "title": chat_obj.title})

@login_required
@require_POST
def delete_chat(request, chat_id):
    """Delete a single chat conversation owned by the current user."""
    try:
        chat_obj = Chat.objects.get(id=chat_id, user=request.user)
    except Chat.DoesNotExist:
        return JsonResponse({"success": False, "error": "Chat not found."}, status=404)

    chat_obj.delete()

    # Purge this chat's RAG vectors so they can never be retrieved again.
    _purge_chat_document_vectors(request.user.id, chat_id)

    return JsonResponse({"success": True, "chat_id": chat_id})


# ------------------------------------------------------------------
# Data Privacy
# ------------------------------------------------------------------
def _merged_privacy(session_value):
    """Merge stored privacy preferences over the defaults.

    This keeps the API robust even when a session was created by an older
    version of the app that stored only a subset of the preference keys.
    """
    merged = dict(DEFAULT_PRIVACY)
    if isinstance(session_value, dict):
        for key, value in session_value.items():
            if key in merged:
                merged[key] = bool(value)
    return merged


@login_required
@require_GET
def get_privacy(request):
    privacy = _merged_privacy(request.session.get("uni_privacy"))
    return JsonResponse({"success": True, "privacy": privacy})


def _to_bool(value):
    return str(value).lower() in ("1", "true", "yes", "on")


@login_required
@require_POST
def save_privacy(request):
    privacy = {
        "analytics": _to_bool(request.POST.get("analytics", "1")),
        "training": _to_bool(request.POST.get("training", "0")),
        "thirdParty": _to_bool(request.POST.get("thirdParty", "0")),
        "functionalCookies": _to_bool(request.POST.get("functionalCookies", "1")),
        "analyticsCookies": _to_bool(request.POST.get("analyticsCookies", "0")),
    }
    request.session["uni_privacy"] = privacy
    request.session.modified = True

    _log_activity(request, "search", "Data Privacy", "Updated preferences")

    return JsonResponse({"success": True, "privacy": privacy})


# ------------------------------------------------------------------
# Data download
# ------------------------------------------------------------------
@login_required
@require_GET
def download_data(request):
    user = request.user
    uploaded_files = request.session.get("uploaded_files", [])

    file_entries = []
    for rec in uploaded_files:
        if not isinstance(rec, dict):
            continue
        file_path = Path(django_settings.MEDIA_ROOT) / rec.get("path", "")
        file_entries.append(
            {
                "name": rec.get("name"),
                "type": rec.get("type"),
                "stored_as": rec.get("stored_as"),
                "status": rec.get("status"),
                "extracted": bool(rec.get("extracted")),
                "size": file_path.stat().st_size if file_path.exists() else None,
            }
        )

    data = {
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "full_name": user.get_full_name(),
            "date_joined": user.date_joined.isoformat(),
        },
        "settings": request.session.get("uni_settings", DEFAULT_SETTINGS),
        "privacy": _merged_privacy(request.session.get("uni_privacy")),
        "history": request.session.get("uni_activity", []),
        "uploaded_files": file_entries,
    }

    response = JsonResponse(data)
    response["Content-Disposition"] = 'attachment; filename="uniraq_data.json"'
    return response


# ------------------------------------------------------------------
# Data deletion (purges files, session data, and FAISS vectors)
# ------------------------------------------------------------------
def _clear_user_vector_index(user_id):
    """Remove every FAISS vector/metadata row owned by ``user_id``.

    The FAISS store is a single shared index for all users, so we cannot
    simply recreate it — we rebuild it keeping only the other users' rows.
    """
    import json as _json

    import faiss as _faiss
    import numpy as _np

    from apps.RAG.retrieval.loader import IndexLoader

    store_path = get_vectorstore_path()
    index_path = store_path / "index.faiss"
    metadata_path = store_path / "metadata.json"

    if not index_path.exists() or not metadata_path.exists():
        return

    try:
        index = _faiss.read_index(str(index_path))
        with open(metadata_path, "r", encoding="utf-8") as handle:
            all_metadata = _json.load(handle)
    except Exception as exc:  # noqa: BLE001 - best-effort purge
        logger.warning(
            "Could not read FAISS index/metadata for purge (%s). %s",
            type(exc).__name__,
            exc,
        )
        return

    if not isinstance(all_metadata, dict) or not all_metadata:
        return

    # Keep only vectors that belong to other users.
    keep_ids = []
    keep_metadata = {}
    for raw_id, record in all_metadata.items():
        try:
            vector_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        if isinstance(record, dict) and str(record.get("user_id")) == str(user_id):
            continue
        keep_ids.append(vector_id)
        keep_metadata[str(vector_id)] = record

    total = index.ntotal
    removed = total - len(keep_ids)

    if removed <= 0:
        return

    try:
        # Reconstruct the index from the remaining vectors. ``reconstruct``
        # returns all vectors as float32; ids stay aligned with metadata.
        all_vectors = index.reconstruct_n(0, total)
        keep_vectors = _np.asarray(
            [all_vectors[i] for i in keep_ids], dtype="float32"
        )

        new_index = _faiss.IndexFlatL2(index.d)
        if len(keep_vectors) > 0:
            new_index.add(keep_vectors)
        _faiss.write_index(new_index, str(index_path))
    except Exception as exc:  # noqa: BLE001 - best-effort purge
        logger.warning(
            "Could not rebuild FAISS index while purging user %s (%s). %s",
            user_id,
            type(exc).__name__,
            exc,
        )
        return

    with open(metadata_path, "w", encoding="utf-8") as handle:
        _json.dump(keep_metadata, handle, indent=4, ensure_ascii=False)

    # Drop the shared loader cache so retrieval sees the updated index.
    try:
        if IndexLoader._instance is not None:
            IndexLoader._instance.reload()
    except Exception as exc:  # noqa: BLE001 - best-effort
        logger.warning(
            "Could not invalidate IndexLoader cache after purge (%s). %s",
            type(exc).__name__,
            exc,
        )

    logger.info("Purged %s vectors for user %s.", removed, user_id)


def _clear_user_files(request):
    uploaded_files = request.session.get("uploaded_files", [])
    for rec in uploaded_files:
        file_path = Path(django_settings.MEDIA_ROOT) / rec.get("path", "")
        try:
            if file_path.exists():
                file_path.unlink()
        except OSError:
            pass

    # Also remove the whole per-user upload folder if it exists.
    user_upload_dir = Path(django_settings.MEDIA_ROOT) / "uploads" / str(request.user.id)
    try:
        if user_upload_dir.exists():
            for child in user_upload_dir.iterdir():
                if child.is_file():
                    child.unlink()
            user_upload_dir.rmdir()
    except OSError:
        pass

    # Purge this user's vectors from the shared FAISS index.
    _clear_user_vector_index(request.user.id)

    request.session["uploaded_files"] = []
    request.session["uni_activity"] = []
    request.session["uni_privacy"] = DEFAULT_PRIVACY
    request.session["uni_settings"] = DEFAULT_SETTINGS
    request.session.modified = True


@login_required
@require_POST
def delete_user_data(request):
    _clear_user_files(request)
    _log_activity(request, "search", "Data Privacy", "Deleted all data")
    return JsonResponse({"success": True})
