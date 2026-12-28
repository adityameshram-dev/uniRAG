# UniRAG Final Bug Summary

**Audit date:** 2026-12-24
**Classification:** PASS / FAIL / BLOCKED / NOT TESTED

## P0

| ID | Finding | Status | Evidence |
|---|---|---|---|
| FB-001 | Clear history/account deletion may leave vectors, files, or session state | FAIL | Source paths delete chats/session but best-effort vector purges are not integrated into clear-history |
| FB-002 | Shared desktop/FAISS state may be written outside the configured user-writable location | FAIL | Desktop setting defines user vectorstore; FAISS code uses relative repository path |
| FB-003 | `/api/chat/` is unauthenticated CSRF-exempt and returns dummy text | FAIL | Source and live API test |

## P1

| ID | Finding | Status | Evidence |
|---|---|---|---|
| FB-004 | Empty PDF is marked completed with no chunks | FAIL | Zero-page probe returned completed |
| FB-005 | Missing embedding model is returned as no-document content | FAIL | EmbeddingError simulated, workspace returned no-result-style 500 |
| FB-006 | Corrupt PDF error exposes absolute path | FAIL | API error included temporary absolute path |
| FB-007 | Missing FAISS metadata can make chat return 500 | FAIL | API/browser probes |
| FB-008 | Secret key and MySQL password hardcoded | FAIL | Source inspection |
| FB-009 | BLIP model path is machine-specific | FAIL | `D:\models\blip-image-captioning-base` |
| FB-010 | Real scanned PDF/OCR fallback | BLOCKED | Real image-only PDF not executed |
| FB-011 | Real complete document-to-answer pipeline | BLOCKED | Existing index returned no sources and no answer |
| FB-012 | Account deletion and real FAISS cleanup | NOT TESTED | No live vector cleanup integration run |
| FB-013 | Desktop packaged app | NOT TESTED | No PyInstaller executable run |
| FB-014 | MySQL migrations and data behavior | NOT TESTED | SQLite only |

## P2

| ID | Finding | Status | Evidence |
|---|---|---|---|
| FB-015 | Password-protected PDF error is implementation-facing | FAIL | `document closed or encrypted` |
| FB-016 | No explicit API 201 contract | FAIL | Upload/chat resources return 200 |
| FB-017 | Protected APIs use 302 instead of JSON 401 | BLOCKED | Session-auth contract, not intentionally tested as API contract |
| FB-018 | No rate limiting observed | FAIL/POTENTIAL | Source inspection found no Django throttle |
| FB-019 | Oversized question has no explicit limit | FAIL/POTENTIAL | 20k-character repeated input reached chat pipeline |
| FB-020 | Duplicate same-chat behavior not verified | NOT TESTED | No same-active-chat duplicate run |
| FB-021 | Browser document deletion | NOT TESTED | Existing data protected |
| FB-022 | Dark/light theme | NOT TESTED | Settings opened but no switching assertion |
| FB-023 | Loading/error UI states | PARTIAL | Done/chat controls executed; loading indicators not asserted |

## P3

| ID | Finding | Status |
|---|---|---|
| FB-024 | 390 px responsive layout passed | PASS |
| FB-025 | Wrong HTTP methods return 405 | PASS |
| FB-026 | Foreign chat ownership returns 404 | PASS |
| FB-027 | Empty chat whitespace is rejected 400 | PASS |
| FB-028 | No-document chat answer is safe and source-free | PASS |

## Fixed or Improved

| ID | Finding | Status | Evidence |
|---|---|---|---|
| FB-029 | Ollama model default changed to `qwen3:1.7b` in source | IMPROVED | Existing diff; live Ollama exposes both qwen and gemma |
| FB-030 | New unit tests cover embedding/filter/upload/Ollama parsing | IMPROVED | 67-test suite passed |

No prior P1 bug is recorded as fixed by a source implementation unless it is the model-default consistency improvement.

## Remaining Regression Recommendations

1. Add a regression test for zero-chunk extraction.
2. Add a response-body safety test for corrupt PDF paths.
3. Add model-failure exception tests to assert 503/500 distinction.
4. Add clear-history and account-delete vector-purge tests.
5. Add `/api/chat/` contract test or remove the route.
6. Add live Ollama ground-truth document tests.
