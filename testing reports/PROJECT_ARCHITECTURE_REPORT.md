# UniRAG Project Architecture Report

**Inspection date:** 2026-12-07
**Scope:** Complete repository review; static inspection plus executed Django and multilingual tests.
**Revision/state caveat:** No live browser session, production deployment, MySQL server, Ollama generation, or external model download was validated.

## Executive Summary

UniRAG is a Django 5.2-based desktop/local document intelligence application with a server-rendered HTML/JavaScript frontend and a local RAG backend. It uses SQLite in desktop mode and MySQL in normal development mode. Core capabilities are authentication, chat history, document upload/extraction, 1024-dimensional BGE-M3 embeddings, FAISS retrieval, and local Ollama generation.

The repository contains meaningful implementation and tests, but QA maturity is at an early foundation stage. The existing suites passed in the current environment, while browser E2E, live uploads, real Ollama answer generation, desktop packaging, MySQL, and audio/image model paths remain unverified.

## Repository Layout

```text
apps/
  accounts/       Authentication, signup/login, password reset, user profile
  workspace/      Main UI, upload/chat/history/settings/privacy APIs
  documents/      File detection and PDF/DOCX/image/audio extraction
  RAG/            Cleaning, chunking, embeddings, FAISS, retrieval, memory, Ollama
  chat/           Separate /api/chat/ endpoint; currently returns a placeholder
uniRAG/           Django project settings and root URLs
templetes/        Django templates (singular "templetes" directory)
static/           CSS, JavaScript, and images
media/            Development uploads and profile photos
apps/RAG/vectorstore_data/
                  FAISS index, metadata, and embedding identity manifest
build/, dist/     Existing PyInstaller build artifacts
.venv/            Repository-local virtual environment
.agents/          QA skill assets
logs/             Desktop/server logs
```

The repository also includes `desktop.py`, `UniRAG.spec`, migration scripts, SQL export, and standalone test helpers.

## Django Architecture

### Installed Applications

- `django.contrib.admin`
- `django.contrib.auth`
- `django.contrib.contenttypes`
- `django.contrib.sessions`
- `django.contrib.messages`
- `django.contrib.staticfiles`
- `apps.accounts`
- `apps.documents`
- `apps.workspace`
- `apps.chat`

The RAG package is not installed as a Django app. It is imported as shared service and test modules.

### Request Flow

```text
Browser/pywebview
  -> Django root URLconf
  -> login_required workspace view
  -> UploadService
  -> document detector/extractor
  -> RAG pipeline
  -> cleaning/chunking/metadata
  -> SentenceTransformer embeddings
  -> FAISS index + metadata
  -> retrieval/filter/rerank/context
  -> Ollama LLM
  -> Django JsonResponse
  -> chat DOM/history database
```

### Root Routes

| Method | Route | Handler |
|---|---|---|
| GET/POST | `/` | Login/signup |
| GET/POST | `/forgot-password/` | Password reset request |
| GET/POST | `/reset-password/<uidb64>/<token>/` | Password reset |
| GET | `/logout/` | Logout |
| GET | `/workspace/` | Workspace dashboard |
| POST | `/workspace/upload/` | Upload and create chat |
| POST | `/workspace/remove/` | Remove one uploaded file |
| POST | `/workspace/done/` | Extract/index active-chat documents |
| POST | `/workspace/chat/` | Execute RAG answer pipeline |
| GET/POST | `/workspace/api/*` | Profile, settings, history, privacy, data APIs |
| POST | `/api/chat/` | Placeholder chat API |
| GET | `/admin/` | Django admin |

## Frontend Modules

- `templetes/accounts/`: login/signup, forgot-password, reset-password.
- `templetes/workspace/`: workspace, history, profile, settings, help, about, privacy.
- `static/JS/`: upload, chat, history, profile, settings, and localization behavior.
- `static/CSS/`: page-specific styling.

The primary frontend is server-rendered Django templates enhanced with JavaScript `fetch` calls. It is not a separate SPA framework. The browser calls `/workspace/chat/` for real RAG; it does not call `/api/chat/`.

## Backend Modules

### Accounts

- Django `User` model.
- `UserProfile` with one-to-one user relation and profile image.
- Signup/login supports username or email login.
- Password reset uses Django token generation and SMTP.
- Profile/password/delete operations are in workspace views.

### Workspace

- `Chat`: user-owned title and timestamps.
- `ChatMessage`: role plus content and timestamp.
- Upload session records and chat-scoped in-memory UI state.
- Persistent chat history and persistent FAISS metadata document restoration.
- History clear, rename, delete, edit, privacy settings, data export/delete.

There is no documents ORM model. Upload state is session-based and FAISS metadata is the only persistent document index representation.

### Documents

- PDF: PyMuPDF text/table extraction.
- DOCX: python-docx paragraph/table extraction.
- Image: EasyOCR text plus a BLIP caption.
- Audio: OpenAI Whisper transcription.

### RAG

- Cleaning, language detection, metadata, recursive chunking.
- BGE-M3 embeddings.
- FAISS `IndexFlatL2`.
- Chat/user metadata filtering.
- Reranking and context assembly.
- Ollama answer and follow-up query generation.
- Short-term and long-term in-memory conversation structures.

## Database Models

| Model | Key Fields |
|---|---|
| Django `User` | username, email, names, password |
| `accounts.UserProfile` | one-to-one `User`, profile image, timestamps |
| `workspace.Chat` | user, title, created/updated timestamps |
| `workspace.ChatMessage` | chat, role, content, created timestamp |

No migration-backed model exists for documents or vector chunks. Vector chunks are stored in JSON metadata keyed to FAISS vector IDs.

### Database Modes

- Desktop: SQLite at `<LOCALAPPDATA>/UniRAG/data/unirag.db`.
- Development: MySQL database `uniRAG_DB`, host `localhost`, port `3306`.
- Credentials and secret key are currently committed in source settings.

## RAG Pipeline

### Ingestion

1. Validate extension and save file under `MEDIA_ROOT/uploads/<user_id>/`.
2. Detect file type and extract text.
3. For PDF, extract per-page text to preserve page boundaries.
4. Clean text; for PDF, clean individual pages.
5. Chunk with per-extension chunk settings.
6. Preserve DOCX table chunks and PDF page ranges.
7. Generate metadata.
8. Embed chunk texts with BGE-M3.
9. Append vectors to FAISS and metadata by vector ID.

### Retrieval

1. Build short-term/long-term memory context.
2. Optionally rewrite follow-up query through Ollama or heuristic fallback.
3. Embed the search query.
4. Search a chat/user-filtered in-memory FAISS view.
5. Retrieve metadata and attach distance.
6. Apply filters and reranking.
7. Build bounded context.
8. Call Ollama unless the index or context is empty.
9. Detect no-answer responses and return the neutral fallback.
10. Save chat history and memory state.

### Generation

Ollama configuration defaults to `gemma2:2b`, localhost port `11434`, 180-second socket idle timeout, temperature `0.2`, and 512 predicted tokens. The README lists `qwen3:1.7b` in a different setup example; the actual code default is `gemma2:2b`.

## PDF, OCR, Embedding, FAISS, and Ollama Details

- PDF text and tables use PyMuPDF.
- Page-aware PDF extraction maps chunk offsets to physical page numbers.
- DOCX extraction preserves tables as header/row text.
- Image OCR uses EasyOCR; image description uses a locally loaded BLIP model.
- Audio transcription uses Whisper `tiny`.
- Embeddings use `BAAI/bge-m3`, offline local loading, and 1024 dimensions.
- FAISS uses `IndexFlatL2` and unnormalized vectors; values are squared L2 distances.
- Metadata and index must agree on vector count and model identity.
- Ollama uses the `/api/generate` endpoint over `urllib`.

## Dependency Summary

Major dependencies observed:

- Django, PyMySQL, python-dotenv
- PyMuPDF, python-docx
- SentenceTransformers, Transformers, Torch
- FAISS CPU
- EasyOCR, OpenCV, Pillow
- OpenAI Whisper
- LangChain text splitters
- Waitress and pywebview for desktop packaging
- PyInstaller

There are no pinned application dependency files in standard `requirements.txt`; the repository has `requirement.txt` and `requirements-full.txt`, with UTF-16 encoding in the full lock.

## Existing Test Surface

- 44 Django tests discovered across accounts, workspace, RAG/memory/Ollama/FAISS.
- 9 table analysis tests in `apps/RAG/test_table_analysis.py`.
- Standalone multilingual and cross-language tests in `test_multilingual.py`.

`test_table_analysis.py` is not included in the 44-test Django command unless explicitly labeled in discovery; its module is importable and contains Django `SimpleTestCase` coverage.

### Executed Evidence

- `manage.py test apps.RAG.tests apps.workspace.tests apps.accounts.tests`: 44 tests passed in 30.298 seconds.
- `test_multilingual.py`: embedding dimensions, FAISS dimension, cross-language retrieval, isolation, and no-answer detection passed.
- Live Ollama tests were not enabled.
- Real browser/E2E upload and chat flows were not executed.
- MySQL and desktop packaging runs were not executed.

## Architecture Issues and Risks

1. **Desktop vectorstore mismatch:** desktop settings define a user-writable vectorstore directory, but FAISS classes use repository-relative `apps/RAG/vectorstore_data`, not `VECTORSTORE_DIR`.
2. **Hardcoded secrets/configuration:** Django secret key and MySQL password are in source; the BLIP model path is machine-specific.
3. **Dummy public chat API:** `/api/chat/` returns `Chat API is working.` rather than RAG.
4. **Weakly persistent document state:** documents exist in sessions and metadata, not a document database model.
5. **Purge and export paths contain best-effort recovery:** some failures log and continue, which can leave stale vectors or incomplete data cleanup.
6. **No CI/CD configuration observed:** no GitHub Actions or equivalent pipeline files were found.
7. **No E2E framework observed:** Playwright/Cypress and browser fixtures are absent.
8. **Large monolithic workspace view:** 1,200+ lines combine upload, chat, history, settings, privacy, and deletion operations.
9. **Limited upload constraints:** no file-size limits or MIME content validation are evident beyond extension mapping.
10. **Index rebuild is destructive if run under wrong working directory:** many vector paths are relative to process CWD.

## Conclusions

The strongest confirmed area is RAG isolation and deterministic unit/integration behavior. The weakest confirmed area is end-to-end operational coverage: upload/extraction real files, browser flows, desktop packaging, live Ollama, MySQL, cleanup semantics, and CI gates remain untested or unimplemented.
