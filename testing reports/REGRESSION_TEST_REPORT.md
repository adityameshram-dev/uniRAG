# UniRAG Regression Test Report

**Execution date:** 2026-12-24
**Environment:** Local Windows, Django 5.2.17, SQLite desktop mode
**Source modification:** None during final audit

## 1. Automated Backend Regression

Command:

```powershell
$env:UNIRAG_DESKTOP="1"
python manage.py test apps.RAG.tests apps.RAG.test_table_analysis apps.workspace.tests apps.accounts.tests
```

Result:

- 67 tests discovered
- 67 passed
- 0 failures
- 12.272 seconds

### Pass Areas

- Authentication
- Workspace rendering
- Chat title/message behavior
- Short-term and long-term memory
- Query rewriting
- Ollama mocked parsing
- Embedding dimension validation
- FAISS isolation
- FAISS rebuild preservation
- DOCX table analytics
- Multilingual metadata and prompt behavior

## 2. Standalone Multilingual Regression

Command:

```powershell
$env:UNIRAG_DESKTOP="1"
python test_multilingual.py
```

Result:

- Embedding dimensions: PASS
- FAISS index dimension: PASS
- Cross-language retrieval: PASS
- User/chat isolation: PASS
- No-answer detection: PASS

The real existing index reported 321 vectors during this run.

## 3. Migration and System Regression

Commands:

```powershell
python manage.py makemigrations --check --dry-run
python manage.py check
```

Result:

- No migration changes detected
- Django system check found 0 issues

## 4. Browser Regression

Prior Chromium execution:

| Check | Result |
|---|---|
| Open application | PASS |
| Login | PASS |
| Dashboard | PASS |
| Profile popup navigation | PASS |
| Settings/History/Privacy/About/Help | PASS |
| Valid PDF feed | PASS |
| Mobile 390 px layout | PASS |
| English/Hindi/Marathi question submission | PASS submission only |
| Chat answer correctness | NOT TESTED |
| Document deletion | NOT TESTED |
| Multiple PDF upload | NOT TESTED |
| Loading indicators | NOT TESTED |
| Dark/light mode | NOT TESTED |
| Empty states | NOT TESTED |

Console result:

- 0 JavaScript page errors in the final run
- 0 failed network requests
- 1 HTTP 400 console message from invalid `.txt` probe

## 5. API Regression

Executed via Django test client:

| Check | Result |
|---|---|
| Missing upload file | PASS |
| Wrong upload method | PASS 405 |
| Valid upload | PASS |
| Missing chat question | PASS 400 |
| Invalid top_k | PASS 400 |
| Foreign chat access | PASS 404 |
| CSRF enforcement | PASS 403 |
| Legacy malformed JSON | PASS 400 |
| Legacy valid JSON | PASS placeholder 200 |
| Empty FAISS chat | FAIL 500 |
| Missing Ollama | PASS/controlled 503 |
| Missing embedding | FAIL misclassification |

## 6. Prior Bug Re-Verification

| Prior ID | Retest | Result |
|---|---|---|
| B-001 `/api/chat/` dummy | Source/API | FAIL unresolved |
| B-002 clear history vectors | Source | FAIL unresolved |
| B-003 secret credentials | Source | FAIL unresolved |
| B-004 desktop vectorstore | Source | FAIL unresolved |
| B-005 BLIP path | Source | FAIL unresolved |
| B-006 empty document false-success | Exploratory run | FAIL unresolved |
| B-007 delete-chat purge | Source | NOT RETESTED with vectors |
| B-008 clear-history session state | Source | FAIL unresolved |
| P-001 scanned PDF OCR | No real OCR fixture | BLOCKED |
| P-002 audio model | Not executed | NOT TESTED |
| P-003 size/MIME | Partial static/API | NOT COMPLETE |
| P-006 MySQL | SQLite only | NOT TESTED |
| P-007 live Ollama | Short live call | PARTIAL PASS |
| P-009 browser suite | Real browser smoke | PARTIAL PASS |
| P-010 SMTP | No email | NOT TESTED |
| P-011 rate limiting | Source inspection | NOT OBSERVED |
| P-012 privacy deletion | API probe only | NOT COMPLETE |
| P-014 `/api/chat/` CSRF | API probe | FAIL unresolved |

## 7. Live RAG Regression

Read-only queries were attempted against the existing 321-vector index:

1. Fake chat/user query:
   - 2.1974 seconds
   - No sources/chunks
   - No-document answer

2. Existing metadata `chat_id/user_id` scoped query:
   - 27.1313 seconds
   - 0 sources
   - 0 chunks retained
   - No-document answer
   - 24.6404 seconds reported for LLM generation

Classification:

- **Retrieval isolation:** PASS
- **Live LLM reachability:** PASS
- **Complete grounded document answer:** BLOCKED/FAIL

## 8. Coverage Status

PASS:

- Deterministic unit/integration behavior
- Multilingual retrieval simulation
- Table analysis
- Chat ownership
- Browser smoke

BLOCKED:

- Real OCR
- Real desktop executable
- Real grounded RAG answer
- Real account/vector purge

NOT TESTED:

- MySQL
- Audio
- Image extraction
- SMTP
- Load soak
- Concurrent refresh/delete
- Document deletion in browser
