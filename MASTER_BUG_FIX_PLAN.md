# UniRAG Master Bug Fix Plan

**Prepared:** 2026-12-24  
**Role:** Senior QA Lead / Software Debugging Engineer  
**Mode:** Read-only consolidation of existing QA evidence. No application code was changed.  
**Release stance (from FINAL_QA_REPORT / PROJECT_HEALTH_REPORT):** **NO-GO** until P0/P1 confirmed defects are fixed and retested.

## 1. Source reports that actually exist

All 13 named reports are in the repository root. One extra performance document was also used.

| Requested file | Found |
|---|---|
| `INITIAL_BUG_REPORT.md` | Yes |
| `PROJECT_ARCHITECTURE_REPORT.md` | Yes |
| `FEATURE_INVENTORY.md` | Yes |
| `TEST_STRATEGY.md` | Yes |
| `UNIT_TEST_REPORT.md` | Yes |
| `API_TEST_REPORT.md` | Yes |
| `PLAYWRIGHT_TEST_REPORT.md` | Yes |
| `PERFORMANCE_REPORT.md` | Yes |
| `EXPLORATORY_TEST_REPORT.md` | Yes |
| `FINAL_QA_REPORT.md` | Yes |
| `FINAL_BUG_SUMMARY.md` | Yes |
| `REGRESSION_TEST_REPORT.md` | Yes |
| `PROJECT_HEALTH_REPORT.md` | Yes |
| `PERFORMANCE_BOTTLENECKS.md` | Extra, used as evidence |
| `MASTER_BUG_FIX_PLAN.md` | This document |

**Evidence rule:** A finding is **confirmed** only if at least one of source inspection, Django test-client, exploratory fixture, browser console, or performance measurement is recorded. **Suspected** means source/risk only. **Environment** means the failure is explained by missing services, empty indexes, fixtures, or test harness. **Blocked / not tested** means the feature exists (or is claimed) but was not executed.

## 2. Duplicate consolidation map

| Master ID | Prior IDs | Classification |
|---|---|---|
| MBF-001 | B-002, B-007, B-008, FB-001, FB-012, P-004, P-012 | Confirmed (source). Live FAISS cleanup **not tested**. |
| MBF-002 | B-003, FB-008, P-013 (partial), SEC-003 | Confirmed (source). |
| MBF-003 | B-001, P-014, FB-003, API `/api/chat/` | Confirmed (source + live API). |
| MBF-004 | B-004, P-005, FB-002, EF-010 | Confirmed (source). Packaged desktop **not tested**. |
| MBF-005 | B-006, FB-004, EX-001 / S1-001 | Confirmed (exploratory HTTP). |
| MBF-006 | FB-005, EX-003 / S3-002 | Confirmed (fault injection). |
| MBF-007 | FB-007, API empty FAISS, PW-003 | Confirmed (API + earlier browser 500). |
| MBF-008 | FB-006, EX-002 / S1-002 | Confirmed (exploratory HTTP). |
| MBF-009 | B-005, FB-009 | Confirmed (source). Live BLIP **not executed**. |
| MBF-010 | FB-015, EX-006 / S1-003 | Confirmed (exploratory HTTP). |
| MBF-011 | FB-019, EX-004 / S2-003, API 100k question | Confirmed risk (no crash; no limit). |
| MBF-012 | P-003, FB-020 (related), UP-002/003 | Suspected / incomplete. |
| MBF-013 | P-011, FB-018, SEC-010 | Suspected (source inspection only). |
| MBF-014 | PERF B-002, PERFORMANCE_REPORT §5/15 | Confirmed (timing + call path). |
| MBF-015 | PERF B-005 | Confirmed (source + timing). |
| MBF-016 | PERF B-001, PROJECT_HEALTH memory | Confirmed measurement; product/environment constraint. |
| MBF-017 | P-001, FB-010, EX-005, S1-004, PERF B-007 | Blocked / suspected (no real scanned PDF). |
| MBF-018 | FB-011, REG live RAG, FINAL_QA pipeline | Blocked (existing-index probe). |
| MBF-019 | FB-016, FB-017 | Contract gap. 401 JSON **blocked** as intentional session-auth design. |
| MBF-020 | PW-002 | Confirmed overlay behavior; not a crash. |
| MBF-021 | P-002, FEATURE_INVENTORY audio | Not tested. |
| MBF-022 | FB-013, B-004 related | Not tested (packaged executable). |
| MBF-023 | P-006, FB-014 | Not tested (MySQL). |
| MBF-024 | P-010 | Not tested (SMTP). |
| MBF-025 | PW-001 | Test-locator issue, **not a product bug**. |

**Not listed as open product bugs**

- FB-024–FB-028 (responsive, 405, ownership 404, empty question, no-document answer): **PASS**.
- FB-029 (`qwen3:1.7b` default): configuration improvement, not a remaining defect.
- FB-030 / 67 Django tests: suite PASS; coverage 52% is a **quality-gate** issue, not a functional bug.
- Playwright `failure.png`: automation failure, not a product defect.
- S3-001 missing Ollama → 503: **correct** failure contract.

## 3. Confirmed vs suspected vs environment vs blocked

### Confirmed product bugs (fix first)

MBF-001 through MBF-011, MBF-014, MBF-015, MBF-016, MBF-020.

### Suspected (source or partial evidence)

| ID | Why not confirmed |
|---|---|
| MBF-012 | No size/MIME HTTP probe; extension validation exists. |
| MBF-013 | No throttle headers; no brute-force run. |
| MBF-017 | OCR fallback absent in source; real image-only PDF not executed. |
| P-008 | Hallucination risk of LLM; no live grounding corpus. |
| P-015 | No retention policy; not a reproducible runtime failure. |

### Environment / harness (do not treat as product P0)

| Observation | Why environment |
|---|---|
| Live scoped RAG: 27.131 s, 0 sources, no-document answer | Existing 321-vector index + chat/user scope; no owned indexed fixture. LLM still ran 24.640 s. |
| API empty-index 500 during probes | Empty FAISS / missing `metadata.json` in probe workspace (still **also** a product defect: MBF-007). |
| Playwright earlier HTTP 500 | Same missing-metadata state. Final Chromium run: 0 JS errors, 0 failed network. |
| Playwright HTTP 400 console | Invalid `.txt` upload; expected validation. |
| Coverage 52% vs `fail_under = 80` | Gate working; no `.coverage` artifact to recompute. |
| 7.931 MB PDF → 14 characters | Fixture is likely scanned/image; not a throughput bug. |
| `manage.py check` 20.185 s | Import stack on this machine; not a functional defect. |
| Live Ollama 2-token 401–483 ms | Service reachable; not representative of RAG answers. |
| Unit suite 67/67 PASS | No unit-test product failures in retained evidence. |

### Blocked / untested features

See Section 6.

## 4. Cross-module defects

These must be fixed as coordinated changes, not isolated patches.

| Master ID | Modules |
|---|---|
| MBF-001 | `apps/workspace` (clear/delete/account), `apps/RAG/vectorstore` (purge), session `uploaded_files`, disk under `MEDIA_ROOT` |
| MBF-002 | `uniRAG/settings.py`, all sessions, MySQL mode |
| MBF-003 | `apps/chat` vs `apps/workspace` RAG (`/workspace/chat/`) |
| MBF-004 | `uniRAG/settings.py` `VECTORSTORE_DIR` vs `FAISSStore` / `IndexLoader` / `VectorIndexer` / purge helpers |
| MBF-005 | `apps/documents` extractors + `apps/workspace` `process_done()` |
| MBF-006 | `apps/RAG` embedding errors + workspace chat exception mapping |
| MBF-007 | FAISS metadata load + workspace chat view |
| MBF-008 / MBF-010 | PDF extractor exceptions + done API sanitization |
| MBF-009 | `apps/documents/extractors/image_extractor.py` + desktop packaging |
| MBF-014 / MBF-015 | PDF extractor + `process_done` + metadata `count_pages()` |

## 5. Root-cause summary (evidence-backed)

| ID | Root cause |
|---|---|
| MBF-001 | `clear_history()` deletes chat rows and `uni_activity` but does not call vector purge or clear `uploaded_files`. Delete-chat purges after DB delete with best-effort logging. No single transaction across DB, disk, FAISS. |
| MBF-002 | Django `SECRET_KEY` and MySQL password (`root@2026`) are committed in settings. |
| MBF-003 | `ChatService.answer()` returns constant `Chat API is working.`; view is CSRF-exempt and unauthenticated. |
| MBF-004 | Settings define `%LOCALAPPDATA%/UniRAG/data/vectorstore`; FAISS code uses CWD-relative `apps/RAG/vectorstore_data`. |
| MBF-005 | Zero-chunk / unsupported extraction returns without failure; `process_done()` treats non-exception paths as `extracted=True` / `completed`. |
| MBF-006 | `EmbeddingError` is mapped to the same user message as empty retrieval (`I can't find related content...`) with HTTP 500. |
| MBF-007 | Chat pipeline assumes FAISS `metadata.json` exists; empty/new store raises and becomes HTTP 500 instead of no-document 200. |
| MBF-008 | Extractor/PyMuPDF exception text (including absolute temp path) is returned in JSON. |
| MBF-009 | BLIP weights hardcoded to `D:\models\blip-image-captioning-base`. |
| MBF-010 | Encrypted PDF surfaces PyMuPDF `document closed or encrypted` instead of a user-facing unsupported-password message. |
| MBF-011 | Chat question validation has no max length; 20k–100k input reaches embedding/retrieval. |
| MBF-014 | `process_done()` calls both `extract()` and `extract_pages()` on the same PDF. |
| MBF-015 | Metadata sets `pages` and `total_pages` with two `count_pages()` calls. |

## 6. Blocked and untested features

| Feature | Status | Why |
|---|---|---|
| Grounded document-to-answer (live) | BLOCKED | Existing-index scoped query: 0 sources, no-document answer. |
| Scanned PDF OCR fallback | BLOCKED / not implemented | No real image-only PDF; PDF path uses `page.get_text()` only. |
| Image OCR + BLIP caption | NOT TESTED | EasyOCR/BLIP not executed; BLIP path machine-specific. |
| Audio Whisper | NOT TESTED | `tiny` model download/offline path undocumented. |
| Account deletion + real FAISS/disk purge | NOT TESTED | HTTP contract only; no vector integration run. |
| Browser document delete / multi-PDF / theme / empty states / loading UI | NOT TESTED or PARTIAL | Playwright smoke did not complete those journeys. |
| Packaged PyWebView / PyInstaller app | NOT TESTED | Artifacts exist; executable not run. |
| MySQL mode | NOT TESTED | All executed tests used desktop SQLite. |
| SMTP password reset delivery | NOT TESTED | Pages only. |
| `/workspace/api/profile/delete/`, `/admin/` | NOT TESTED live | API inventory. |
| Same-chat duplicate upload | NOT TESTED | Exploratory used no-chat IDs. |
| Concurrent upload/refresh/delete | NOT TESTED | Charter 4 coverage 20%. |
| Load/soak / k6 / Lighthouse | NOT TESTED | Bounded local timings only. |
| CI/CD | MISSING | No pipeline observed. |
| Live Hindi/Marathi grounded answers | NOT TESTED | Synthetic retrieval PASS; live answers not proven. |

## 7. Priority master list

Priority:

- **P0 Critical:** security, data deletion integrity, or core chat unusable in normal empty/new state.
- **P1 High:** silent incorrect product state or user-misleading errors.
- **P2 Medium:** usability, performance waste, incomplete contracts.
- **P3 Low:** polish, optional API cosmetics, test-only issues.

---

### MBF-001 — Incomplete cleanup on clear-history / delete-chat / account deletion

- **Bug description:** Clearing history or deleting chats/accounts removes Django chat rows and some session activity, but does not reliably purge FAISS vectors, chat-document metadata, uploaded files, and `uploaded_files` session records. Delete-chat can delete the DB row before a best-effort purge; purge failures are logged and ignored.
- **Affected file:** `apps/workspace` history/account views (clear_history, delete_chat, data/account delete); `apps/RAG` FAISS purge helpers (`_purge_chat_document_vectors`, `_clear_user_vector_index`).
- **Root cause:** Cleanup is split across DB, session, disk, and FAISS without a single orchestrated purge. `clear_history()` never calls vector purge. Failure handling is best-effort.
- **Reproduction steps:**
  1. Upload and process a PDF so the chat has FAISS vectors.
  2. POST `/workspace/api/history/clear/` (or delete the chat / delete account).
  3. Inspect FAISS metadata and media files for leftover `chat_id` / `user_id` records.
- **Expected behavior:** All owned chats, messages, session uploads, disk files, and matching FAISS vectors/metadata are removed. Other users/chats are untouched.
- **Actual behavior:** HTTP success is returned; vectors/session uploads can remain. Account-deletion vector cleanup was **not live-tested**.
- **Priority:** **P0**
- **Recommended fix:** One cleanup service used by clear-history, delete-chat, remove-file, and account-delete. Purge vectors **before or atomically with** DB delete; fail the API if purge cannot complete (or retry and report incomplete). Clear `uploaded_files`. Do not log-and-continue on purge failure for user-initiated delete.
- **Tests required after fixing:** IT-004, IT-005, IT-006, API-007, EF-009, REG-007, browser history-clear and account-delete smoke. Assert vector count, metadata IDs, disk files, and session keys.

---

### MBF-002 — Django secret key and MySQL password committed

- **Bug description:** `uniRAG/settings.py` contains a hardcoded Django secret key and MySQL password `root@2026`.
- **Affected file:** `uniRAG/settings.py`
- **Root cause:** Secrets stored in source instead of environment / `.env` (gitignored).
- **Reproduction steps:** Open `uniRAG/settings.py` and search for `SECRET_KEY` and database `PASSWORD`.
- **Expected behavior:** Secrets loaded from environment; repository contains placeholders only.
- **Actual behavior:** Credentials are in versioned source. Session forgery and DB misuse risk if the repo is shared.
- **Priority:** **P0**
- **Recommended fix:** `os.environ` / `python-dotenv`; rotate the secret key and MySQL password; keep `DEBUG` and `ALLOWED_HOSTS` environment-driven for non-dev.
- **Tests required after fixing:** SEC-003, Django check in desktop and MySQL modes, login still works with env-provided secret. Do not assert real secret values in tests.

---

### MBF-003 — `/api/chat/` is unauthenticated, CSRF-exempt, and not RAG

- **Bug description:** `POST /api/chat/` returns placeholder `Chat API is working.` It does not retrieve documents or call Ollama. It is CSRF-exempt and callable anonymously.
- **Affected file:** `apps/chat/views.py`, `apps/chat/services.py`, `apps/chat/urls.py`
- **Root cause:** Placeholder service never wired to `RAGService`. CSRF exemption left in place.
- **Reproduction steps:**
  1. `POST /api/chat/` with `{"question":"hello"}` (no session, no CSRF).
  2. Observe HTTP 200 and dummy answer.
- **Expected behavior:** Route is removed/deprecated **or** requires auth/CSRF and delegates to the same RAG pipeline as `/workspace/chat/`.
- **Actual behavior:** Public dummy 200. Browser workspace correctly uses `/workspace/chat/`, so UI RAG is a separate path.
- **Priority:** **P0**
- **Recommended fix:** Prefer remove/deprecate the route. If kept, require login, CSRF (or documented token), and `RAGService.answer()`.
- **Tests required after fixing:** API-008, SEC-005, chat app unit tests (currently none). Anonymous POST must not return a dummy success.

---

### MBF-004 — Desktop FAISS path ignores `VECTORSTORE_DIR`

- **Bug description:** Desktop settings set `VECTORSTORE_DIR` under `%LOCALAPPDATA%/UniRAG/data/vectorstore`, but FAISS store, loader, indexer, and purge helpers use repository-relative `apps/RAG/vectorstore_data` (CWD-sensitive).
- **Affected file:** `uniRAG/settings.py`; `apps/RAG/vectorstore` (`faiss_store`, `index`, indexer, purge helpers)
- **Root cause:** Two path conventions; FAISS code does not read `settings.VECTORSTORE_DIR`.
- **Reproduction steps:**
  1. Launch with `UNIRAG_DESKTOP=1` from a working directory that is not the repo root (or packaged exe).
  2. Index a document and inspect where `index.faiss` / `metadata.json` are written versus `VECTORSTORE_DIR`.
- **Expected behavior:** All vector I/O uses the configured user-writable directory and survives upgrades.
- **Actual behavior:** Writes can land in CWD/bundle. Packaged app **not executed**; defect is source-confirmed.
- **Priority:** **P0** (desktop product; shared global index location also undermines cleanup/isolation assumptions)
- **Recommended fix:** Single path helper from Django settings used by store, loader, indexer, rebuild, and purge. Temp dirs in tests.
- **Tests required after fixing:** EF-010, EF-003, EF-006, desktop smoke with isolated LocalAppData, REG-007.

---

### MBF-005 — Empty / zero-chunk documents marked completed

- **Bug description:** A valid zero-page/empty PDF uploads and `/workspace/done/` returns `status: completed` with empty `text_preview` while logs say no chunks were produced and indexing was skipped.
- **Affected file:** `apps/workspace` `process_done()` / upload processing; `apps/documents` extractors
- **Root cause:** Non-exception empty extraction is treated as success (`extracted=True` / completed).
- **Reproduction steps:**
  1. Create a zero-page or no-text PDF.
  2. POST `/workspace/upload/` then POST `/workspace/done/` for that chat.
- **Expected behavior:** Per-file error or explicit `no_text` / `not_indexed` status; no `completed`; no empty vectors.
- **Actual behavior:** HTTP 200, `completed`, `text_preview: ""`.
- **Priority:** **P1**
- **Recommended fix:** Fail or classify zero-chunk results before marking extracted. UI must show “no extractable text”.
- **Tests required after fixing:** PDF-005, EH-010, IT-011, EX-001 regression, S1-001 JSON assertion.

---

### MBF-006 — Missing embedding model reported as no-document content

- **Bug description:** Simulated `EmbeddingError` on `RAGService.answer` returns HTTP 500 with `I can't find related content in the uploaded documents.`
- **Affected file:** Workspace chat exception handling; `apps/RAG` embedding / pipeline
- **Root cause:** Infrastructure errors collapsed into the no-result copy (and 500 instead of 503).
- **Reproduction steps:** Patch `RAGService.answer` to raise `EmbeddingError`; POST `/workspace/chat/` with a question.
- **Expected behavior:** Distinct 503/500 infrastructure error, e.g. embedding model unavailable. Must not use the no-document sentence.
- **Actual behavior:** Same user-facing no-document message; HTTP 500.
- **Priority:** **P1**
- **Recommended fix:** Map `EmbeddingError` separately from empty retrieval and from `LLMConnectionError` (already 503).
- **Tests required after fixing:** EH-009, S3-002, RAG failure-path unit tests. Contrast with S2-001 (true no-document stays 200 + no-result).

---

### MBF-007 — Missing FAISS `metadata.json` makes chat return HTTP 500

- **Bug description:** `POST /workspace/chat/` against empty/new FAISS (no `metadata.json`) returns 500 instead of the safe no-document 200 used when the empty index is handled correctly. Browser earlier runs showed chat HTTP 500 in console.
- **Affected file:** FAISS metadata loader; `apps/workspace` chat view
- **Root cause:** Missing metadata is an unhandled/incorrectly classified error, not EmptyIndex.
- **Reproduction steps:**
  1. Use a workspace with no `metadata.json` (fresh vectorstore).
  2. Authenticated POST `/workspace/chat/` with a non-empty question.
- **Expected behavior:** HTTP 200, no-document answer, empty sources (same as S2-001).
- **Actual behavior:** HTTP 500 JSON; body may be sanitized but status is wrong. 100k-character questions also 500 for the same missing-metadata reason.
- **Priority:** **P1** (core chat; new users hit this)
- **Recommended fix:** Treat missing/empty metadata as empty index. Reserve 500 for corrupt non-empty index (EH-003/EH-004).
- **Tests required after fixing:** EH-002, EH-003, API chat empty-index, PW-003 retest, API-004.

---

### MBF-008 — Corrupt PDF error leaks absolute filesystem path

- **Bug description:** Processing a corrupt `.pdf` returns HTTP 400 with error text containing the full temp path (`Failed to open file 'C:\Users\ACER\AppData\Local\Temp\...'`).
- **Affected file:** PDF extractor; `process_done` error serialization
- **Root cause:** Raw exception strings from PyMuPDF/file open are returned to the client.
- **Reproduction steps:** Upload bytes that are not a valid PDF with `.pdf` extension; POST `/workspace/done/`.
- **Expected behavior:** Stable message such as “Could not read PDF. The file may be corrupt or password-protected.” Paths only in server logs.
- **Actual behavior:** Absolute path (and username/temp location) in JSON.
- **Priority:** **P1**
- **Recommended fix:** Catch extractor exceptions; sanitize with allowlisted user messages; log original exception server-side.
- **Tests required after fixing:** PDF-006, SEC-011, EX-002 (assert no `C:\`, `/tmp/`, username).

---

### MBF-009 — BLIP model path is machine-specific

- **Bug description:** Image captioning loads `D:\models\blip-image-captioning-base`. Other machines and packaged builds fail image extraction.
- **Affected file:** `apps/documents/extractors/image_extractor.py`
- **Root cause:** Absolute developer path instead of settings/env/bundled weights.
- **Reproduction steps:** Run image extraction on a machine without that directory (not executed in QA). Source inspection is sufficient to confirm the defect.
- **Expected behavior:** Configurable local path; missing model yields a typed error, not a traceback.
- **Actual behavior:** Hardcoded Windows path. Live image extraction **not tested**.
- **Priority:** **P1**
- **Recommended fix:** Settings/env `BLIP_MODEL_PATH`; document offline placement; OCR-001/OCR-003/OCR-006.
- **Tests required after fixing:** OCR-003, OCR-006, UP-001 image types, desktop path smoke.

---

### MBF-010 — Password-protected PDF error is implementation-facing

- **Bug description:** AES password-protected PDF processing returns HTTP 400 with `document closed or encrypted`.
- **Affected file:** PDF extractor / done error path (same family as MBF-008)
- **Root cause:** PyMuPDF message passed through without mapping.
- **Reproduction steps:** Create an encrypted PDF; upload; POST `/workspace/done/`.
- **Expected behavior:** User message that password-protected PDFs are unsupported (or prompt for password if that is in scope).
- **Actual behavior:** Controlled 400, cryptic library wording. Not a crash.
- **Priority:** **P2**
- **Recommended fix:** Detect encrypted PDF and return a dedicated code/message. Sanitize with MBF-008.
- **Tests required after fixing:** PDF-006, S1-003, UI copy assertion.

---

### MBF-011 — No maximum chat question length

- **Bug description:** ~20,000-character questions return 200 no-result and are stored in chat/query metadata. ~100,000-character questions reached retrieval (500 only because of MBF-007).
- **Affected file:** Workspace chat view / validation
- **Root cause:** Only empty/whitespace and `top_k` type are validated.
- **Reproduction steps:** POST `/workspace/chat/` with a 20k-character question on a healthy empty index.
- **Expected behavior:** HTTP 400/413 with a documented limit; no embedding of unbounded text.
- **Actual behavior:** Request accepted; history stores the payload.
- **Priority:** **P2**
- **Recommended fix:** Enforce max length (and `top_k` 1–20 if not already). Reject before RAG.
- **Tests required after fixing:** API-004, S2-003, RG-007.

---

### MBF-012 — Upload size and MIME content checks missing

- **Bug description:** Validation is extension/type based. No maximum size or magic-byte/MIME check was found. Duplicate same-chat behavior was not verified.
- **Affected file:** `apps/workspace/services/upload_service.py` (and related validators)
- **Root cause:** Incomplete upload policy.
- **Reproduction steps:** Not fully executed. Rename a non-PDF to `.pdf` / send a large file.
- **Expected behavior:** Reject disallowed content and oversize files without remnants.
- **Actual behavior:** Unknown at HTTP level; **suspected**.
- **Priority:** **P2**
- **Recommended fix:** Max size, content-type sniffing, same-chat duplicate rule.
- **Tests required after fixing:** UP-002, UP-003, UP-004, SEC-006.

---

### MBF-013 — No login / forgot-password rate limiting

- **Bug description:** Source review found no Django throttle or rate-limit headers on login or password reset.
- **Affected file:** `apps/accounts` auth views; project middleware
- **Root cause:** Feature not implemented.
- **Reproduction steps:** Not executed (no spray test). Source-only.
- **Expected behavior:** Throttle or equivalent abuse control.
- **Actual behavior:** Unconfirmed at runtime. **Suspected.**
- **Priority:** **P2**
- **Recommended fix:** Django cache throttle or equivalent; lockout messaging without user enumeration.
- **Tests required after fixing:** SEC-010. Do not run unbounded brute force against real accounts.

---

### MBF-014 — PDF text and page extraction run twice

- **Bug description:** `process_done()` calls `extract()` and `extract_pages()` separately. An 11-page PDF cost 11.482 s + 21.856 s on the same file.
- **Affected file:** Workspace `process_done`; `apps/documents/extractors/pdf_extractor.py`
- **Root cause:** Two independent full-file extraction paths.
- **Reproduction steps:** Process a digital multi-page PDF; time both calls (see PERFORMANCE_REPORT).
- **Expected behavior:** One open/parse producing text and page map.
- **Actual behavior:** Repeated work before chunking/embedding.
- **Priority:** **P2**
- **Recommended fix:** Single extraction API; reuse page text for cleaning/chunking; log one timing.
- **Tests required after fixing:** PDF-001, PDF-002, PERF-002, assert a single PDF open in unit test.

---

### MBF-015 — `count_pages()` invoked twice per PDF metadata

- **Bug description:** Metadata generation calls `count_pages(file_path)` for both `pages` and `total_pages`.
- **Affected file:** RAG metadata helper
- **Root cause:** Duplicate field assignment without reuse.
- **Reproduction steps:** Source inspection; extra I/O on large PDFs.
- **Expected behavior:** Page count computed once.
- **Actual behavior:** Two PDF opens for the same integer.
- **Priority:** **P2**
- **Recommended fix:** One `page_count` reused for both fields.
- **Tests required after fixing:** UT-006, PDF-002.

---

### MBF-016 — BGE-M3 cold load ~1.5 GB RSS

- **Bug description:** Cold embedding load moved process RSS from ~409 MB to ~1,908 MB (+1,500 MB). Desktop machines with limited RAM may fail on first index/query.
- **Affected file:** `apps/RAG/embeddings` model load
- **Root cause:** Full SentenceTransformer BGE-M3 resident in process; expected for this model, still a release risk.
- **Reproduction steps:** Fresh process; encode a small batch; measure RSS (PERFORMANCE_REPORT §7).
- **Expected behavior:** Documented memory budget; lazy load; no extra instances per request.
- **Actual behavior:** ~1.9 GB RSS after cold load. Soak/leak **not proven** (5 warm runs grew ~3 MB).
- **Priority:** **P2** (P1 for low-RAM desktop SKU)
- **Recommended fix:** Lazy load; single cached instance; document 2 GB+ RAM; optional smaller model after recall tests.
- **Tests required after fixing:** PERF-005, desktop memory checklist. Do not claim leak-free without soak.

---

### MBF-017 — Scanned PDF / OCR fallback absent or unverified

- **Bug description:** PDF pipeline uses embedded text only. Exploratory “scanned-style” fixture still had extractable text. A 7.9 MB circular PDF yielded 14 characters. Real OCR was not run.
- **Affected file:** `apps/RAG/preprocessing/cleaner/pdf.py`; PDF extractor
- **Root cause:** No OCR fallback implementation confirmed.
- **Reproduction steps:** BLOCKED — need a true image-only PDF.
- **Expected behavior:** OCR text or explicit `no_text` (not `completed` empty index).
- **Actual behavior:** Unknown for real scans; likely same as MBF-005.
- **Priority:** **P1** as a product gap; **not a confirmed runtime fail**
- **Recommended fix:** Detect near-empty digital text and run OCR or fail clearly.
- **Tests required after fixing:** PDF-004, OCR-001, EH-010. Do not close this from S1-004.

---

### MBF-018 — Live grounded RAG answer not verified (blocked)

- **Bug description:** Query against existing 321-vector index with recorded metadata `chat_id`/`user_id` returned 0 sources, 0 chunks, no-document answer after 27.131 s (24.640 s LLM). Isolation of a fake chat/user was PASS (2.197 s, no leak).
- **Affected file:** Retrieval filter + live index (possibly fixture/scope, not proven code bug)
- **Root cause:** Insufficient evidence. Possible causes: scope mismatch vs index metadata, empty filtered view, or retrieval bug. **Do not fix blindly.**
- **Reproduction steps:** Repeat with a **new** document uploaded, processed, and queried in the **same** chat/user that owns the vectors.
- **Expected behavior:** Top-k sources from owned chunks and a grounded answer.
- **Actual behavior:** No sources; LLM still invoked 24.6 s. **BLOCKED**, not confirmed.
- **Priority:** **P1 investigation** (release blocker until proven)
- **Recommended fix:** After a owned-document fixture: if still 0 sources, debug filter/metadata IDs. If sources exist but answer is empty, debug prompt/no-answer detector. Avoid calling LLM when 0 chunks.
- **Tests required after fixing:** IT-002, OL-008, OL-009, RG-001, ML-001–ML-003, FE-004.

---

### MBF-019 — JSON API contracts (201 / 401)

- **Bug description:** Resource creation returns 200, never 201. Anonymous API access redirects 302 to login instead of JSON 401. Session-auth may be intentional.
- **Affected file:** Workspace/API views, `login_required`
- **Root cause:** HTML session app without a separate API auth contract.
- **Reproduction steps:** Anonymous GET `/workspace/api/profile/` → 302.
- **Expected behavior:** Document 302 **or** add JSON 401 for `/workspace/api/*`. Use 201 only if clients require it.
- **Actual behavior:** 302 HTML; 200 creates. **Contract gap.**
- **Priority:** **P3** (document) / **P2** if a public JSON API is in scope
- **Recommended fix:** Document session-auth; optionally `Accept: application/json` → 401 JSON.
- **Tests required after fixing:** API-001, API-002.

---

### MBF-020 — Profile overlay intercepts clicks when left open

- **Bug description:** `profileOverlay` with `aria-hidden=false` intercepts pointer events; Playwright timed out until the popup was closed.
- **Affected file:** Workspace templates / profile JS
- **Root cause:** Overlay remains in hit-testing while open (normal for a modal). Users using popup controls can still navigate; dashboard controls underneath are blocked until close.
- **Reproduction steps:** Open profile overlay; click a dashboard control without closing.
- **Expected behavior:** Overlay dismisses on outside click/Escape; focus trap documented.
- **Actual behavior:** Overlay intercepts clicks. Confirmed in browser automation.
- **Priority:** **P3**
- **Recommended fix:** Backdrop click and Escape to close; `aria-hidden`/inert on background.
- **Tests required after fixing:** FE-005 popup close; Playwright after-close dashboard click.

---

### MBF-021 — Audio Whisper offline/cache path unverified

- **Bug description:** Whisper `load_model("tiny")` may download or miss cache. README claims offline.
- **Affected file:** `apps/documents/extractors/audio_extractor.py`
- **Root cause:** No bundled/documented local path (P-002).
- **Reproduction steps:** NOT TESTED.
- **Expected behavior:** Offline load from documented cache or explicit error.
- **Actual behavior:** Unknown.
- **Priority:** **P2** (gap)
- **Recommended fix:** Pin model path; fail typed if missing.
- **Tests required after fixing:** UP-001 audio, OCR-equivalent audio fixture.

---

### MBF-022 / MBF-023 / MBF-024 — Untested platforms (desktop exe, MySQL, SMTP)

- **Bug description:** Packaged executable, MySQL migrations/charset, and real reset email were never run.
- **Affected file:** `desktop.py`, `UniRAG.spec`, MySQL settings, accounts reset views
- **Root cause:** Coverage gap, not a confirmed functional fail (except MBF-004 path risk for desktop).
- **Reproduction steps:** Not executed.
- **Expected behavior:** Desktop persists under LocalAppData; MySQL migrates; reset email delivers in configured env.
- **Actual behavior:** Unknown.
- **Priority:** **P1** as release gates, not as open code bugs
- **Recommended fix:** Add isolated smoke jobs; do not ship desktop until MBF-004 and MBF-009 are fixed.
- **Tests required after fixing:** PERF-007, REG-005 on MySQL, P-010 SMTP in a mail sink.

---

## 8. Suggested fix order

1. **P0 security:** MBF-002, MBF-003  
2. **P0 data integrity:** MBF-001, MBF-004  
3. **P1 chat/ingestion correctness:** MBF-007, MBF-005, MBF-006, MBF-008  
4. **P1 packaging/models:** MBF-009; then investigate MBF-018 with a owned-document fixture  
5. **P2:** MBF-010, MBF-011, MBF-014, MBF-015, MBF-012, MBF-013, MBF-016  
6. **Gaps:** MBF-017 OCR, MBF-021 audio, desktop/MySQL/SMTP smokes  
7. **P3:** MBF-019, MBF-020  

Do not treat MBF-018 as a code patch until a same-chat indexed document still returns 0 sources.

## 9. Tests that failed because of environment (not product assertions)

| Signal | Classification |
|---|---|
| 67 Django tests / multilingual suite / migrations / system check | PASS |
| Coverage gate nonzero at 52% | Quality process; no coverage XML in repo |
| Live RAG 0 sources on **existing** index | Environment/fixture until owned upload is proven |
| Playwright locator / overlay timeout / `failure.png` | Test harness |
| Final Playwright 400 on `.txt` | Expected validation |
| Ollama live 2-token probe | Environment healthy |
| Missing Ollama simulation 503 | Product PASS |
| OCR/audio/image/MySQL/SMTP/packaged app | Not run |

## 10. Residual honesty

This plan does **not** claim UniRAG is bug-free. Confirmed P0/P1 items remain unresolved in source and later audits (FINAL_QA_REPORT §3). Live model output is probabilistic. OCR, audio, MySQL, packaged desktop, and true grounded RAG still lack execution evidence.

**Next engineering step (out of scope here):** implement P0 fixes only after this plan is accepted; keep application changes out of this read-only pass.
