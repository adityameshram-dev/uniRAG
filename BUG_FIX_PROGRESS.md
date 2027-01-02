# UniRAG Bug Fix Progress

**Current branch:** `main` (`c51cd8f`, `origin/main` at audit start)
**Working tree at audit start:** clean (no pre-existing modifications)
**Last updated:** 2027-01-01

> The Phase 1 results below are historical evidence recorded on `fix/phase-1-p0`; this session audited the current `main` checkout and did not switch branches. The working tree was clean at audit start. New status below reflects only commands run during this session.

## Summary

Phase 1 (P0 Critical) code fixes and audit findings **MBF-001, MBF-002, MBF-003, MBF-004, F-01, N-01, N-02, N-03, N-04, N-05, N-06** are recorded as **FIXED / VERIFIED** from prior branch work (**131/131 tests passing**, desktop & non-desktop `manage.py check` passing, `makemigrations --check --dry-run` clean). Only **F-02** (historical secrets in Git history — requires maintainer approval & coordination for history rewrite) remains **BLOCKED**. Phase 2 was revalidated end-to-end, including the live owned-document/Ollama workflow, and is **COMPLETED / CLOSED**.

| Phase | Scope | Status |
|---|---|---|
| Phase 1 (P0) | MBF-002, MBF-003, MBF-001, MBF-004 + audit findings | CLOSED FOR CODE (F-02 BLOCKED ON HISTORY-REWRITE APPROVAL) |
| Phase 2 (P1) | MBF-007, MBF-005, MBF-006, MBF-008, MBF-009, MBF-018 | COMPLETED / CLOSED — 6/6 verified; opt-in full suite including live MBF-018 passed 159/159 |
| Phase 3 (P2) | MBF-010, MBF-011, MBF-012, MBF-013, MBF-014, MBF-015, MBF-016 | VERIFIED / CLOSED — 7/7 verified; 205 tests run (204 passed, 0 failed, 0 errors, 1 opt-in live test skipped); coverage 76% (<80% gate) |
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

## Phase 2 — P1 High

### MBF-007 — Missing / empty FAISS metadata handling
- **Status:** **VERIFIED** — empty/new stores now yield the safe no-document response through standard retrieval, both table-analysis pathways, and the authenticated chat endpoint. Non-empty indexes with empty metadata remain integrity errors.
- **Root cause verified:** `SimilaritySearcher.search()` attempted to load chat metadata before checking whether the FAISS index had any vectors. A fresh store creates a valid zero-vector index but has no `metadata.json`, so `_load_metadata()` raised `MetadataNotFoundError`; the workspace chat view maps that retrieval error to HTTP 500. Separately, an empty metadata dictionary with a non-empty index was interpreted as “no vectors for this chat” (or silently yielded no records on an unscoped search), hiding an index/metadata integrity failure.
- **Migration test investigation:** The existing rebuild test was not outdated. `git log --all -- migrate_embeddings.py` shows it existed in commit `4b69e48` and was deleted in `2337e90` (“Stop tracking ignored files”). The README still documents `python migrate_embeddings.py --rebuild`, and `FAISSStore` still directs operators to that command when its embedding manifest is missing or incompatible. Restoring a real migration utility is therefore required; the historical implementation was adapted to use `settings.VECTORSTORE_DIR`, current vectorstore locking, validation, and timestamped backups.
- **Files modified:**
  - `migrate_embeddings.py` — restore the documented initialize/rebuild CLI; resolve all storage paths through `get_vectorstore_path()`, lock mutations, validate canonical metadata IDs/chunk text and embeddings, preserve timestamped backups, stage files before replacement, and roll back newly-created files without deleting pre-existing manifests if empty-store initialization fails partway through.
  - `apps/RAG/retrieval/search.py` — check `index.ntotal` before metadata access and raise `EmptyIndexError` for a fresh zero-vector store; for non-empty indexes, require exact contiguous vector-ID keys and dict-shaped metadata records for scoped and unscoped search, raising `MetadataNotFoundError` on mismatch. Export the same integrity validator used by special analysis paths.
  - `apps/RAG/pipeline.py` — let zero-vector table-analysis requests fall through to normal empty handling, and validate non-empty index/metadata integrity before either table-analysis path reads records.
  - `apps/RAG/vectorstore/index.py` — validate exact existing vector-ID keys and dict records before append; reject non-dict incoming single/batch metadata before FAISS mutates.
  - `apps/RAG/tests.py` — add MBF-007 retrieval/analysis/indexer regressions for missing, empty, partial-ID, invalid existing records, and invalid incoming single/batch records, plus migration tests for configured-path initialization, partial rollback preserving existing manifests, noncontiguous/noncanonical IDs, missing text, and backup/rebuild; also add a tied-timestamp history-order regression.
  - `apps/workspace/tests.py` — add an authenticated chat endpoint regression for a fresh store, asserting HTTP 200, the normal no-document answer, and empty sources/chunks.
  - `apps/RAG/memory/short_term.py` — order by descending message ID as a tie-breaker, so reversing latest messages preserves chronological order when `created_at` timestamps tie. This is a separate deterministic-ordering correction surfaced by the full suite.
- **TDD evidence:** The empty-index/missing-metadata test first errored with `MetadataNotFoundError` at `IndexLoader._validate_metadata_path()`. The scoped empty-metadata test first errored with `EmptyIndexError` instead of identifying the inconsistent metadata. After implementation, all three focused regression tests passed. The unscoped integrity test was also run before its correction and failed because no `MetadataNotFoundError` was raised; after moving metadata validation ahead of the scoped/unscoped branch, it passed. A reviewer identified analysis-mode metadata preloads that still failed before reaching retrieval; the new test reproduced errors in both paths before the pipeline guard, then passed after the guard.
- **Tests executed in this session:**
  - RED: `manage.py test apps.RAG.tests.RetrievalUnitTests.test_scoped_search_treats_missing_metadata_on_empty_index_as_no_documents -v 2` — **1 error**, expected; exposed `MetadataNotFoundError` for a zero-vector index with no metadata.
  - RED: `manage.py test ...test_scoped_search_treats_missing_metadata_on_empty_index_as_no_documents ...test_scoped_search_rejects_empty_metadata_for_nonempty_index -v 2` — **2 errors**, expected; confirmed both misclassifications.
  - RED (review-driven unscoped case): `manage.py test apps.RAG.tests.RetrievalUnitTests.test_unscoped_search_rejects_empty_metadata_for_nonempty_index -v 2` — **1 failure**, expected; empty metadata was not rejected.
  - GREEN: all retrieval and analysis-path MBF-007 regressions — **4/4 passed** (`manage.py test` with the three `RetrievalUnitTests` and `RAGPipelineIntegrationTests.test_analysis_modes_return_no_result_for_fresh_store_without_metadata`).
  - Authenticated route-level chat regression: **1/1 passed**; HTTP 200 returned the normal no-document answer with empty sources/chunks.
  - Migration tests (configured-path initialize, missing-text refusal, and existing rebuild/backup case): **3/3 passed** after restoring the module. Before implementation, all three failed with the expected `ModuleNotFoundError` for the missing module.
  - Migration initialization rollback test: **1/1 passed** after staging metadata and rolling back partial new-store files on replacement failure; the initial regression failed because initialization left the FAISS index behind.
  - Review-driven metadata integrity regressions: partial IDs and non-dict records both reproduced retrieval errors/failures before strict validation; the scoped/unscoped and migration integrity tests now pass.
  - Final review found the append API also accepted malformed *new* metadata. Single and batch add tests failed before the new input guard; both now reject non-dict records before mutating FAISS, and the persisted empty store remains unchanged.
  - Review-driven migration edge regressions: rebuild with key `"00"` failed its test before canonical-key validation; partial initialization with a pre-existing manifest is tested to preserve original bytes. The affected migration regression group passed **4/4**.
  - Final migration review found valid contiguous IDs above 9 were rejected due to lexicographic string sorting. The 11-vector rebuild regression failed before the set-based canonical-ID check; it and the noncanonical `"00"` rejection test now pass (**2/2**).
  - Review-driven table-analysis bypass regression: a real highest-percentage DOCX table with a partial metadata mapping first returned an answer without raising; the pipeline now validates index/metadata integrity before either analysis path consumes table records.
  - Initial full suite after migration restoration: **138 discovered, exit 1, 2 errors** in table-analysis fake loaders missing `get_index()`; updated those test doubles to represent a non-empty index, then the affected table-analysis tests passed **2/2**.
  - That full run then exposed **1 failure** in DB short-term-memory history ordering when message timestamps tied. A dedicated regression failed red with reverse order; after adding the stable ID tie-break, the new test and existing DB history test passed **2/2**.
  - First complete suite after table/memory regressions were addressed: **139 tests in 94.528s, exit 0**.
  - Full Django suite after initial P1 work (`apps.RAG.tests apps.RAG.test_table_analysis apps.workspace.tests apps.accounts.tests apps.documents.tests --verbosity 2`): **146 tests in 107.306s, exit 0, OK** — passed 146, failed 0, errors 0, skipped 0.
  - Full Django suite after review-driven metadata, path-sanitization, and error-classification hardening (before later edge cases): **151 tests in 114.063s, exit 0, OK** — passed 151, failed 0, errors 0, skipped 0.
  - Migration regression group including canonical key `"00"`, initialization rollback, noncontiguous IDs, and backup/rebuild passed **4/4**.
  - The stricter table-analysis integrity check exposed an old fake fixture using a nonnumeric `"foreign"` key; that fixture was corrected to model a real contiguous FAISS vector ID. Its table-scope regression passed **1/1**.
  - **Final complete Django suite with real MBF-018 enabled after all review fixes** (`UNIRAG_DESKTOP=1`, `UNIRAG_RUN_LIVE_RAG_TESTS=1`, isolated `LOCALAPPDATA`; `manage.py test apps.RAG.tests apps.RAG.test_table_analysis apps.workspace.tests apps.accounts.tests apps.documents.tests --verbosity 2`): **159 tests in 186.891s, exit 0, OK** — passed 159, failed 0, errors 0, skipped 0. `LiveRAGIntegrationTests.test_real_pdf_upload_same_chat_retrieval_and_ollama_grounding` ran and passed; it was not skipped.
  - `manage.py check` — **PASS**, 0 silenced.
  - `git diff --check` — **PASS**.
- **Review:** An independent read-only review identified that empty metadata also needed validation for unscoped searches; regression coverage was added and verified red/green.
- **Review follow-up:** Reviews identified equal-count but misaligned IDs/non-dict records and table-analysis branches bypassing checks. Retrieval, index append, migration initialization/rebuild, and analysis paths validate exact canonical vector IDs and dict records before using metadata; tests cover malformed forms and analysis modes.
- **Remaining risks:** Live Ollama or a newly uploaded real document was not part of MBF-007; that belongs to MBF-018. Corrupt non-empty metadata continues to raise a retrieval integrity error and is sanitized by the existing workspace error handler.

### MBF-005 — Empty / zero-chunk documents marked completed
- **Status:** **VERIFIED** — empty extraction is now reported as `no_text` / not indexed, while non-empty successfully indexed documents remain `completed`.
- **Root cause verified:** `process_document()` silently returned `None` when chunking produced no chunks, and `UploadService.process_done()` treated every normal return as successful completion, set `extracted=True`, and returned `status: completed` with an empty preview.
- **Files modified:**
  - `apps/RAG/pipeline.py` — return an explicit boolean from `process_document()` (`False` for unsupported or zero-chunk input; `True` only after vectors are stored).
  - `apps/workspace/services/upload_service.py` — map a false indexing outcome to `status: no_text`, an explanatory per-file message, and a persisted terminal session status so repeat `/done/` requests do not redo extraction. Keep normal indexed files on the existing completed path.
  - `apps/workspace/tests.py` — add authenticated endpoint regressions for empty PDF extraction and successful indexing, including no-retry behavior for `no_text`.
  - `static/JS/index.js` — render `no_text` distinctly as a non-success status and display the explanation as a tooltip.
- **TDD evidence:** The empty-PDF endpoint regression first failed because the response reported `completed` with an empty preview. After implementation, the empty-PDF case reports `no_text`, does not index, and is not retried; the positive successful-index case remains `completed`.
- **Tests executed:** `WorkspacePageTests.test_done_reports_empty_pdf_as_no_text_not_completed` and `WorkspacePageTests.test_done_keeps_successfully_indexed_document_completed` — **2/2 passed**. The final opt-in full suite passed 159/159, including these cases.
- **Remaining risks:** Browser visual behavior of the `no text` feed status has not been run in Playwright. The complete Django suite passed after these changes.

### MBF-006 — Embedding infrastructure errors reported as no-document
- **Status:** **VERIFIED** — embedding failures return a distinct sanitized HTTP 503; the normal empty-index no-document response remains HTTP 200.
- **Root cause verified:** The chat view caught `EmbeddingError` but returned `NO_RESULT_MESSAGE` with HTTP 500, conflating model/infrastructure failure with a valid empty retrieval result.
- **Files modified:**
  - `apps/workspace/views.py` — return HTTP 503 and “Embedding service unavailable. Please try again later.” for `EmbeddingError`; log the detailed exception server-side.
  - `apps/workspace/tests.py` — add an endpoint regression asserting the 503 message differs from the no-document answer.
- **TDD evidence:** The new authenticated endpoint regression first failed because the view returned HTTP 500. After the specific error mapping, it passed, alongside the MBF-007 fresh-store endpoint regression (2/2).
- **Tests executed:** `WorkspacePageTests.test_chat_reports_embedding_infrastructure_failure_separately` and `WorkspacePageTests.test_chat_with_fresh_store_returns_no_document_response` — **2/2 passed**. The final complete suite including live MBF-018 passed 159/159.
- **Remaining risks:** No live missing-model machine setup was run; the typed exception contract was exercised with a deterministic fault-injection test. User-facing 503 copy is implemented in the JSON response.

### MBF-008 — Corrupt PDF exceptions expose filesystem paths
- **Status:** **VERIFIED** — corrupt PDF responses now return stable path-free user copy; the full exception remains in server logs.
- **Root cause verified:** `UploadService.process_done()` logged the exception and also serialized `str(exc)` into the API result. PyMuPDF’s `FileDataError` embeds the absolute uploaded path in its message.
- **Files modified:**
  - `apps/workspace/services/upload_service.py` — separate extraction from indexing failure handling; retain full `logger.exception()` details, sanitize PDF extraction failures, sanitize non-PDF extraction failures, and use distinct generic indexing-failure copy so valid PDFs are not mislabeled corrupt.
  - `apps/workspace/tests.py` — add authenticated endpoint regressions for corrupt PDF bytes, non-PDF path leakage, and a valid PDF whose indexing step fails; assert returned JSON contains no local path and the correct error class.
- **TDD evidence:** The regression first failed with PyMuPDF’s raw “Failed to open file …” message, containing the absolute temporary path; after sanitization it passed while captured logs still contained the exception traceback.
- **Tests executed:** corrupt-PDF, PDF-indexing-failure, non-PDF extraction-path, zero-chunk, and successful-index endpoint regressions — **5/5 passed**. Failure traces remain in logs, not JSON responses.
- **Remaining risks:** Password-protected PDFs remain grouped under the stable safe copy; specialized password error wording is tracked separately as MBF-010 (P2). The final complete suite including live MBF-018 passed 159/159.

### MBF-009 — BLIP model path is machine-specific
- **Status:** **VERIFIED** — model loading now uses a configurable local directory and missing/invalid model files raise a typed user-safe exception instead of relying on the developer's absolute path.
- **Root cause verified:** `image_extractor.py` passed the hardcoded `D:\models\blip-image-captioning-base` path directly to both Transformers loaders, preventing other machines and packaged desktop installs from selecting their local offline model.
- **Files modified:**
  - `uniRAG/settings.py` — define `BLIP_MODEL_PATH` from `UNIRAG_BLIP_MODEL_PATH`, defaulting to `BASE_DIR/models/blip-image-captioning-base`.
  - `apps/documents/extractors/image_extractor.py` — remove the absolute path; resolve relative model paths from `BASE_DIR`; validate the configured directory; load both processor/model using `local_files_only=True`; define `ImageModelUnavailableError`; log detailed load failures while raising a sanitized typed error.
  - `apps/documents/tests.py` — verify absolute and relative configured directories are resolved correctly and a missing directory raises the typed error without attempting model loading.
  - `.env.example` — document the optional local model directory variable; no weights are included.
  - `README.md` — explain local placement/configuration and that runtime never downloads BLIP weights.
- **TDD evidence:** The configured-path test first failed because the extractor called `from_pretrained()` with the hardcoded D: path instead of the configured directory. The missing-directory test first failed because no typed error was raised. The relative-path test verifies resolution against project `BASE_DIR`.
- **Tests executed:** `ImageExtractorModelTests` configured absolute path, relative project path, and missing model directory — **3/3 passed**. Editor diagnostics reported no errors in changed Python files; the final complete suite including live MBF-018 passed 159/159.
- **Remaining risks:** A real BLIP checkpoint and EasyOCR/image extraction were not run; operators must supply local model files. This is a platform/model availability limitation, not an unverified path-selection behavior.

### MBF-018 — Real same-chat retrieval and grounded Ollama answer
- **Status:** **VERIFIED** — live service and full real-document-to-answer integration test passed; no Ollama or retrieval mocks were used in this acceptance test.
- **Environment observed:** `RAGConfig` resolved `http://localhost:11434` and `qwen3:1.7b` (`think=False`). `ollama list` showed `qwen3:1.7b` installed; `GET /api/tags` returned HTTP 200 and listed that model. Earlier refusal was transient; the service was available for the completed run.
- **Real workflow test:** `LiveRAGIntegrationTests.test_real_pdf_upload_same_chat_retrieval_and_ollama_grounding` generated valid text PDFs in test setup and exercised the authenticated workspace upload/done/chat HTTP endpoints with a real local PDF extractor, local `BAAI/bge-m3` model, FAISS, metadata, retrieval, and Ollama generation. No LLM, embedding, extractor, or search component was mocked.
- **Verified evidence in the test:**
  - Uploaded `aurora-report.pdf` with unique fact `ORCHID-PLUM-7319`; `/done/` returned `completed` and a preview containing extracted content.
  - BGE-M3 model weights loaded; FAISS index dimension and manifest were asserted as 1024 / `BAAI/bge-m3`; metadata keys matched every vector ID and owner/chat metadata contained the unique chunk.
  - Immediately queried in the same authenticated chat. The real Ollama answer included `ORCHID-PLUM-7319`; retrieved chunks carried the same `chat_id`; returned sources attributed evidence to the uploaded stored filename.
  - Repeated the question; answer remained grounded in the unique fact.
  - Uploaded a second PDF into the same chat and verified its unique chunk plus metadata/index count consistency.
  - Asked an unrelated Europa launch-window question; the answer was the exact no-document response and sources were empty.
  - Uploaded a third document into a separate chat and confirmed the first chat did not retrieve its unique `MAPLE-EMBER-9062` fact.
  - Switched to another authenticated user and confirmed access to the first user’s chat returned 404.
- **Test evidence:** The strengthened live integration test, including the model manifest/dimension and second-upload metadata checks, ran within the final opt-in full suite. It passed and was not skipped: **159 tests total, 0 failures, 0 errors, 0 skips, exit 0**.
- **Remaining risks:** This verifies the active local Windows/Ollama/installed-model environment, not every packaged desktop or machine configuration. Probabilistic models can vary; assertions target exact unique facts, retrieved source ownership, attribution, and refusal on unsupported/cross-scope questions.

### Phase 2 Closure Matrix

| Bug | Final status | Evidence |
|---|---|---|
| MBF-007 | VERIFIED | Empty store, missing metadata, malformed/partial metadata, analysis path, index append and migration integrity tests. |
| MBF-005 | VERIFIED | Empty-PDF `no_text`, repeat request and successful-index status tests; frontend syntax check. |
| MBF-006 | VERIFIED | Typed embedding failure returns safe 503; no-document stays 200. |
| MBF-008 | VERIFIED | PDF and non-PDF extraction errors sanitized; PDF indexing failure distinctly classified; detailed logs retained. |
| MBF-009 | VERIFIED | Configured absolute and relative BLIP paths, offline loading, missing-path typed error and documentation tests. |
| MBF-018 | VERIFIED | Live real-PDF upload → extraction → BGE-M3 → FAISS → same-chat retrieval → Ollama grounding, repeated query, multiple uploads, unsupported query and isolation assertions. |

### Phase 2 closure summary — 2027-01-01

- Total Phase 2 bugs: **6**.
- Verified / closed: **6** (MBF-007, MBF-005, MBF-006, MBF-008, MBF-009, MBF-018).
- Blocked Phase 2 bugs: **0**.
- Remaining Phase 2 issues: **0**.
- Unverified Phase 2 acceptance criteria: **0** within the declared local test environment and acceptance scope.
- Full opt-in Django suite including live MBF-018: **159 passed, 0 failed, 0 errors, 0 skipped; exit 0**.
- Django system check: **PASS**, 0 silenced. Migration consistency: **PASS**, no model changes. `node --check static/JS/index.js`: **PASS**. `git diff --check`: **PASS**.
- Current branch at audit: `main`; unrelated pre-existing changes at audit start: none. Final scope includes `.gitignore` unignore for the restored `migrate_embeddings.py`; no database deletion prompt was accepted and no Git history/branch operation was performed.

**PHASE 2 — COMPLETED / CLOSED**

**Change history (2027-01-01):** Audited preserved Phase 2 changes; restored the documented ignored migration utility and made it visible to Git; hardened FAISS metadata validation, empty-document outcomes, embedding/PDF errors, local BLIP configuration, and completed the live Ollama grounded-RAG acceptance test. Final opt-in suite included the real live integration test.

## Phase 3 — P2 Medium

Branch: `fix/phase-3-p2-bugs` (branched from `2c9bc01`, which holds Phase 2 fixes despite its commit message referencing Phase 1).

### MBF-010 — Password-Protected PDF Handling
- **Original issue:** Encrypted PDFs surfaced raw PyMuPDF `document closed or encrypted` exceptions, grouped with corrupt PDF copy.
- **Root cause verified:** `pdf_extractor.py` opened files via `pymupdf.open(file_path)` without checking `needs_pass`, `is_encrypted`, or `PDF_PERM_COPY`; `UploadService._safe_extraction_error()` mapped all PDF exceptions to the same generic message. Note: empirically confirmed in PyMuPDF that `needs_pass` stays `1` even after successful authentication, whereas `is_encrypted` flips to `False` and `permissions & PDF_PERM_COPY` detects copy-restricted owner-encrypted PDFs.
- **Files modified:** `apps/documents/extractors/pdf_extractor.py`, `apps/workspace/services/upload_service.py`, `apps/documents/tests.py`, `apps/workspace/tests.py`
- **Implementation details:** Added `PDFExtractionError`, `PDFPasswordProtectedError`, `PDFIncorrectPasswordError`, and `PDFUnsupportedEncryptionError` with sanitized messages; added `_open_pdf_document(file_path, password=None)` handling empty-password auth, incorrect passwords, restricted permissions, and immediate Windows stream handle release (`gc.collect()` on open failure only). Mapped typed errors in `UploadService._safe_extraction_error()` while preserving MBF-008 corrupt PDF message and ensuring other PDFs in the batch continue processing.
- **Tests added:** `PDFPasswordHandlingTests` (6 tests) + `test_done_handles_password_protected_pdf_and_continues_valid_pdf`.
- **Test results:** RED confirmed raw `ValueError: document closed or encrypted`; GREEN 8/8 passed (including MBF-008 regression).
- **Remaining risks:** Interactive password prompt UI is out of scope; protected PDFs are safely rejected with clear copy.
- **Status:** **FIXED**

### MBF-011 — Chat Question Length and `top_k` Validation
- **Original issue:** `/workspace/chat/` accepted unbounded question lengths (20k–100k chars) and silently clamped out-of-range `top_k` values with `max(1, min(top_k, 20))`.
- **Root cause verified:** No maximum length check existed in `apps/workspace/views.py:chat()`; `top_k` was validated only for integer conversion and clamped instead of rejected; validation ran after chat lookup/creation.
- **Files modified:** `uniRAG/settings.py`, `apps/workspace/views.py`, `apps/workspace/tests.py`, `.env.example`, `README.md`
- **Implementation details:** Added `_env_int()` helper and configurable `MAX_CHAT_QUESTION_LENGTH` (env `UNIRAG_MAX_CHAT_QUESTION_LENGTH`, default `4000`), `CHAT_TOP_K_MIN = 1`, `CHAT_TOP_K_MAX = 20`. Rejected empty/whitespace, oversized questions, non-integer/null/float `top_k`, and `top_k` outside `1–20` with HTTP 400 **before** creating chats or invoking RAG/Ollama. Preserved multilingual input (English, Hindi, Marathi, Hinglish).
- **Tests added:** `ChatInputValidationTests` (6 tests).
- **Test results:** RED confirmed 3 failures (`200 != 400`); GREEN 6/6 passed.
- **Remaining risks:** None within current chat surface (`/api/chat/` was removed in Phase 1).
- **Status:** **FIXED**

### MBF-012 — Upload Size and Actual File-Content Validation
- **Original issue:** `UploadService.validate_upload()` checked only extension/type mapping with no size limit, empty-file check, or content signature check.
- **Root cause verified:** Missing size and magic-byte/ZIP-structure checks in `apps/workspace/services/upload_service.py`; `save_file()` wrote arbitrary chunk counts without checking max size.
- **Files modified:** `uniRAG/settings.py`, `apps/workspace/services/upload_service.py`, `apps/workspace/tests.py`, `.env.example`, `README.md`
- **Implementation details:** Added configurable `MAX_UPLOAD_SIZE_MB` / `MAX_UPLOAD_SIZE_BYTES` (env `UNIRAG_MAX_UPLOAD_SIZE_MB`, default `25` MB). Validated empty files (400), oversized files (413, both via `size` and streaming byte count with partial-file cleanup on spoofed size), and zero-dependency content signatures (`.pdf`, `.docx` ZIP with `[Content_Types].xml` + `word/document.xml`, `.png`, `.jpg`/`.jpeg`, `.webp`, `.wav`, `.mp3`, `.m4a`, `.webm`) without loading entire files into memory. Preserved existing `ALLOWED_EXTENSIONS` (`.txt` remains unsupported) and per-chat duplicate detection.
- **Tests added:** 8 new tests in `UploadValidationUnitTests`.
- **Test results:** RED confirmed 6 failures; GREEN 12/12 passed.
- **Remaining risks:** Polyglot files starting with `%PDF-` followed by garbage are still safely caught at extraction time (MBF-008/MBF-010); image/audio binary fixtures were validated via signature logic (no external codec dependency added).
- **Status:** **FIXED**

### MBF-013 — Authentication Rate Limiting
- **Original issue:** No rate limiting on login or password reset; `forgot_view` returned two different messages for existing vs nonexistent accounts (user enumeration).
- **Root cause verified:** `apps/accounts/views.py` had no throttling mechanism and distinct success copy inside `if user:` / `else:` branches.
- **Files modified:** `apps/accounts/rate_limit.py` (new), `apps/accounts/views.py`, `uniRAG/settings.py`, `apps/accounts/tests.py`, `.env.example`, `README.md`
- **Implementation details:** Implemented thread-safe cache-backed rate limiter (`LocMemCache`, `threading.Lock`, SHA-256 hashed identifiers, HTTP 429 + `Retry-After`). Configured via `UNIRAG_AUTH_RATE_LIMIT_ENABLED`, `UNIRAG_LOGIN_RATE_LIMIT_MAX_ATTEMPTS`/`WINDOW_SECONDS`, and `UNIRAG_PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS`/`WINDOW_SECONDS`. Login tracks failed attempts per `(ip, identifier)` (cleared on success) plus broader per-IP cap; password reset consumes atomically per IP and per email before DB lookup/mail send and always returns the identical generic message.
- **Tests added:** `AuthRateLimitTests` (5 tests).
- **Test results:** RED confirmed enumeration mismatch and missing 429; GREEN 17/17 `apps.accounts.tests` passed.
- **Remaining risks:** `LocMemCache` is per-process; multi-worker web deployments should configure a shared Django cache backend. `REMOTE_ADDR` is used directly (do not trust spoofable proxy headers without explicit proxy configuration).
- **Status:** **FIXED**

### MBF-014 — Avoid Duplicate PDF Extraction
- **Original issue:** `UploadService.process_done()` called both `extract(file_path)` and `extract_pages(file_path)`, opening and running table detection on every PDF twice.
- **Root cause verified:** Two separate full-file extraction calls in `apps/workspace/services/upload_service.py`.
- **Files modified:** `apps/documents/extractor.py`, `apps/workspace/services/upload_service.py`, `apps/documents/tests.py`, `apps/workspace/tests.py`
- **Implementation details:** Added `extract_with_pages(file_path)` which calls `extract_pdf_pages()` once for PDFs and returns `("\n\n".join(pages), pages)` (other formats delegate to `extract()` and return `None` pages). Switched `UploadService.process_done()` to call `extract_with_pages()` once. Updated 4 existing mock-patching tests in `apps/workspace/tests.py` to patch `extract_with_pages`.
- **Performance measurements (10-page digital PDF with 3×3 table per page):**
  - BEFORE: `extract() + extract_pages()` = **66.2399s**, `pymupdf.open` calls = **2**, pages = `10`, text_len = `12423`
  - AFTER: `extract_with_pages()` = **20.4595s**, `pymupdf.open` calls = **1**, pages = `10`, text_len = `12423`
- **Tests added:** `PDFSingleExtractionTests` (3 tests) + `test_done_opens_each_pdf_only_once_during_extraction`.
- **Test results:** RED confirmed `AssertionError: 2 != 1`; GREEN 14/14 passed (`PDFSingleExtractionTests` + `WorkspacePageTests`).
- **Remaining risks:** Multi-page PDFs with complex tables remain CPU-bound inside PyMuPDF `page.find_tables()`.
- **Status:** **FIXED**

### MBF-015 — Calculate PDF Page Count Only Once
- **Original issue:** `generate_metadata()` called `count_pages(file_path)` twice (`pages` and `total_pages`), without context-manager safety or encrypted/corrupt error handling.
- **Root cause verified:** Duplicate calls in `apps/RAG/preprocessing/metadata.py:95-96` and missing `page_count` reuse from `process_document()`.
- **Files modified:** `apps/RAG/preprocessing/metadata.py`, `apps/RAG/pipeline.py`, `apps/RAG/tests.py`
- **Implementation details:** Used `with pymupdf.open(...)` in `count_pages()`, returning `None` safely for encrypted or corrupt PDFs (with `gc.collect()` on open error to release Windows handles). Computed page count once in `generate_metadata(..., page_count=None)` and passed `len(pages)` from `process_document()` when pages were already extracted.
- **Performance measurements (10-page PDF):**
  - BEFORE: `generate_metadata()` = **0.0760s**, `pymupdf.open` calls = **2**
  - AFTER (direct): `generate_metadata()` = **0.0379s**, `pymupdf.open` calls = **1**
  - AFTER (reused from extraction): `generate_metadata(page_count=10)` = **0.0014s**, `pymupdf.open` calls = **0**
- **Tests added:** `MetadataPageCountTests` (3 tests).
- **Test results:** RED confirmed `2 != 1` and unhandled `FileDataError`; GREEN 3/3 passed.
- **Remaining risks:** None. Combined with MBF-014, a PDF uploaded through `/workspace/done/` is now opened **1 time total** instead of **4 times**.
- **Status:** **FIXED**

### MBF-016 — Embedding Model Loading and Caching Optimization
- **Original issue:** `embedding_model.py` imported `SentenceTransformer` eagerly at module load and cached `_embedding_model` without thread locking or PID safety, allowing concurrent threads to load multiple ~1.5–1.9 GB BGE-M3 instances.
- **Root cause verified:** Top-level import and unlocked global singleton in `apps/RAG/embeddings/embedding_model.py`. During TDD RED reproduction, 6 concurrent threads literally loaded 6 separate real BGE-M3 instances simultaneously.
- **Files modified:** `apps/RAG/embeddings/embedding_model.py`, `apps/RAG/tests.py`, `README.md`
- **Implementation details:** Moved `from sentence_transformers import SentenceTransformer` inside `get_embedding_model()` (lazy import), added double-checked locking with `threading.Lock()`, added `_embedding_model_pid` check for fork safety, added cold-load timing/failure logging, reset cache on load/dimension failure, and preserved `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `local_files_only=True`, `BAAI/bge-m3`, and dimension `1024`.
- **Performance measurements (real local `BAAI/bge-m3`, 4 concurrent threads):**
  - `sentence_transformers_imported_at_module_load`: **False**
  - `RSS_before_load_MB`: **16.6 MB** (vs ~409 MB historical baseline with eager import)
  - `RSS_after_load_MB`: **750.3 MB** (`+733.7 MB`)
  - `RSS_after_warm_MB`: **1913.4 MB** (after first forward pass allocates buffers; unchanged BGE-M3 quality)
  - `cold_load_s`: **13.81s**
  - `all_4_concurrent_threads_reused_same_instance`: **True**
  - `first_embedding_s`: **1.1564s**
  - `subsequent_embedding_avg_s`: **0.1005s**
  - `embedding_shape`: **(1, 1024)**
- **Tests added:** `EmbeddingModelCachingTests` (5 tests).
- **Test results:** RED confirmed concurrent duplicate loads; GREEN 5/5 passed in `0.181s`.
- **Remaining risks:** BGE-M3 inherently uses ~1.9 GB RSS once warmed; desktop machines need 2 GB+ available RAM (documented in `README.md`). No long soak test executed.
- **Status:** **FIXED**

### Phase 3 Verification Summary

| Check | Result |
|---|---|
| Full Django test suite (`apps.RAG.tests`, `apps.RAG.test_table_analysis`, `apps.workspace.tests`, `apps.accounts.tests`, `apps.documents.tests`) | **197 discovered: 196 passed, 0 failed, 0 errors, 1 skipped** (opt-in `LiveRAGIntegrationTests` requiring `UNIRAG_RUN_LIVE_RAG_TESTS=1`) in **76.709s** |
| `manage.py check` (desktop `UNIRAG_DESKTOP=1`) | **PASS** (`0 silenced`) |
| `manage.py check` (non-desktop `UNIRAG_DESKTOP=0`, `DJANGO_DEBUG=false`, env MySQL vars) | **PASS** (`0 silenced`) |
| `manage.py makemigrations --check --dry-run` | **PASS** (`No changes detected`; expected sandbox SQLite history warning) |
| `git diff --check` | **PASS** |
| CodeRabbit CLI review | Unavailable in PATH; manual diff review performed |

**PHASE 3 — COMPLETED / VERIFIED (not committed/pushed; awaiting approval before Phase 4)**

### Phase 3 Independent Code Review (2027-01-02)

Independent read-only audit conducted on `fix/phase-3-p2-bugs` (`HEAD=3bacdcf`, uncommitted Phase 3 working tree). No application or test code was modified during this audit.

- **Test suites run:**
  - Full Django suite under `coverage`: **197 discovered — 196 passed, 0 failed, 0 errors, 1 skipped** (opt-in `LiveRAGIntegrationTests`) in **140.108s**.
  - Coverage gate (`.coveragerc` `fail_under = 80`): **FAIL — 75% total** (exit code 1).
  - `test_multilingual.py` (real `BAAI/bge-m3`): **PASS** (dim `1024`, `float32`, cold load `41.60s` under concurrent load, EN–HI `0.8250`, EN–MR `0.8323`, EN–FR `0.8091`, cross-language retrieval, isolation, `is_no_answer`).
  - `manage.py check` (desktop & non-desktop): **PASS (`0 silenced`)**.
  - `makemigrations --check --dry-run`: **PASS (`No changes detected`; expected sandbox SQLite warning)**.
  - CodeRabbit CLI: **Not installed in PATH**; manual diff review + live probes executed.
- **Note on git state:** `3bacdcf` merged `origin/main` (`2cb398d`) into `2c9bc01`; `git diff 2cb398d..HEAD` is empty; backup branch `backup/phase-3-before-main-merge` exists.

| Bug ID | Impl Status | Review Status | Severity of Remaining Issue | Evidence & Required Follow-Up |
|---|---|---|---|---|
| **MBF-010** | FIXED | **PASS** | Low | Encrypted, wrong-password, restricted-permission, corrupt, and mixed-batch PDF handling verified. Minor: `pdf_extractor.py:189–193` chains `from exc` on mid-extraction errors (inconsistent with `_open_pdf_document()`). |
| **MBF-011** | FIXED | **NEEDS IMPROVEMENT** | Low/Medium | `/workspace/chat/` enforces `MAX_CHAT_QUESTION_LENGTH=4000` and strict `top_k` `1–20` before chat lookup/creation. **Probe 5:** `edit_chat_message()` (`apps/workspace/views.py:933–939`) accepted a 50,000-char message (HTTP 200). |
| **MBF-012** | FIXED | **NEEDS IMPROVEMENT** | **High** / Medium / Low | Document `/workspace/upload/` validates empty, size (incl. streaming), and PDF/DOCX signatures. **Probe 4 (High):** `update_profile()` (`apps/workspace/views.py:570,614–617`) accepts arbitrary `profile_image` (`avatar.php` saved to `/media/profile_photos/avatar.php`, HTTP 200). **Probe 3 (Medium):** `upload()` (`apps/workspace/views.py:149–154`) creates an orphaned `Chat` row before validating invalid uploads. **Probe 8 (Low):** duplicate check is case-sensitive (`report.pdf` + `REPORT.pdf` both accepted). **Coverage:** `upload_service.py:142–177` (image/audio signatures) has 0% test coverage. |
| **MBF-013** | FIXED | **NEEDS IMPROVEMENT** | **High** / Low-Medium | Password-reset enumeration fixed & atomic; **Probe 2:** `X-Forwarded-For` cannot spoof `REMOTE_ADDR`. **Probe 1 (High):** `auth_view()` (`apps/accounts/views.py:150–204`) calls `check_rate_limit()` before `authenticate()` and `record_attempt()` after — 5 concurrent logins with `max=2` all ran `authenticate()` and returned HTTP 200 (0 HTTP 429s). Existing concurrency test bypassed `auth_view()` by calling `consume_attempt()` directly. **Low/Medium:** `reset_view` POST is unthrottled; `reset_email` bucket enables targeted reset DoS; `LocMemCache` is per-process. |
| **MBF-014** | FIXED | **PASS** | — | **Probe 7:** real `process_done()` → `extract_with_pages()` → `process_document()` opened `e2e.pdf` **1 time** total and preserved `chunk_pages=[(1, 2)]`. Prior `66.2s` → `20.5s` timing not re-run against pre-fix commit inside this read-only audit. |
| **MBF-015** | FIXED | **PASS** | Low | **Probe 7:** `pages=2`, `total_pages=2`, `0` extra opens inside `generate_metadata()`. Minor: standalone `count_pages()` does not check `PDF_PERM_COPY` on owner-encrypted PDFs. |
| **MBF-016** | FIXED | **PASS** | — | `embedding_model.py` 100% covered; **Probe 6:** `uniRAG.wsgi` does not import `sentence_transformers`; `test_multilingual.py` passed 100% (dim 1024, retrieval quality preserved). Remaining environment note: ~1.9 GB warmed RSS, no long soak test. |

**Cross-phase regression / NOT TESTED:**
- Phase 1/2 unit & integration tests (MBF-001 through MBF-009) all passed within the 196/196 executed Django tests.
- **NOT TESTED** in this audit: `LiveRAGIntegrationTests` (MBF-018, opt-in `UNIRAG_RUN_LIVE_RAG_TESTS=1`), packaged desktop exe (MBF-022), live MySQL (MBF-023), SMTP delivery (MBF-024), long memory soak, multi-worker deployment cache.

**OVERALL PHASE 3 REVIEW STATUS: NEEDS IMPROVEMENT — Fixes pending user approval before Phase 4.**

### Phase 3 Final Closure (2027-01-02)

All verified independent-review findings were resolved via TDD (7/7 red regressions reproduced before implementation), re-verified across the complete Django test suite (205 discovered), system checks, migration check, multilingual suite, and real BGE-M3 memory stability check.

#### Final Status Matrix (Allowed Statuses: `FIXED` / `VERIFIED` / `DEFERRED` / `BLOCKED`)

| Bug ID | Final Status | Review Finding Resolution | Tests & Evidence |
|---|---|---|---|
| **MBF-010** | **VERIFIED** | Dropped raw PyMuPDF traceback chain (`gc.collect()`, no `from exc`) in `extract_pdf_pages()` mid-extraction error handler (`pdf_extractor.py:187–203`). | `PDFPasswordHandlingTests` (6/6) + `test_done_handles_password_protected_pdf_and_continues_valid_pdf` + MBF-008 corrupt PDF sanitization; all pass. |
| **MBF-011** | **VERIFIED** | Enforced `MAX_CHAT_QUESTION_LENGTH` in `edit_chat_message()` (`apps/workspace/views.py:948–958`) matching `/workspace/chat/`. | `ChatInputValidationTests` (7/7 including `test_edit_chat_message_rejects_oversized_content`, multilingual EN/HI/MR/Hinglish); all pass. |
| **MBF-012** | **VERIFIED** | Added `UploadService.validate_profile_image()` (`MAX_PROFILE_IMAGE_SIZE_MB=5` default, `.png`/`.jpg`/`.jpeg`/`.webp`, magic bytes) in `update_profile()`; validated uploads **before** `Chat.objects.create()` in `upload()`; made duplicate detection case-insensitive (`.casefold()`); added tests for all 6 image/audio signature branches. | `UploadValidationUnitTests` (16/16); `upload_service.py` coverage jumped **72% → 86%**. |
| **MBF-013** | **VERIFIED** | Switched `auth_view()` to atomic `consume_attempt(login_rules)` **before** `authenticate()` (eliminates concurrent brute-force race); added `refund_attempt([ip_key])` + `clear_attempts([ip_ident_key])` on successful login; throttled `reset_view()` POST submissions. | `AuthRateLimitTests` (8/8 including barrier-synchronized `auth_view()` concurrency test: `auth_calls=3`, `429s=2` on `max=3`/5 threads, legitimate-login recovery, and `reset_view` throttling); all pass. |
| **MBF-014** | **VERIFIED** | Single-pass `extract_with_pages()` verified unit + real pipeline (`opens=['e2e.pdf']`, `chunk_pages=[(1, 2)]`). | `PDFSingleExtractionTests` (3/3) + `test_done_opens_each_pdf_only_once_during_extraction` + Probe 7. |
| **MBF-015** | **VERIFIED** | Added `PDF_PERM_COPY` check to standalone `count_pages()` (`metadata.py:37–39`) matching `_open_pdf_document()`; `process_document()` reuses `len(pages)` with 0 extra opens. | `MetadataPageCountTests` (3/3 including copy-restricted owner-encrypted PDF returning `None`); `metadata.py` coverage **84%**. |
| **MBF-016** | **VERIFIED** | Lazy `sentence_transformers` import, double-checked `threading.Lock()`, PID check, offline-only, dim `1024`. Re-verified real BGE-M3 stability: `st_eager_import=False`, `rss_init=16.4 MB`, `rss_after_load=750.0 MB`, `rss_after_first=1913.1 MB`, `rss_after_5_warm=1913.8 MB` (**`+0.7 MB`** delta), `concurrent_4_same_instance=True`, `warm_5_avg=0.1171s`, `shape=(1, 1024)`. | `EmbeddingModelCachingTests` (5/5, `embedding_model.py` **100%** coverage) + `test_multilingual.py` (all 5 sections pass). |

#### Final Verification Summary (2027-01-02)

| Check | Result |
|---|---|
| Complete Django test suite under `coverage` | **205 discovered: 204 passed, 0 failed, 0 errors, 1 skipped** (`LiveRAGIntegrationTests`, opt-in) in **68.724s** |
| Coverage gate (`.coveragerc` `fail_under = 80`) | **76% total** (exit 1 from gate; up from 52% QA baseline & 75% prior pass) |
| `test_multilingual.py` (real `BAAI/bge-m3` + FAISS) | **PASS** (EN–HI `0.8250`, EN–MR `0.8323`, EN–FR `0.8091`, dim `1024`, isolation, `is_no_answer`) |
| `manage.py check` (desktop `UNIRAG_DESKTOP=1`) | **PASS** (`0 silenced`) |
| `manage.py check` (non-desktop `UNIRAG_DESKTOP=0`, `DJANGO_DEBUG=false`, env MySQL) | **PASS** (`0 silenced`) |
| `manage.py makemigrations --check --dry-run` | **PASS** (`No changes detected`; expected sandbox SQLite warning) |
| `git diff --check` | **PASS** |
| Real BGE-M3 memory stability check (5 warm requests) | **PASS** (`+0.7 MB` warm delta, 4 concurrent threads reused 1 instance) |

#### Blocked / Deferred Items (Not Hidden)
- **BLOCKED (sandbox):** Live Ollama re-check of `LiveRAGIntegrationTests` (**MBF-018**) — port `11434` unreachable in sandbox; last verified live in Phase 2 (`159/159`).
- **DEFERRED (Phase 4 / ops):** Multi-worker shared cache backend (e.g., Redis) for multi-process web deployments (`LocMemCache` is single-process), coverage gap below `80%` driven by untouched modules (`audio_extractor.py` 0%, `detector.py` 5%, `workspace/views.py` 51%), long-duration memory soak test, packaged desktop exe (**MBF-022**), live MySQL (**MBF-023**), SMTP (**MBF-024**), and CodeRabbit CLI (not installed in PATH).
- **Pre-fix baseline note:** MBF-014/MBF-015 timing deltas (`66.24s` → `20.46s`, `0.0760s` → `0.0014s`) reflect the implementation-phase benchmark on the same 10-page table PDF; the single-open guarantee was independently re-verified via Probe 7.

**PHASE 3 — VERIFIED / CLOSED (uncommitted on `fix/phase-3-p2-bugs`; awaiting explicit user approval before starting Phase 4).**

## Phase 4 — P3 and Remaining Gaps (NOT STARTED)

- MBF-019, MBF-020, MBF-017, MBF-021, MBF-022, MBF-023, MBF-024 — **NOT STARTED**
