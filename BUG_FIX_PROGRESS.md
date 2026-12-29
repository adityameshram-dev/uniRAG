# UniRAG Bug Fix Progress

**Branch:** `fix/phase-1-p0` (branched from `main` at `132e848`)  
**Pre-existing user change preserved:** `.gitignore` (`/logs`)  
**Last updated:** 2026-12-29

## Summary

Phase 1 (P0 Critical) code fixes and audit findings **MBF-001, MBF-002, MBF-003, MBF-004, F-01, N-01, N-02, N-03, N-04, N-05, N-06** are all **FIXED / VERIFIED** (**131/131 tests passing**, desktop & non-desktop `manage.py check` passing, `makemigrations --check --dry-run` clean). Only **F-02** (historical secrets in Git history — requires maintainer approval & coordination for history rewrite) remains **BLOCKED**, and platform smoke gates (**MBF-022** packaged desktop exe, **MBF-023** live MySQL, **MBF-024** live SMTP, **MBF-018** live Ollama RAG) remain **DEFERRED** to their scheduled phases. Phase 2–4 have not been started and are awaiting approval.

| Phase | Scope | Status |
|---|---|---|
| Phase 1 (P0) | MBF-002, MBF-003, MBF-001, MBF-004 + audit findings | CLOSED FOR CODE (F-02 BLOCKED ON HISTORY-REWRITE APPROVAL) |
| Phase 2 (P1) | MBF-007, MBF-005, MBF-006, MBF-008, MBF-009, MBF-018 | NOT STARTED |
| Phase 3 (P2) | MBF-010, MBF-011, MBF-012, MBF-013, MBF-014, MBF-015, MBF-016 | NOT STARTED |
| Phase 4 (P3 & Gaps) | MBF-019, MBF-020, MBF-017, MBF-021, MBF-022, MBF-023, MBF-024 | NOT STARTED |

---

## Phase 1 — P0 Critical

### MBF-002 — Remove hardcoded Django secrets and MySQL credentials
- **Root cause verified:** `uniRAG/settings.py` contained a committed Django `SECRET_KEY`, hardcoded `DEBUG = True` / `ALLOWED_HOSTS`, and a hardcoded MySQL password in `DATABASES['default']['PASSWORD']`.
- **Files modified:** `uniRAG/settings.py`, `apps/accounts/tests.py`, `README.md`, `.env.example` (new)
- **Fix implemented:**
  - Loaded `DJANGO_SECRET_KEY` (or `SECRET_KEY`), `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, and `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` from environment variables.
  - Raised `ImproperlyConfigured` when `DJANGO_SECRET_KEY` is missing with `DEBUG=False` in non-desktop mode.
  - Generated and persisted a random desktop key under `UNIRAG_DATA_DIR / "secret_key"` (with `0o600` chmod best-effort) when `UNIRAG_DESKTOP=1` and no env key is set; used an ephemeral random key when `DEBUG=True` and not in desktop mode.
  - Added `.env.example` with placeholders only and documented secret rotation in `README.md`.
- **Tests added:** `SecuritySettingsTests` (4 tests) in `apps/accounts/tests.py`:
  - `test_settings_source_has_no_hardcoded_secrets_or_db_password`
  - `test_settings_reads_secret_and_mysql_credentials_from_env`
  - `test_settings_requires_secret_key_when_debug_false_and_not_desktop`
  - `test_settings_desktop_mode_persists_generated_secret_key`
- **Tests executed:** `manage.py test apps.accounts.tests.SecuritySettingsTests -v 2` (RED: 4 failed -> GREEN: 4/4 passed); included in full suite run (116 tests total); `manage.py check` passed in both desktop (`UNIRAG_DESKTOP=1`) and non-desktop (`UNIRAG_DESKTOP=0`, `DJANGO_DEBUG=false`) modes.
- **Remaining risks:** Earlier git commits still contain historical credential values; operators must rotate the Django `SECRET_KEY` and MySQL password locally and in any deployed environment. MySQL live connectivity is untested until MBF-023.
- **Status:** **FIXED**

### MBF-003 — Remove or secure placeholder `/api/chat/` endpoint
- **Root cause verified:** Already removed in prior commit `f6b45fe` (`apps/chat/` deleted, removed from `INSTALLED_APPS` and `uniRAG/urls.py`).
- **Files modified:** `apps/workspace/tests.py`, `README.md` (removed stale `apps/chat` documentation reference)
- **Fix implemented:** Verified route removal in `uniRAG/urls.py` and `uniRAG/settings.py`; expanded regression coverage to test authenticated `POST` and `GET` in addition to anonymous `POST`.
- **Tests added:** `LegacyChatApiRemovalTests.test_authenticated_requests_to_removed_chat_api_return_404`
- **Tests executed:** `manage.py test apps.workspace.tests.LegacyChatApiRemovalTests -v 2` -> 2/2 passed (anonymous POST, authenticated POST, authenticated GET all return 404 without dummy answer).
- **Remaining risks:** Empty untracked `apps/chat/__pycache__/` directory remains on disk locally; no functional impact.
- **Status:** **FIXED**

### MBF-004 — Unify FAISS and vectorstore storage paths using `settings.VECTORSTORE_DIR`
- **Root cause verified:** Prior commit `62df028` unified `FAISSStore`, `VectorIndexer`, `IndexLoader`, `migrate_embeddings.py`, and workspace views onto `get_vectorstore_path()`. Audit caught a missed path: `apps/RAG/memory/long_term.py` still used hardcoded CWD-relative `DEFAULT_LONG_TERM_STORAGE_PATH = Path("apps/RAG/vectorstore_data/long_term_memory.json")`.
- **Files modified:** `apps/RAG/memory/long_term.py`, `apps/RAG/tests.py`
- **Fix implemented:** Replaced hardcoded `DEFAULT_LONG_TERM_STORAGE_PATH` with dynamic `storage_path` property resolving `get_vectorstore_path("long_term_memory.json")` when no explicit path is provided.
- **Tests added:** `LongTermMemoryTests.test_default_long_term_memory_uses_configured_vectorstore_dir_outside_cwd`
- **Tests executed:** RED (1 failed, wrote outside configured `VECTORSTORE_DIR`) -> GREEN (`LongTermMemoryTests` + `RetrievalUnitTests.test_faiss_store_indexer_and_loader_use_configured_path_outside_project_cwd`: 6/6 passed).
- **Remaining risks:** Packaged PyInstaller desktop executable run is still untested (tracked under MBF-022).
- **Status:** **FIXED**

### MBF-001 — Reliable unified cleanup across DB, FAISS, files, session, and memory
- **Root cause verified:**
  1. `clear_history()` never purged FAISS vectors, uploaded disk files, session `uploaded_files`, or memories, and swallowed DB deletion exceptions.
  2. `delete_chat()` deleted the DB row before a best-effort purge and left chat files, session records, and memories behind.
  3. `remove_file()` deleted the disk file and session record before best-effort vector purge.
  4. `_purge_chat_document_vectors` and `_clear_user_vector_index` preserved **old non-contiguous vector IDs** in `metadata.json` after rebuilding `IndexFlatL2` (causing index/metadata desync and blocking subsequent indexing / breaking retrieval!).
  5. `apps/workspace/views.py` had a duplicate dead `_clear_user_files` definition and did not remove `UserProfile.profile_image` or long-term memories on account deletion.
  6. FAISS index/metadata writes were non-atomic and purge failures were silently ignored.
- **Files modified:**
  - `apps/workspace/services/cleanup_service.py` (new)
  - `apps/workspace/views.py`
  - `apps/RAG/memory/long_term.py` (added `clear_chat_memories()` and atomic temp+replace `_save_memories()`)
  - `apps/workspace/tests.py` (added `CleanupIntegrationTests`, 10 tests)
  - `apps/RAG/tests.py` (fixed stale test assertion that locked in old non-reindexed vector ID `"1"` -> now verifies `"0"` and exact reconstructed vector values)
- **Fix implemented:**
  - Created `CleanupService` as the single cleanup orchestration layer for `delete_document`, `delete_chat`, `clear_history`, and `clear_user_data` (used by `delete_user_data` and `delete_account`).
  - Re-indexed surviving FAISS vectors and `metadata.json` with **contiguous zero-based IDs** sorted by original vector ID.
  - Validated FAISS/metadata consistency and rejected missing metadata on non-empty index, corrupt JSON, missing index with non-empty metadata, or out-of-range/mismatched vector IDs by raising `CleanupError`.
  - Wrote updated `index.faiss` and `metadata.json` atomically via temp files + `os.replace()` with backup rollback of `index.faiss` if replacing `metadata.json` fails.
  - Purged vectors **before** removing DB rows/session entries/files, returning HTTP 500 JSON error on `CleanupError` so state remains recoverable and retryable.
  - Cleaned `MEDIA_ROOT` files safely (path-traversal guard `is_relative_to`), per-user upload folders, `profile_image` on account delete, session `uploaded_files` / `uni_activity`, `ShortTermMemory`, and `LongTermMemory`.
  - Removed duplicate `_clear_user_files` and kept `_purge_chat_document_vectors` / `_clear_user_vector_index` as thin compatibility delegates to `CleanupService.purge_vectors`.
- **Tests added:** `CleanupIntegrationTests` (10 tests) covering contiguous re-indexing + subsequent `VectorIndexer` append, empty store / missing metadata on non-empty index, clear-history isolation, delete-chat isolation, abort-on-purge-failure for delete-chat/clear-history/remove-file/delete-account, remove-file vector purge, delete-account (including profile image and non-session upload file), and delete-user-data isolation.
- **Tests executed:**
  - RED: `manage.py test apps.workspace.tests.CleanupIntegrationTests apps.RAG.tests.RetrievalUnitTests.test_chat_vector_purge_uses_configured_path_outside_project_cwd -v 2` -> 8 failures, 3 errors (exact root causes reproduced).
  - Full suite: `manage.py test apps.RAG.tests apps.RAG.test_table_analysis apps.workspace.tests apps.accounts.tests -v 2` -> 115/116 passed; 1 error due to wrong URL name `remove_file` instead of `workspace_remove` in the new test.
  - Fixed test URL name and re-ran `CleanupIntegrationTests` -> 10/10 passed (**116/116 total passing across the suite**).
- **Remaining risks:**
  - Files uploaded in a *previous* browser session (not present in current `request.session["uploaded_files"]`) are removed on `clear_history`, `delete_user_data`, and `delete_account` via `MEDIA_ROOT/uploads/<user_id>`, but single-chat `delete_chat` currently only removes disk files listed in the active session (since there is no ORM Document table linking `chat_id` to disk paths outside FAISS metadata).
  - Cross-process concurrent writes to the shared FAISS index are not yet locked with a file lock.
- **Status:** **FIXED**

---

## Phase 1 Final Closure Matrix (2026-12-29)

Final verification on branch `fix/phase-1-p0` (preserving user edits in `.gitignore` and strict MySQL env check in `uniRAG/settings.py`):
- Complete Django test suite: **131/131 PASS in 27.940s (exit 0)**
- `manage.py check` (desktop `UNIRAG_DESKTOP=1`): **PASS (`0 silenced`)**
- `manage.py check` (non-desktop `UNIRAG_DESKTOP=0`, `DJANGO_DEBUG=false`, env secret + all 5 `DB_*`): **PASS (`0 silenced`)**
- `makemigrations --check --dry-run`: **PASS (`No changes detected`; expected sandbox SQLite history warning)**

| Item | Closure Status | Evidence |
|---|---|---|
| MBF-001 | **FIXED / VERIFIED** | Unified `CleanupService` with contiguous zero-based FAISS re-indexing, pre-delete abort on purge failure, memory/file/profile-image cleanup, and `CleanupIntegrationTests` + post-purge `SimilaritySearcher.search()` passing. |
| MBF-002 | **FIXED / VERIFIED** | No hardcoded `SECRET_KEY` or MySQL password in `HEAD`; env-driven `DEBUG`, `ALLOWED_HOSTS`, `SECRET_KEY`, and strict required MySQL env vars (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` — user's strict check preserved); persisted desktop `secret_key`; `.env.example` & `README.md` secret rotation docs. |
| MBF-003 | **VERIFIED** | Legacy `/api/chat/` removed (`f6b45fe`); stale `apps/chat/__pycache__/` deleted; anonymous POST, authenticated POST, and authenticated GET return HTTP 404. |
| MBF-004 | **FIXED / VERIFIED** | `FAISSStore`, `VectorIndexer`, `IndexLoader`, `migrate_embeddings.py`, `CleanupService`, `_documents_for_chat`, and `LongTermMemory` all resolve from `settings.VECTORSTORE_DIR` via `get_vectorstore_path()`. |
| F-01 | **FIXED / VERIFIED** | Atomic `os.replace` rollback + `fsync_path()` (`"r+b"` Windows fix), `is_relative_to(MEDIA_ROOT)` guard + HTTP 500 on unlink `OSError`, `user.delete()` before `logout()` inside `transaction.atomic()`, unique temp files + `raise_on_error=True` on memory cleanup. |
| F-02 | **BLOCKED** | Historical credentials remain in Git history (19 commits with old MySQL password; 4 baseline commits with old `django-insecure-` key). History rewrite / force-push is **not approved** and was NOT executed. Safe credential-rotation checklist provided. |
| N-01 | **FIXED / VERIFIED** | `_collect_scoped_filenames()` gathers safe basenames from FAISS metadata so `delete_chat` and `delete_document` remove prior-session files as well as active-session files. |
| N-02 | **FIXED / VERIFIED** | Zero-dependency reentrant process + OS file lock (`apps/RAG/vectorstore/locking.py`) wraps `CleanupService.purge_vectors`, `VectorIndexer` (reload-in-lock + atomic persist), and `LongTermMemory`. 5-thread concurrent add+purge test passes (`5 == 5`). |
| N-03 | **FIXED / VERIFIED** | `load_dotenv(BASE_DIR / ".env")`, fail-closed `DEBUG` default (`DESKTOP_MODE`), required MySQL env vars (user's stricter check preserved), desktop `secret_key` fallback warning log. |
| N-04 | **FIXED / VERIFIED** | `get_index_loader()` in `apps/RAG/retrieval/loader.py` now compares resolved `index_path`, `metadata_path`, and `dimension` and retargets `IndexLoader._instance` when `VECTORSTORE_DIR` changes. Verified by `test_get_index_loader_retargets_when_vectorstore_dir_changes`. |
| N-05 | **FIXED / VERIFIED** | Targeted regression tests added across `SecuritySettingsTests` (8 tests), `PasswordResetLinkTests` (1 test), `CleanupIntegrationTests` (19 tests), and `RetrievalUnitTests` (including `test_get_index_loader_retargets_when_vectorstore_dir_changes`). |
| N-06 | **FIXED / VERIFIED** | `forgot_view` (`apps/accounts/views.py`) now builds reset links using `request.build_absolute_uri(reverse("reset", ...))` instead of hardcoded `http://127.0.0.1:8000/`. Verified by `PasswordResetLinkTests`. Stale untracked `apps/chat/__pycache__/` and empty `apps/chat/` directory removed. |
| MBF-022 / MBF-023 / MBF-024 / MBF-018 | **DEFERRED** | Packaged desktop exe, live MySQL migrations, live SMTP delivery, and live Ollama grounded RAG remain scheduled for their respective phases (Phase 2 / Phase 4). |

---

## Phase 1 Audit Regression Fixes (2026-12-29)

All requested High-severity regressions (**F-01, N-01, N-02, N-03**) and targeted regression tests (**N-05**) were fixed via TDD (tests written and verified failing before implementation). **F-02 (Git history scrubbing) was intentionally NOT executed** per instructions.

| Finding | Status | Files Modified / Added | Summary & Evidence |
|---|---|---|---|
| **F-01**: Atomic rollback, post-FAISS error handling, path traversal, account delete order | **FIXED** | `apps/workspace/services/cleanup_service.py`, `apps/RAG/vectorstore/locking.py` (new), `apps/RAG/memory/long_term.py`, `apps/workspace/services/upload_service.py`, `apps/workspace/views.py` | Replaced non-atomic rollback copy with `fsync_path()` + `os.replace(backup_index, index_path)` (logging `CRITICAL` if rollback itself fails). Added `is_relative_to(MEDIA_ROOT)` traversal guard and `disk_error: True` (HTTP 500) to `UploadService.remove_file` / `views.remove_file`. Moved `user.delete()` inside `transaction.atomic()` before `logout(request)` in `delete_account`. Switched `LongTermMemory._save_memories()` to unique temp file + `fsync` + `os.replace()` and added `raise_on_error=True` propagation into `CleanupError`. |
| **N-01**: Previous-session uploads on single-chat delete & remove | **FIXED** | `apps/workspace/services/cleanup_service.py` | Added `_collect_scoped_filenames()` to gather safe basenames from matching FAISS metadata rows before purging; `delete_chat` now deletes both active-session files and prior-session disk files under `MEDIA_ROOT/uploads/<user_id>/`, and `delete_document` supports deleting documents tracked only in FAISS metadata. |
| **N-02**: Thread/process locking on FAISS & memory stores + atomic `VectorIndexer` | **FIXED** | `apps/RAG/vectorstore/locking.py` (new), `apps/RAG/vectorstore/index.py`, `apps/workspace/services/cleanup_service.py`, `apps/RAG/memory/long_term.py` | Added zero-dependency reentrant process + OS file lock (`msvcrt.locking` on Windows / `fcntl.flock` on POSIX). Wrapped `CleanupService.purge_vectors`, `VectorIndexer.add_embedding`/`add_embeddings`/`save_metadata` (reloading latest index inside lock + atomic temp/replace/rollback), and `LongTermMemory` read-modify-write methods. Fixed Windows `os.fsync()` descriptor mode (`"r+b"`). Previously, 5 concurrent worker threads lost 4/5 writes (`1 != 5`); now all 5 contiguous vectors persist cleanly (`5 == 5`). |
| **N-03**: Fail-closed `DEBUG` default, `BASE_DIR/.env`, `DB_PASSWORD`, key-fallback warning | **FIXED** | `uniRAG/settings.py` | Loaded `load_dotenv(BASE_DIR / ".env")` regardless of CWD; changed `DEBUG` default to `DESKTOP_MODE` (fails closed to `False` outside desktop mode); required `DB_PASSWORD` when `not DESKTOP_MODE and not DEBUG`; logged a `WARNING` on `uniRAG.settings` if desktop `secret_key` cannot be persisted. |
| **N-05**: Targeted regression tests | **FIXED** | `apps/accounts/tests.py`, `apps/workspace/tests.py` | Added 4 `SecuritySettingsTests` and 9 `CleanupIntegrationTests` (13 new tests total: rollback on metadata replace failure, cross-session delete_chat/delete_document, HTTP 500 on unlink failure, path-traversal block, delete_account keeping session alive on DB failure, memory clear write failure -> `CleanupError`, 5-thread concurrent add+purge, post-purge `SimilaritySearcher.search()`). |
| **F-02**: Historical secrets in Git history | **OPEN (NOT EXECUTED)** | — | Scrubbing NOT approved. 19 commits contain historical MySQL password and 4 baseline commits contain historical `django-insecure-` key. Requires credential rotation and coordinated `git filter-repo`/BFG decision by repo maintainers. |

### Post-Fix Verification (2026-12-29)

- **RED phase:** `SecuritySettingsTests` + `CleanupIntegrationTests` (27 tests) -> **10 failures, 2 errors** (including real multi-threaded lost-write bug `1 != 5` and real path-traversal unlink before `session.modified` error).
- **GREEN phase (full suite):** `UNIRAG_DESKTOP=1 .venv\Scripts\python.exe manage.py test apps.RAG.tests apps.RAG.test_table_analysis apps.workspace.tests apps.accounts.tests -v 2` -> **129 tests in 27.081s, OK (exit 0)**.
- **Note on remaining residual risks:** Cross-file crash between the two `os.replace()` calls (without a persistent WAL/journal) and post-FAISS disk/DB failures still cannot share a single OS transaction across filesystem + SQLite/MySQL; packaged desktop exe (`MBF-022`), live MySQL (`MBF-023`), SMTP (`MBF-024`), and live Ollama RAG (`MBF-018`) remain untested.

---

## Independent Code Review — Phase 1 (2026-12-29)

Fresh test suite verification: `UNIRAG_DESKTOP=1 .venv\Scripts\python.exe manage.py test apps.RAG.tests apps.RAG.test_table_analysis apps.workspace.tests apps.accounts.tests -v 2` -> **116 tests in 18.675s, OK (exit 0)**.

| Area | Status | Severity | Evidence & File Paths | Recommended Action |
|---|---|---|---|---|
| MBF-001: Contiguous FAISS ID re-indexing | PASS | — | `apps/workspace/services/cleanup_service.py:131-138` sorts surviving IDs and re-keys metadata `0..N-1`; verified with `VectorIndexer` append in `CleanupIntegrationTests`. | Add an E2E `SimilaritySearcher.search()` test after purging vector `0`. |
| MBF-001: User/chat isolation during cleanup | PASS | — | `apps/workspace/services/cleanup_service.py:120-129`; `apps/RAG/memory/long_term.py:228-248`. Other users/chats stay intact across DB, disk, FAISS, and memory. | Keep enforced in future changes. |
| MBF-001: Abort before DB/file/session delete on vector purge error | PASS | — | `apps/workspace/services/cleanup_service.py:272-357`; `apps/workspace/views.py:195-204,655-670,910-926,942-955,1073-1079`. Corrupt/missing-nonempty metadata raises `CleanupError` -> HTTP 500 JSON. | Keep; extend handling to post-FAISS failures (see below). |
| MBF-001: Rollback & partial-data-loss risk after FAISS replace | **FAIL** | **High** | `cleanup_service.py:169-174` rolls back `index.faiss` via non-atomic `shutil.copy2` with no `fsync` or crash journal. If disk unlink / profile delete / DB delete fails *after* `purge_vectors`, vectors are already permanently gone. `views.py:668-669` calls `logout(request)` before `user.delete()` outside a transaction. `views.py:212` returns HTTP **404** when `UploadService.remove_file` fails to unlink on disk. `UploadService.remove_file` (`upload_service.py:197`) lacks the `is_relative_to(MEDIA_ROOT)` guard. `long_term.py:275-283` uses a hardcoded `.with_suffix(".tmp")` and swallows `OSError`. | Use atomic `os.replace` rollback + `fsync`, move `user.delete()` before `logout()`, return 500 on disk unlink errors in `remove_file`, add `is_relative_to(MEDIA_ROOT)` to `UploadService.remove_file`, use unique temp files in `LongTermMemory._save_memories()` and surface `OSError` on cleanup. |
| MBF-001: Previous-session uploads on single-chat delete/remove | **NEEDS IMPROVEMENT** | **High** | `cleanup_service.py:259-285` only removes disk files listed in the *active* `request.session["uploaded_files"]`. Files from earlier sessions / >`SESSION_UPLOAD_LIMIT` stay orphaned on disk on `delete_chat`, and `delete_document` returns 404 for docs restored from FAISS metadata. | Collect target `filename` values from matching FAISS metadata rows before purging so single-chat delete/remove cleans disk files even across sessions. |
| MBF-001 / MBF-004: Concurrency / file locking on FAISS & memory | **NEEDS IMPROVEMENT** | **High** | No thread or process lock protects `index.faiss`, `metadata.json`, or `long_term_memory.json` across `cleanup_service.py`, `apps/RAG/vectorstore/index.py`, `faiss_store.py`, and `long_term.py`, even though Waitress runs `threads=4` (`desktop.py:55`). `VectorIndexer.add_embeddings` (`index.py:158-167`) also writes index and metadata non-atomically. | Add a shared reentrant process/file lock around all vectorstore read-modify-write and memory mutations, plus atomic temp-file writes in `VectorIndexer`. |
| MBF-002: Hardcoded secrets removed from HEAD | PASS | — | `uniRAG/settings.py` has no hardcoded `SECRET_KEY` or MySQL password; `.env.example` contains placeholders only; verified `ImproperlyConfigured` when `UNIRAG_DESKTOP=0`, `DJANGO_DEBUG=false`, and key missing. | Keep enforced with a CI/pre-commit secret scan. |
| MBF-002: Historical secrets in Git history | **FAIL** | **High** | `git log --all -S "root@2026" --oneline` matched 19 commits; `git log --all -S "django-insecure-" --oneline` matched 4 baseline checkpoint commits. | Rotate MySQL password and Django `SECRET_KEY` everywhere; scrub history with `git filter-repo` if repo is shared/public. |
| MBF-002: `DEBUG` defaults to `True` & silent fallbacks | **NEEDS IMPROVEMENT** | **High** | `uniRAG/settings.py:89` defaults `DEBUG` to `True` if `DJANGO_DEBUG` is unset, bypassing the `ImproperlyConfigured` secret-key check in production misconfigs (`line 98-99`). `settings.py:169` defaults `DB_PASSWORD` to `""`. `settings.py:56-57` silently falls back to an ephemeral key on desktop `OSError`. `settings.py:22` calls `load_dotenv()` without `BASE_DIR / ".env"`. | Default `DJANGO_DEBUG` to `False` outside desktop mode (or require explicit dev flag), load `load_dotenv(BASE_DIR / ".env")`, warn loudly on desktop key I/O fallback, and require `DB_PASSWORD` when `DEBUG=False`. |
| MBF-002: Hardcoded reset-link host (Phase 4 adjacency) | **NEEDS IMPROVEMENT** | **Low** | `apps/accounts/views.py:194-197` hardcodes `http://127.0.0.1:8000/`. | Track under MBF-024 (use `request.build_absolute_uri`). |
| MBF-003: `/api/chat/` removed & returns 404 | PASS | — | Removed from `uniRAG/urls.py` and `INSTALLED_APPS`; grep found no active route. Anonymous POST, authenticated POST, and authenticated GET return 404. | Remove leftover empty untracked `apps/chat/__pycache__/` locally. |
| MBF-004: `VECTORSTORE_DIR` path consistency | PASS | — | `FAISSStore`, `VectorIndexer`, `IndexLoader`, `migrate_embeddings.py`, `CleanupService`, `_documents_for_chat`, and `LongTermMemory` all use `get_vectorstore_path()`. Only the non-desktop default remains in `uniRAG/settings.py:82`. | Keep all future storage modules reading `get_vectorstore_path()`. |
| MBF-004: `IndexLoader._instance` caches old dir path | **NEEDS IMPROVEMENT** | **Medium** | `apps/RAG/retrieval/loader.py:201-217` returns cached `_instance` even if `settings.VECTORSTORE_DIR` changes in-process. | Re-create or re-target singleton when configured `VECTORSTORE_DIR` differs from `self.index_path.parent`. |
| Phase 1 test coverage gaps | **NEEDS IMPROVEMENT** | **Medium** | Missing tests for: rollback failure during second `os.replace`, threaded concurrent write+purge, cross-session single-chat file deletion, `delete_account` when `user.delete()` fails, `delete_document` disk unlink failure, `LongTermMemory._save_memories()` `OSError`, `load_dotenv(BASE_DIR / ".env")`, and post-purge `SimilaritySearcher.search()`. | Add targeted regression tests alongside each critical fix. |
| Packaged desktop executable (`dist/UniRAG/UniRAG.exe`) | **NOT TESTED** | **High** | `desktop.py` / `UniRAG.spec` not launched; `LOCALAPPDATA` persistence, `secret_key` creation, and Waitress runtime unverified. | Track under MBF-022 before release. |
| Live MySQL mode / SMTP / Ollama RAG post-cleanup | **NOT TESTED** | **High** | Tests ran on desktop SQLite with mocked/seeded vectors. | Track under MBF-023, MBF-024, MBF-018. |

**Release recommendation:** Do **not** label Phase 1 production-ready until the High-severity `FAIL` / `NEEDS IMPROVEMENT` findings above are resolved (or explicitly accepted as deferred risk) and the packaged desktop/MySQL smoke tests are executed.

---

## Verification Summary (Phase 1)

| Check | Command | Result |
|---|---|---|
| Full Django test suite (run 1) | `UNIRAG_DESKTOP=1 .venv\Scripts\python.exe manage.py test apps.RAG.tests apps.RAG.test_table_analysis apps.workspace.tests apps.accounts.tests -v 2` | 115/116 PASS (1 test URL name typo fixed) |
| Cleanup integration re-run | `UNIRAG_DESKTOP=1 .venv\Scripts\python.exe manage.py test apps.workspace.tests.CleanupIntegrationTests -v 2` | 10/10 PASS (effective suite 116/116 PASS) |
| System check (desktop mode) | `UNIRAG_DESKTOP=1 .venv\Scripts\python.exe manage.py check` | PASS (`0 silenced`) |
| System check (non-desktop, `DEBUG=false`) | `UNIRAG_DESKTOP=0 DJANGO_DEBUG=false ... manage.py check` | PASS (`0 silenced`) |
| Migrations check | `UNIRAG_DESKTOP=1 .venv\Scripts\python.exe manage.py makemigrations --check --dry-run` | PASS (`No changes detected`; sandbox warned it could not open LocalAppData SQLite history file) |
| CodeRabbit CLI review | `Get-Command coderabbit` | CLI availability unknown (not found in sandbox PATH); manual diff review completed instead |

---

## Phase 2 — P1 High (NOT STARTED)

- MBF-007: Handle missing/empty FAISS metadata safely — **NOT STARTED**
- MBF-005: Never mark empty or zero-chunk documents as completed — **NOT STARTED**
- MBF-006: Return distinct embedding infrastructure errors — **NOT STARTED**
- MBF-008: Sanitize PDF exceptions and prevent filesystem path leakage — **NOT STARTED**
- MBF-009: Remove hardcoded BLIP model paths — **NOT STARTED**
- MBF-018: Investigate same-chat document retrieval with newly uploaded & indexed doc — **NOT STARTED**

## Phase 3 — P2 Medium (NOT STARTED)

- MBF-010, MBF-011, MBF-012, MBF-013, MBF-014, MBF-015, MBF-016 — **NOT STARTED**

## Phase 4 — P3 and Remaining Gaps (NOT STARTED)

- MBF-019, MBF-020, MBF-017, MBF-021, MBF-022, MBF-023, MBF-024 — **NOT STARTED**
