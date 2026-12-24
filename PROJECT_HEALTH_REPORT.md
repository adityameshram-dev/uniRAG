# UniRAG Project Health Report

**Assessment date:** 2026-12-24
**Scope:** Code, test suite, API, browser smoke, multilingual RAG, performance, security, and unresolved QA findings

## 1. Overall Health

**Health rating: AMBER-RED**

UniRAG has useful implementation depth and a growing deterministic test suite. It is not yet safe for a production or packaged release.

| Dimension | Rating | Summary |
|---|---|---|
| Unit tests | AMBER | 67 passing, but coverage is only 52% with an 80% gate |
| Integration tests | AMBER | Strong RAG logic, weak real ingestion/persistence coverage |
| API | AMBER-RED | Most validation works; FAISS empty state and legacy chat are unresolved |
| Frontend | AMBER | Core login/workspace navigation works; full journeys unverified |
| RAG retrieval | AMBER | Isolation and no-result behavior pass; live grounded answer blocked |
| Multilingual | GREEN-AMBER | Synthetic cross-language retrieval passes; live grounded answers unverified |
| Security | RED | Secrets and legacy public chat remain |
| Performance | AMBER-RED | Fast synthetic search, heavy cold model load and repeated PDF extraction |
| Desktop packaging | RED/UNKNOWN | Vectorstore and machine-specific model paths |
| CI/CD | RED | No CI configuration observed |

## 2. Strengths

1. Django system checks and migrations pass.
2. 67 Django tests pass.
3. Table, memory, FAISS isolation, and Ollama mocked parsing tests exist.
4. Multilingual synthetic retrieval passes.
5. Foreign chat resources return 404.
6. CSRF protection works on workspace POST endpoints.
7. Chromium login/dashboard/navigation smoke passes.
8. No synthetic cross-user retrieval leak was found.
9. Live Ollama service is reachable.

## 3. Critical Risks

### Data and Isolation

- Clear history and account deletion cleanup must be proven against disk and FAISS.
- The desktop vectorstore location can differ from the configured user data directory.
- Vector and metadata operations have best-effort failure handling.

### Document Integrity

- Empty PDFs can be marked completed.
- Corrupt PDFs return absolute local paths.
- Scanned-PDF OCR fallback is unverified.
- Password-protected PDFs use implementation-facing errors.

### RAG Correctness

- The existing scoped RAG query did not produce a grounded answer.
- Live grounded multilingual answers were not verified.
- Missing embedding infrastructure can return a misleading no-document result.

### Security

- Hardcoded Django and MySQL secrets.
- `/api/chat/` placeholder and anonymous CSRF exemption.
- No observed rate limiting.

### Performance

- BGE-M3 cold load raised RSS to approximately 1.9 GB.
- PDF text and page extraction appeared to repeat work.
- Full existing-index live RAG took 27.131 seconds with no retained sources.

## 4. Test Automation Health

**Status:** AMBER

The suite is primarily Python/Django TestCase:

- 67 tests pass.
- 52% measured coverage.
- No CI pipeline.
- No browser test runner artifact in the repository.
- No k6/Lighthouse performance gate.
- No MySQL test matrix.
- No real live-model CI gate.

The 80% coverage gate is active in `.coveragerc`, but it currently exits nonzero at 52%.

## 5. Release Gate Status

| Gate | Status |
|---|---|
| Deterministic backend suite | PASS |
| Migration/system check | PASS |
| Multilingual deterministic suite | PASS |
| Security gate | FAIL |
| Complete RAG live smoke | BLOCKED |
| OCR/audio/image live suite | BLOCKED |
| Desktop packaged app | NOT TESTED |
| Browser deletion/upload journey | NOT TESTED |
| MySQL matrix | NOT TESTED |
| Performance budgets | NOT TESTED |
| Cleanup/integrity suite | FAIL |

## 6. 30-Day Priorities

### Week 1

1. Remove or route `/api/chat/` to real RAG.
2. Fix secret/config handling.
3. Fix empty-PDF false-success.
4. Sanitize corrupt PDF errors.
5. Fix missing-embedding error classification.

### Week 2

1. Add clear-history/vector/account deletion integration tests.
2. Align desktop FAISS and media paths.
3. Add real scanned-PDF and OCR fallback tests.
4. Add maximum query length validation.

### Week 3

1. Add live Ollama grounded test documents.
2. Add Hindi/Marathi/Hinglish answer verification.
3. Add browser upload/process/chat/delete regression suite.
4. Add MySQL test matrix.

### Week 4

1. Configure CI and coverage gate.
2. Add desktop smoke.
3. Add performance budgets for startup, extraction, embedding, and RAG.
4. Run final go/no-go audit.

## 7. Residual Risk

Even after fixes, residual risk remains because live model output is probabilistic and browser/OCR/audio/desktop scenarios cannot be proven without execution. The project should not be represented as 100% bug-free.
