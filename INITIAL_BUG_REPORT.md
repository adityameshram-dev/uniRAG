# Initial UniRAG Bug Report

**Inspection date:** 2026-12-07
**Method:** Static source review plus executed Django and standalone tests.
**Severity meanings:** P0 service/data compromise; P1 critical workflow or security; P2 material feature defect; P3 low-impact usability/debt.

## Confirmed Bugs

### B-001 - `/api/chat/` does not implement RAG

- **Severity:** P2
- **Evidence:** `apps/chat/views.py` delegates to `ChatService.answer()`, and `apps/chat/services.py` returns the constant `Chat API is working.`.
- **Impact:** API consumers receive a dummy answer and cannot use document retrieval or Ollama.
- **Test status:** No test currently verifies a real answer. The route has no RAG integration.

### B-002 - Clear-history does not purge FAISS vectors

- **Severity:** P1
- **Evidence:** `clear_history()` deletes Django chat rows and clears activity session state, but it does not call `_purge_chat_document_vectors()` or `_clear_user_vector_index()`.
- **Impact:** Retrieved vectors from deleted chats may remain globally searchable if chat filtering depends on chat IDs that no longer exist; stale metadata can also remain. The requirement to clear all data is not satisfied.
- **Test status:** No test covers clear-history vector cleanup.

### B-003 - MySQL credentials and Django secret key are committed

- **Severity:** P1
- **Evidence:** `uniRAG/settings.py` contains a hardcoded secret key and `root@2026` MySQL password.
- **Impact:** Source exposure could enable session forgery or database credential misuse. Development credentials should never be committed.
- **Test status:** Static confirmed; no runtime security test executed.

### B-004 - Desktop vectorstore location ignores desktop user-data setting

- **Severity:** P1
- **Evidence:** `uniRAG/settings.py` sets `VECTORSTORE_DIR` under `%LOCALAPPDATA%/UniRAG/data/vectorstore`, but `FAISSStore`, `IndexLoader`, `VectorIndexer`, and purge helpers use relative `apps/RAG/vectorstore_data` paths.
- **Impact:** In packaged desktop mode, writes may attempt to occur inside the application bundle or current working directory instead of the user-writable data directory. Persistence, permissions, and upgrades may fail.
- **Test status:** Desktop mode and packaging were not executed.

### B-005 - BLIP model path is machine-specific

- **Severity:** P2
- **Evidence:** `apps/documents/extractors/image_extractor.py` uses `D:\models\blip-image-captioning-base`.
- **Impact:** Image upload fails on systems that do not have that exact Windows path or on a distributed desktop build.
- **Test status:** No live image extraction test.

### B-006 - Empty or non-producing documents are marked extracted

- **Severity:** P2
- **Evidence:** `process_document()` can return after unsupported extension or zero chunks without signalling failure. `process_done()` catches only exceptions and then marks `rec["extracted"] = True`.
- **Impact:** Blank PDFs, no-text PDFs, zero-token outputs, or future extraction variants can appear as completed even though no vectors were indexed.
- **Test status:** No zero-chunk or blank-document test.

### B-007 - Delete chat removes chat database row before purge

- **Severity:** P2
- **Evidence:** `delete_chat()` calls `chat_obj.delete()` and then `_purge_chat_document_vectors()`, passing `chat_id` as a parameter.
- **Impact:** The ordering is safe for vector purge, but failure inside purge is only logged and can leave stale vectors.
- **Test status:** No purge failure or post-delete retrieval test.

### B-008 - Single chat clear may leave stale session upload records

- **Severity:** P3
- **Evidence:** `clear_history()` clears only `uni_activity` and deletes chats. It does not clear `uploaded_files`.
- **Impact:** Session records could remain attached to deleted chat IDs and may reappear or be interpreted inconsistently after new chat creation.
- **Test status:** No session-state test.

## Potential Issues

### P-001 - PDF OCR fallback is not implemented

Scanned/image-only PDFs are sent through `page.get_text()`, with no OCR fallback. They may index as empty text or omit content.

### P-002 - Audio model download/offline behavior is unclear

Whisper `load_model("tiny")` may require a model cache/download. The README says fully offline but does not document a local model path or pre-bundled weights.

### P-003 - Upload validation lacks size and MIME content checks

Validation is extension/type based; no maximum file size or content-signature validation was found.

### P-004 - No per-operation database transaction for ingestion

File extraction and vector insertion are not coordinated in a database transaction. Partial success can leave disk files, metadata, and FAISS inconsistent.

### P-005 - FAISS rebuild/purge uses CWD-relative paths

Indexing, retrieval, and purge helpers mix repository-relative paths. The service is sensitive to launch working directory and packaged environment.

### P-006 - MySQL mode is not covered by tests

All executed tests used desktop SQLite mode. MySQL migrations, constraints, and charset behavior remain unvalidated.

### P-007 - Ollama live generation is unverified

Mocked Ollama tests pass, but no live model response, latency, grounding, or output language test was executed.

### P-008 - LLM grounding has heuristic fallback risk

The system validates no-answer phrases but cannot determine factual grounding in a live response. RAG context is correct by design, but prompt/model behavior can still hallucinate.

### P-009 - Browser E2E coverage is absent

No Playwright/Cypress suite or browser automation exists. Frontend/backend event sequencing and actual DOM behavior are unverified.

### P-010 - Password reset delivery is environment-dependent

SMTP values are read from environment variables and no test verifies email delivery or reset configuration.

### P-011 - Rate limiting and brute-force protection are absent

The login and forgot-password flows do not show Django throttling or a third-party rate limiter.

### P-012 - Privacy settings and data export/deletion need end-to-end verification

The backend has privacy and export/delete endpoints, but tests do not validate downloadable content or complete deletion across disk, FAISS, chats, and account records.

### P-013 - Debug mode and restricted hosts are development-oriented

`DEBUG=True` and only localhost hosts are configured. Production deployment would require secure environment overrides.

### P-014 - CSRF exemption on `/api/chat/`

The placeholder endpoint is CSRF exempt. If it is later converted to real RAG, authentication and CSRF policy must be explicitly reviewed.

### P-015 - No upload or query retention policy

Chat, files, memory, and FAISS metadata lack an observed retention/cleanup policy.

## Executed Test Evidence

### Passed

- Django suite: 44 tests passed.
- Standalone multilingual suite: 5 test groups passed.
- 9 table-analysis tests exist and include extraction, chunking, analytics, scope isolation, and pipeline behavior.

### Not Executed

- Live browser upload and chat flow.
- Real PDF/DOCX/image/audio files through the HTTP endpoints.
- Live Ollama answer generation.
- Desktop PyWebView executable.
- Desktop SQLite persistence under `%LOCALAPPDATA%`.
- MySQL mode.
- SMTP reset delivery.
- Production or CI pipeline.

## Missing Test Coverage

Priority 1:

1. HTTP upload with real PDF/DOCX/image/audio files.
2. End-to-end chat with real retrieval and Ollama.
3. Clear-history and delete-chat vector cleanup.
4. Account deletion across account, chats, uploads, session state, and FAISS.
5. Desktop packaging and `%LOCALAPPDATA%` persistence.
6. Scanned PDF/OCR fallback.
7. Login/forgot-password security and rate limiting.

Priority 2:

1. File size/MIME validation.
2. Duplicate upload/remove edge cases.
3. Malformed metadata and partial FAISS corruption.
4. Password/change/profile/privacy endpoint authorization.
5. Cross-user export/download privacy.
6. MySQL migrations and model behavior.
7. Ollama unavailable, timeout, partial response, and malformed response.
8. Concurrent uploads and retrieval during vector updates.
