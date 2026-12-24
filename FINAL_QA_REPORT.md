# UniRAG Final QA Report

**Audit date:** 2026-12-24
**Audit type:** Evidence-based final regression and project review
**Build/source:** Django 5.2.17, SQLite desktop mode
**Application URL used:** `http://127.0.0.1:8766` and prior `http://127.0.0.1:8765`

## 1. Executive Assessment

UniRAG has a solid deterministic RAG unit/integration foundation but is not release-ready for production or a complete desktop distribution.

The result is mixed:

- **PASS:** 67 Django tests.
- **PASS:** Standalone multilingual and FAISS isolation suite.
- **PASS:** Django migration and system checks.
- **PASS:** Real login, dashboard, popup navigation, PDF upload feed, chat submission, and 390 px mobile layout in Chromium.
- **PASS:** Live Ollama service availability and short two-token generation.
- **FAIL:** Empty PDF handling false-success.
- **FAIL:** Corrupt/PDF password error handling and information leakage.
- **FAIL:** Missing embedding model is presented as no-document content.
- **FAIL:** `/api/chat/` remains a placeholder rather than RAG.
- **FAIL:** Clear history does not purge vectors/session uploads.
- **BLOCKED:** End-to-end grounded document-to-answer verification.
- **NOT TESTED:** OCR, MySQL, desktop packaged app, real password/reset delivery, document deletion, concurrent processing, performance soak, real deployment.

This audit does **not** claim that UniRAG is 100% bug-free.

## 2. Regression Results

| Area | Classification | Evidence |
|---|---|---|
| Django suite | PASS | 67 tests ran in 12.272 seconds with no failures |
| Table analysis | PASS | Included in the 67-test run |
| Migration drift | PASS | `makemigrations --check --dry-run`: no changes detected |
| Django system check | PASS | 0 issues |
| Embedding dimension | PASS | BGE-M3 1024 float32 |
| Cross-language embedding | PASS | EN-HI 0.8250, EN-MR 0.8323 |
| Cross-language retrieval | PASS | English/Hindi/Marathi synthetic retrieval passed |
| User/chat isolation | PASS | Synthetic isolation passed |
| Ollama response parsing | PASS | Mocked response tests passed |
| Live Ollama | PASS | Short generation calls succeeded |
| Frontend login/dashboard | PASS | Chromium execution |
| Frontend popup navigation | PASS | Profile, Settings, History, Privacy, About, Help |
| Frontend mobile layout | PASS | 390 px scroll width equals client width |
| Missing/invalid API parameters | PASS | JSON 400 and HTML/method validation observed |
| Foreign chat authorization | PASS | 404 for foreign chat resources |
| CSRF protection | PASS | Workspace POST routes rejected without CSRF |
| Empty PDF | FAIL | Marked completed despite no chunks |
| Corrupt PDF error | FAIL | Absolute filesystem path in JSON |
| Password-protected PDF | FAIL | User-facing implementation term `document closed or encrypted` |
| Legacy `/api/chat/` | FAIL | Dummy response |
| Clear history cleanup | FAIL | Chat/history cleanup path does not purge all vector/session state |
| Embedding infrastructure error | FAIL | Sanitized into no-document answer |
| Complete grounded RAG answer | BLOCKED | Existing scoped vector probe returned no answer and 0 sources |
| OCR/real scanned PDF | BLOCKED | Not executed |
| MySQL | NOT TESTED | SQLite mode only |
| Desktop packaged executable | NOT TESTED | No packaged run |
| Audio extraction | NOT TESTED | Whisper not executed |
| Image extraction | NOT TESTED | BLIP/EasyOCR not executed |
| Live SMTP reset | NOT TESTED | No email delivery test |
| Account deletion with real vectors | NOT TESTED | No real cleanup integration run |
| Browser document deletion | NOT TESTED | Existing data protected |
| Production load/performance soak | NOT TESTED | Bounded local measurements only |

## 3. Prior Bug Verification

### FIXED

No prior P0/P1 functional bug was conclusively fixed.

The model default changed from `gemma2:2b` to `qwen3:1.7b`. This is a configuration/code consistency improvement, not verification of a fixed RAG answer bug.

### UNRESOLVED

1. `/api/chat/` remains a placeholder.
2. Clear-history remains vector/session cleanup incomplete.
3. Committed secret key and MySQL password remain in settings.
4. Desktop FAISS paths remain repository-relative while a desktop vectorstore path is configured.
5. BLIP model path remains machine-specific.
6. Empty/non-producing extraction remains false-success.
7. Corrupt PDF errors expose absolute paths.
8. Missing embedding model is misclassified as no-document evidence.
9. Password-protected PDF error is implementation-facing.
10. OCR fallback for real scanned PDFs is absent.
11. Query length is not bounded.
12. 201 and JSON 401 contracts are absent where API consumers may expect them.

## 4. Backend and Frontend Integration

### Backend PASS

- Authentication and session routes.
- Workspace JSON validation.
- Foreign-chat ownership checks.
- Profile/settings/privacy/history JSON shapes.
- CSRF protection on workspace POST routes.
- FAISS and metadata isolation in deterministic tests.

### Frontend PASS

- Login and dashboard.
- Profile and workspace popups.
- PDF feed appearance.
- Chat submission controls.
- 390 px responsive width.

### Integration FAIL/BLOCKED

- Upload feed appeared before extraction completion was proven.
- Chat submissions did not prove grounded answer correctness.
- Real scoped existing-index RAG query returned no answer and no sources after 27.131 seconds.
- Live answer took 24.640 seconds for LLM generation even though no sources were retained.
- Browser chat 500 console observations occurred with missing metadata state.

## 5. Complete Document-to-Answer Pipeline

The pipeline was not fully verified end-to-end:

| Stage | Result |
|---|---|
| File save/upload | PASS in browser/API probes |
| PDF extraction | PARTIAL: text and edge fixtures exercised |
| Cleaning/chunking | PASS for deterministic table and chunk tests |
| Embedding | PASS for 1024-dimensional local model |
| FAISS indexing | PASS in synthetic/unit tests |
| Metadata/index consistency | PASS in deterministic tests |
| Scoped retrieval | PASS synthetic isolation |
| Real existing-index retrieval | BLOCKED: no sources returned |
| Ollama grounded answer | BLOCKED: no indexed answer fixture returned |
| Source attribution | NOT VERIFIED end-to-end |

## 6. Multilingual Results

PASS:

- English/Hindi/Marathi/English cross-language embedding.
- Hindi and Marathi no-answer handling.
- Metadata Hindi/Marathi detection.
- Cross-language retrieval simulation.

NOT TESTED LIVE:

- Real document extraction plus live grounded answer in Hindi/Marathi.
- Hinglish answer quality.
- Romanized Hindi live grounding.

## 7. Security Assessment

PASS:

- Protected routes require login.
- Foreign chat resources return 404.
- CSRF is enforced on workspace POST.
- Download/deletion endpoints require login.

FAIL or unresolved:

- Hardcoded Django secret and MySQL password.
- `/api/chat/` is anonymous and CSRF-exempt.
- No API 401 contract; protected routes redirect 302.
- No rate limiting observed.
- Corrupt-PDF errors expose absolute paths.
- Real reset-token abuse and password spray were not tested.
- Admin route authorization was not tested.

## 8. Performance Assessment

Measured:

- Warm login page: 60-93 ms.
- 80-page PDF processing: basic success but no performance target.
- Cold BGE-M3 load: +1.50 GB RSS.
- Warm embedding: approximately 143-153 ms for 4 chunks.
- Synthetic FAISS top-5 search: 2.7 ms.
- Small live Ollama response: 401-483 ms.
- Existing-index scoped RAG probe: 27.131 seconds, but no answer/source.

The 27-second probe included 24.640 seconds of LLM generation. This is not a representative successful answer benchmark.

## 9. Release Recommendation

**NO-GO** for production and desktop release until P0/P1 findings are resolved and re-tested.

Minimum release blockers:

1. Fix and test empty/no-chunk documents.
2. Sanitize corrupt/password PDF errors.
3. Separate embedding/model failures from no-result answers.
4. Implement or remove `/api/chat/`.
5. Complete clear-history/account-delete vector cleanup.
6. Move secrets into environment/configuration.
7. Confirm real desktop vectorstore and BLIP model paths.
8. Complete real PDF-to-answer and live Ollama grounded testing.

## 10. Honest Coverage Limitations

Not performed:

- Full browser suite with Playwright test runner.
- Real scanned PDF OCR.
- Real image/audio extraction.
- MySQL database.
- Packaged desktop app.
- 100 MB uploads.
- Concurrency and lost-reply testing.
- Load/soak and memory-leak duration.
- Production monitoring and deployment.
