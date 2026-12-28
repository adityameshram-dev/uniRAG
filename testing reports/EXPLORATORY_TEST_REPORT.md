# UniRAG Exploratory Test Report

**Test date:** 2026-12-24
**Build/source:** Local Django 5.2.17 workspace
**Environment:** Isolated temporary desktop SQLite and media root
**Tester:** AI exploratory QA session
**Duration:** 60-minute charter plan; probes executed in bounded isolated session
**Browser:** Prior real Chromium Playwright evidence; this session also used Django test-client probes

## Session Summary

| Charter | Coverage | Outcome |
|---|---|---|
| S1 — Document ingestion edge fixtures | Covered | Empty, corrupt, password-protected, 80-page, and scanned-style PDFs exercised |
| S2 — Chat questions and repeated input | Covered | No-document, long, unrelated, Hindi, Marathi, Hinglish, repeated queries exercised |
| S3 — Error-state and interrupted operations | Partial | Ollama, embedding, and unexpected exception states simulated; real service interruption not run |
| S4 — Delete/refresh/concurrency behavior | Partial | Wrong-method and no-active-chat states checked; real browser refresh/deletion and concurrent operations not executed |

## Charter 1

**Explore PDF and upload ingestion**

> Explore document ingestion with empty, corrupt, password-protected, scanned-style, duplicated, and large safe PDFs to discover false success states, crashes, and leakage.

**Resources**

- Temporary desktop SQLite database
- Temporary `LOCALAPPDATA` media root
- Isolated test account
- 0-page, corrupt, AES password-protected, text-style scanned, 80-page PDFs
- Django test client

**Coverage:** 80%

### S1-001 - Empty PDF marked completed

**Tag:** BUG

**Severity:** P1

**Action**

1. Create a valid zero-page PDF.
2. Upload it as PDF.
3. Call `/workspace/done/` for the returned chat.

**Observed**

- Upload: HTTP 200, `success:true`.
- Done: HTTP 200, status `completed`, `text_preview:""`.
- Processing log: `No chunks produced ...; skipping embedding and indexing.`

**Expected**

- A completed text extraction status must require at least one usable chunk or a clear no-text/no-indexed-content status.
- It should not be returned as a normal successful extraction.

**Evidence**

The result was:

```json
{
  "success": true,
  "results": [
    {
      "filename": "empty.pdf",
      "type": "pdf",
      "status": "completed",
      "text_preview": ""
    }
  ]
}
```

**Regression idea**

Integration test asserting no zero-chunk PDF is reported as completed and no FAISS vector is added.

### S1-002 - Corrupt PDF exposes absolute server path

**Tag:** BUG

**Severity:** P1

**Action**

1. Upload a file with PDF extension and corrupt PDF contents.
2. Call `/workspace/done/`.

**Observed**

- Done: HTTP 400.
- Per-file status: `error`.
- Error text contained the full temporary server path to the uploaded file.

**Information included**

The error began with:

```text
Failed to open file 'C:\Users\ACER\AppData\Local\Temp\...'
```

**Expected**

- Return a stable, sanitized message such as `Could not read PDF. The file may be corrupt or password-protected.`
- Log the absolute path only in server-side logs.

**Regression idea**

API test asserting no `C:\`, `/tmp/`, local username, or repository path appears in JSON.

### S1-003 - Password-protected PDF returns a generic per-file error

**Tag:** NOTE

**Severity:** P2

**Action**

1. Create an AES-encrypted PDF requiring a password.
2. Upload and process it.

**Observed**

- Upload: HTTP 200.
- Done: HTTP 400.
- Error: `document closed or encrypted`.

**Assessment**

Failure is controlled and not a crash, but the message is implementation-facing and not specific enough for a user. It does not state that a password is required or that password-protected PDFs are unsupported.

### S1-004 - Scanned-style PDF without OCR can appear extracted

**Tag:** RISK

**Severity:** P1

**Action**

1. Create a PDF containing visual text-like content rather than normal selectable text.
2. Upload and process it.

**Observed**

- Upload: HTTP 200.
- Done: HTTP 200.
- The test text was returned through normal extraction.

**Assessment**

This fixture was not a real scanned image and does not prove OCR behavior. A real scanned PDF remains unverified. The missing scanned-PDF/OCR fallback is a known risk.

### S1-005 - 80-page safe PDF processes

**Tag:** NOTE

**Severity:** P2

**Action**

1. Generate an 80-page text PDF.
2. Upload and process it.

**Observed**

- Upload: HTTP 200.
- Done: HTTP 200.
- Processing completed and returned a text preview.

**Assessment**

This proves basic large-but-safe processing, not a production-scale or memory stress result.

### S1-006 - Duplicate upload behavior

**Tag:** NOTE

**Severity:** P2

**Action**

1. Upload the same original name/type twice without a chat ID.
2. Observe returned chat IDs.

**Observed**

- Both requests returned success.
- The first and second request created different chat IDs.
- A same-chat duplicate case was not exercised.

**Assessment**

The no-chat flow can be interpreted as a new chat, so it is not evidence of a duplicate within one chat.

## Charter 2

**Explore chat input and no-document behavior**

> Explore chat questions with no document, empty input, extremely long text, unrelated topics, repeated questions, Hindi, Marathi, and Hinglish to discover answer and state issues.

**Coverage:** 75%

### S2-001 - No-document chat returns a safe 200 no-result

**Tag:** NOTE

**Severity:** P2

**Observed**

- HTTP 200
- `success:true`
- Answer: `I can't find related content in the uploaded documents.`
- Empty sources/chunks
- A chat record and both messages were created

**Assessment**

The no-result contract is safe and consistent. It does not leak internal index details.

### S2-002 - Empty whitespace-only question is rejected

**Tag:** NOTE

**Severity:** P3

**Observed**

- HTTP 400
- `No question provided.`

**Assessment**

Correct validation.

### S2-003 - Extremely long question

**Tag:** RISK

**Severity:** P2

**Action**

Submitted a repeated sentence approximately 20,000 characters.

**Observed**

- HTTP 200 no-result rather than 413/validation
- Chat and assistant messages were saved
- Query metadata contained the full/repeated text

**Assessment**

No explicit maximum question length was enforced. The system creates chat history and performs embedding/retrieval for oversized input. This is a possible memory, latency, and cost risk.

### S2-004 - Unrelated question

**Tag:** NOTE

**Severity:** P2

**Observed**

- HTTP 200 no-result
- No sources

**Assessment**

Correct behavior for an empty test index.

### S2-005 - Hindi, Marathi, and Hinglish questions

**Tag:** NOTE

**Severity:** P2

**Observed**

- Each returned HTTP 200 no-result
- Hindi/Marathi text was preserved in `search_query`
- No incorrect unrelated answer was returned

**Assessment**

No-document behavior is consistent across scripts. Grounded multilingual answers require an indexed multilingual fixture and live RAG verification.

### S2-006 - Repeated identical questions

**Tag:** NOTE

**Severity:** P2

**Observed**

- Both submitted questions returned HTTP 200 no-result.
- No duplicate side-effect response was tested.

**Assessment**

Repeated questions create separate chat IDs when no chat ID is supplied. A client resending a question with the same chat ID should be tested for idempotency and duplicate message behavior.

## Charter 3

**Explore missing Ollama, missing embeddings, and interrupted operations**

**Coverage:** 60%

### S3-001 - Missing Ollama simulation

**Tag:** BUG

**Severity:** P1

**Action**

Injected `LLMConnectionError` through `RAGService.answer`.

**Observed**

- HTTP 503
- Error: `LLM backend offline. Please check that Ollama is running.`
- No internal Ollama URL or stack trace in JSON

**Assessment**

This is a clear, safe failure contract. It was a controlled simulation, not a live service stop.

### S3-002 - Missing embedding model simulation

**Tag:** BUG

**Severity:** P1

**Action**

Injected `EmbeddingError`.

**Observed**

- HTTP 500
- Error: `I can't find related content in the uploaded documents.`

**Assessment**

An unavailable embedding model is not a no-document state and should not be reported as no related content. The user is misled.

### S3-003 - Unexpected interruption simulation

**Tag:** RISK

**Severity:** P1

**Action**

Injected `RuntimeError` into `RAGService.answer`.

**Observed**

- HTTP 500
- Generic: `An unexpected error occurred while answering.`
- No secret/internal detail in the JSON

**Assessment**

Controlled crash behavior is sanitized, but the UI should preserve a retryable state and not create a half-complete chat response.

## Charter 4

**Explore refresh, delete, repeated operations, and state transitions**

**Coverage:** 20%

### S4-001 - Done before active chat

**Tag:** NOTE

**Observed**

- HTTP 200
- `no_pending:true`
- `no_new_files:true`
- Empty results

**Assessment**

Friendly no-op behavior.

### S4-002 - Wrong HTTP methods

**Tag:** NOTE

**Observed**

- `GET /workspace/upload/`: 405
- `GET /workspace/chat/`: 405

**Assessment**

Method rejection is correct.

### S4-003 - Real refresh/deletion/interruption

**Tag:** RISK

**Status:** Not executed

Not attempted:

- Refresh during upload
- Refresh during extraction
- Browser back/forward
- Delete while processing
- Concurrent duplicate POST
- Double-submit Done
- Real Ollama stop/start
- Real missing embedding model

These are deferred until isolated browser/server fixtures can reliably prove state transitions.

## Confirmed Defect Register

| ID | Severity | Status | Summary |
|---|---|---|---|
| EX-001 | P1 | Confirmed | Empty PDF is marked `completed` despite no chunks |
| EX-002 | P1 | Confirmed | Corrupt PDF error exposes absolute filesystem path |
| EX-003 | P1 | Confirmed | Missing embedding model is reported as no-document content |
| EX-004 | P1 | Potential | No explicit maximum query length; oversized text creates chat history |
| EX-005 | P1 | Unconfirmed | Scanned-PDF/OCR fallback behavior |
| EX-006 | P2 | Confirmed | Protected PDF error uses implementation-facing text |
| EX-007 | P2 | Unconfirmed | Refresh/delete/interruption state transitions |

## Reproducibility Summary

### EX-001

```powershell
python manage.py shell
```

Create a one-page/zero-text PDF, upload it through `/workspace/upload/`, then POST `/workspace/done/`.

### EX-002

Upload a `.pdf` whose bytes do not contain a valid PDF, then POST `/workspace/done/`.

### EX-003

Patch or replace `RAGService.answer` with an `EmbeddingError` and POST `/workspace/chat/`.

## Data Safety

- Existing repository media was not deleted.
- All edge PDFs were created in a temporary fixture directory.
- The exploratory probe used a temporary desktop SQLite/LOCALAPPDATA root.
- The probe account and temporary root were cleaned or scheduled for cleanup.
- No real existing Ollama model files or embeddings were altered.

## Debrief

**Coverage**

- 80% document-ingestion charter
- 75% chat-input charter
- 60% service-failure charter
- 20% refresh/delete charter

**What surprised**

- Empty PDFs are uploaded and processed successfully at the HTTP level.
- Corrupt-PDF errors include absolute server paths.
- Missing embedding model may be indistinguishable from no-document retrieval.

**Follow-up**

1. Add a red-then-green regression test for zero-chunk PDFs.
2. Sanitize corrupt/protected PDF API errors.
3. Separate model-infrastructure failures from no-result fallback.
4. Add a maximum question length and test it.
5. Add isolated real-browser refresh/delete/interruption scenarios.
