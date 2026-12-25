# UniRAG Unit Test Report

**Report date:** 2026-12-24  
**Scope:** Existing Python/Django test suite and saved coverage evidence  
**Application source changes for the reported unit-test work:** None  
**Execution policy for this report:** Existing results reviewed; tests were not rerun

## 1. Executive Summary

The retained QA results report **67 tests discovered, 67 passed, and 0 failures**. The project health record reports a **52% coverage baseline** against an **80% configured minimum**. The coverage gate reportedly exited nonzero as expected because the measured result was below the threshold.

The threshold configuration is present in `[.coveragerc](.coveragerc)`. However, no `.coverage` data file, coverage HTML/XML report, or raw test-run log was found in the repository during this review. Therefore, the test count and 52% measurement can be reported from the retained regression/health reports, but cannot be independently recomputed from raw artifacts here. **Coverage did not meet the configured threshold.**

## 2. Testing Objectives

- Record the verified scope of the existing Django unit and integration-style tests.
- Confirm which test modules and test categories are represented.
- Document the reported execution and coverage-gate outcomes without rerunning tests.
- Identify high-value application areas with no dedicated tests in the inspected test files.
- State evidence gaps and limitations so reported results are not overstated.

## 3. Test Environment and Execution

The retained regression report records this run:

```powershell
$env:UNIRAG_DESKTOP="1"
python manage.py test apps.RAG.tests apps.RAG.test_table_analysis apps.workspace.tests apps.accounts.tests
```

| Environment detail | Recorded value |
|---|---|
| Operating system | Windows |
| Python | 3.13.5 |
| Django | 5.2.17 |
| Database mode | SQLite desktop mode |
| Runner | Django test runner (`manage.py test`) |
| Test result | 67 discovered; 67 passed; 0 failures |
| Duration | 12.272 seconds |
| Coverage configuration | `[.coveragerc](.coveragerc)` |

The environment and run figures above come from `[REGRESSION_TEST_REPORT.md](REGRESSION_TEST_REPORT.md)`. That report is the retained execution record; the raw console transcript was not present in the repository.

## 4. Test Files Inspected

| File | Test scope observed |
|---|---|
| [`apps/RAG/tests.py`](apps/RAG/tests.py) | Retrieval filters and query embedding validation; Ollama response parsing and request/error handling; short- and long-term memory; query rewriting; RAG pipeline/service behavior; multilingual metadata, prompts, fallback behavior, FAISS isolation/manifest/rebuild behavior. |
| [`apps/RAG/test_table_analysis.py`](apps/RAG/test_table_analysis.py) | DOCX extraction and cleaning, table-aware chunking, table analytics, and a scoped RAG pipeline table-analysis case. |
| [`apps/workspace/tests.py`](apps/workspace/tests.py) | Workspace page rendering; chat-scoped configuration/filter behavior; upload validation; chat-message editing; chat title generation and refresh. |
| [`apps/accounts/tests.py`](apps/accounts/tests.py) | Login page rendering, successful signup, and login with an existing user. |

The inspected `apps/RAG/tests.py` contains a mixture of focused unit tests and database-backed/pipeline integration-style tests. The reported count of 67 covers the four modules in the command, not only isolated unit tests.

## 5. Test Categories and Coverage of Behavior

### Represented in the inspected tests

- **Authentication basics:** login page, signup, and successful login.
- **Workspace/chat behavior:** workspace rendering, message edits, title generation and persistence refresh.
- **Upload validation:** a valid extension/type combination, missing file, unknown type, and extension/type mismatch.
- **RAG retrieval helpers:** empty-query rejection, generated-vector shape/type/finite-value validation, and document/file-type/user/chat filters.
- **Ollama client behavior:** response parsing, invalid response payloads, timeout validation, request options, and classification of connection, timeout, and API errors using doubles.
- **Memory and query rewriting:** in-memory history, database history loading, clearing the short-term session buffer, long-term memory retrieval/deduplication/extraction, and follow-up query rewriting.
- **Pipeline and multilingual behavior:** selected RAG pipeline cases, language metadata and prompt behavior, fallback behavior, scoped FAISS search, and FAISS manifest/rebuild cases.
- **DOCX/table behavior:** extraction/cleaning, row-preserving chunking, analytical questions, and scoped table records.

### Not established by these tests

The presence of tests in a category does not demonstrate full functional coverage. For example, mocked Ollama interactions validate client behavior but do not establish that a live Ollama deployment or complete grounded RAG flow works.

## 6. Actual Results

| Measure | Result | Evidence and qualification |
|---|---:|---|
| Tests discovered | 67 | Recorded in `REGRESSION_TEST_REPORT.md`; raw runner output not retained. |
| Passed | 67 | Recorded in `REGRESSION_TEST_REPORT.md`. |
| Failed | 0 | Recorded in `REGRESSION_TEST_REPORT.md`; this report does not include a separate raw failure summary. |
| Duration | 12.272 seconds | Recorded in `REGRESSION_TEST_REPORT.md`. |
| Coverage baseline | 52% | Recorded in `PROJECT_HEALTH_REPORT.md` and the retained QA summary; coverage artifacts unavailable for recomputation. |
| Configured threshold | 80% | Directly verified in `.coveragerc` (`fail_under = 80`). |
| Coverage gate | Nonzero exit, as expected | Recorded in the supplied/retained QA results; no raw coverage command transcript or exit-code log was found. |
| Threshold met? | **No** | 52% is below 80%. |

No tests or coverage commands were rerun for this report. The pass count, measured percentage, and gate exit status are presented as existing recorded results—not as results newly generated during report preparation.

## 7. Coverage Configuration

The checked-in `[.coveragerc](.coveragerc)` specifies:

```ini
[run]
branch = True
source =
    apps
    uniRAG
omit =
    */migrations/*
    */tests.py
    */test_*.py
    */__pycache__/*

[report]
fail_under = 80
show_missing = True
skip_covered = True
```

This enables branch measurement, limits collection to `apps` and `uniRAG`, omits migrations and test files, and sets an 80% minimum. The run command/options used to generate the recorded 52% result are not present in the retained raw evidence, so this report does not claim that every configured source path was included in that particular execution.

## 8. Modules Requiring Additional Tests

No usable per-file coverage report was available. The list below means **no dedicated tests for these areas were found in the inspected project test modules**, or only narrow/indirect tests were found; it does not mean these modules have exactly 0% coverage.

| Area / modules | Current evidence | Recommended additional coverage |
|---|---|---|
| Document extraction: `apps/documents/extractors/pdf_extractor.py`, `audio_extractor.py`, `image_extractor.py`, `detector.py`, and `apps/documents/extractor.py` | No dedicated extractor test module was found in the inspected app test inventory; DOCX extraction is exercised in a focused table-analysis test. | Valid, empty, malformed, encrypted, unsupported, and boundary-sized input cases; deterministic external-tool doubles; verify error classification and cleanup. |
| OCR and preprocessing: `apps/RAG/preprocessing/cleaner/pdf.py`, `image.py`, `audio.py`, `clean.py`, and language/metadata helpers | Some metadata/language behavior is tested; no direct OCR/audio/image extraction suite was found. | OCR success/no-text/failure cases, scanned-document paths, language/script edge cases, and sanitized failures. |
| Chunking and embedding: `apps/RAG/chunking/*`, `apps/RAG/embeddings/embedding_model.py`, `generator.py` | Query embedding validation is covered; document chunking coverage exists for DOCX tables only. | Chunk boundaries, empty/long text, overlap invariants, batching, model-load failures, dimensionality, and deterministic embedding contracts. |
| Vector index and retrieval: `apps/RAG/vectorstore/index.py`, `faiss_store.py`, retrieval loader/search/reranker/context/metadata modules | Selected FAISS isolation, manifest, and rebuild behavior is tested. | Persistence/reload, empty/corrupt index, metadata consistency, deletion/update, search ranking/ties, reranking, and recovery/error paths. |
| RAG pipeline/service: `apps/RAG/pipeline.py`, `retrieval/rag_service.py`, prompt/context modules | Selected pipeline/service cases exist, including table analysis and no-evidence behavior. | Full stage-boundary cases with controlled dependencies; propagation/classification of extraction, embedding, retrieval, and LLM failures; verify provenance and no-answer behavior. |
| Workspace service and models: `apps/workspace/services/upload_service.py`, `models.py`, and broader `views.py` behavior | Several validation cases and selected chat/edit/title behaviors are tested. | Upload lifecycle and rollback, duplicate/large files, document deletion, chat ownership, empty history, and persistence consistency. |
| Chat application: `apps/chat/services.py`, `views.py`, and `urls.py` | No dedicated test module was found in the inspected app test inventory. | Route/method/input contracts, authorization, error responses, and persistence effects. |
| Account profile/signals: `apps/accounts/models.py`, `signals.py`, and profile-related views | Login/signup paths are covered; profile lifecycle and signal side effects were not directly evident in the inspected tests. | Profile creation/update, deletion cleanup, permission boundaries, and signal behavior. |

### Highest-priority additions

1. Add isolated tests for PDF/OCR extraction outcomes and ensure empty or failed extraction cannot be treated as successful ingestion.
2. Expand `UploadService` tests to cover persistence, rollback, cleanup, and failure cases—not only input validation.
3. Cover FAISS persistence, document deletion, and user/chat isolation across reloads.
4. Add RAG failure-path tests that distinguish missing embedding infrastructure, no retrieved evidence, and LLM errors.
5. Add route-level tests for chat/document APIs and account/profile cleanup, asserting both response contracts and durable side effects.
6. Re-run coverage and retain the generated coverage report/artifact so future reports can identify file- and branch-level gaps.

## 9. Known Limitations and Evidence Gaps

- The `.coverage` data file and HTML/XML coverage reports were not present; 52% cannot be independently recalculated from available artifacts.
- No raw test-run or coverage-run log was found. The retained regression report provides the test count, pass/fail summary, and duration.
- Per-module line and branch percentages are unavailable. Module-level gap recommendations above are based on inspected test-file scope and repository module inventory, not inferred percentages.
- The exact coverage invocation and whether it used the same four test modules as the retained 67-test run are not documented in available raw output.
- The unit suite includes Django database-backed and integration-style cases; its results are not equivalent to exhaustive unit coverage.
- Live OCR, external extraction tools, MySQL, packaged desktop behavior, and full grounded RAG are not proven by this unit-test result. Other QA reports classify these areas separately.
- A 52% execution coverage figure measures which code ran; it does not independently establish correctness of covered behavior.

## 10. Recommendations

1. Preserve the current 80% gate and treat its nonzero exit at 52% as an actionable quality signal; do not lower or bypass the threshold to make the run green.
2. Improve coverage in high-risk business logic and error branches first, especially extraction, upload lifecycle, vector persistence/deletion, and RAG failure classification.
3. Keep tests deterministic by using temporary directories and controlled doubles for external model/service boundaries; avoid real user documents and live services in ordinary unit runs.
4. Separate fast unit tests from database/pipeline integration tests in reporting while retaining the existing Django runner conventions.
5. Retain the command, exit code, environment, coverage summary, and generated coverage artifact for each coverage-gated run. Ensure the artifact includes missing-line and branch details.
6. Once new tests are added, rerun the documented suite and coverage command, report the measured result, and verify that the gate remains nonzero below 80% and succeeds only when the configured threshold is actually met.

## 11. Final Assessment

**Result: PARTIAL PASS — tests pass; coverage gate fails as intended.**

The recorded 67-test Django run passed with no reported failures. The measured coverage baseline is 52%, below the configured 80% requirement, and the gate reportedly returned nonzero. The suite exercises meaningful RAG, workspace, account, memory, multilingual, FAISS, Ollama-client, and DOCX table behavior, but the absence of retained coverage artifacts prevents module-level verification and limits independent confirmation of the aggregate percentage.
