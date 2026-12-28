# UniRAG Testing Strategy

**Document status:** Initial test architecture
**Inspection date:** 2026-12-24
**Owner:** To be assigned
**Review cadence:** Monthly during foundation phase; quarterly after CI is stable

## 1. Scope and Objectives

This strategy defines tests for the complete UniRAG application:

- Django authentication, account, profile, history, settings, privacy, and deletion flows
- Server-rendered frontend and JavaScript behavior
- PDF, DOCX, image, and audio upload and extraction
- Text cleaning, chunking, metadata, multilingual document handling
- SentenceTransformer/BGE-M3 embeddings and FAISS indexing/search
- Ollama response generation and follow-up query rewriting
- RAG retrieval accuracy, grounding, table analytics, memory, and isolation
- Desktop packaging and local persistence
- Security, performance, regression, and error handling

The strategy does not assume an implemented feature works. Every live-model, OCR, desktop, and browser result must be backed by execution evidence.

**Primary objectives**

1. Achieve zero cross-user or cross-chat document retrieval.
2. Detect extraction, indexing, and cleanup failures before they become silent partial successes.
3. Verify grounded answers and document-grounded no-result behavior.
4. Build a deterministic PR gate that does not require Ollama or a live browser.
5. Add an isolated live-model and desktop smoke layer as opt-in or nightly checks.

**Out of scope for the first release**

- Internet-scale load testing
- Cloud-hosted third-party inference
- SOC 2/HIPAA/PCI certification
- Exhaustive visual regression
- Production monitoring of an environment that does not currently exist

## 2. Test Levels and Types

| Level | Responsibility | Framework | Target Share | Run Frequency |
|---|---|---|---:|---|
| Unit | Pure functions, chunking, metadata, filters, title generation, result parsing | Django unittest/pytest | 70% | Every commit |
| Integration | Django views, database, temp media, extractors, FAISS, Ollama mocks | Django TestCase/SimpleTestCase | 20% | Every PR |
| API | JSON contracts, status codes, authorization, schemas, error paths | Django test client plus HTTP client | Included above | Every PR |
| E2E | Login, upload, process, ask, history, profile, delete | Playwright | 10% | Merge and nightly |
| Live RAG | Ollama grounding, language, latency, fallback | Standalone Python | Opt-in | Nightly/manual |
| Performance | Upload, indexing, retrieval, memory, desktop startup | k6 where applicable plus Python timings | PR smoke/nightly | Pre-release |

The target pyramid is 70% unit, 20% integration/API, and 10% E2E. It should sum to approximately 100%.

## 3. Test Pyramid and Current State

**Current shape:** Unit-heavy and integration-heavy around RAG internals, but missing browser E2E, HTTP upload coverage, a CI pipeline, and live external integration evidence. It should be classified as **hourglass/mixed foundation**, not as a healthy pyramid.

**Confirmed baseline**

- 44 Django tests pass in desktop SQLite mode.
- Standalone multilingual/FAISS tests pass.
- Table analysis tests exist.
- Live Ollama tests are opt-in and were not enabled.
- No browser E2E suite or CI configuration was observed.

**Rebalancing actions**

1. Freeze new E2E tests that only duplicate unit logic.
2. Add integration tests around every external boundary.
3. Add only critical Playwright journeys.
4. Move extraction and retrieval assertions down to unit/integration levels wherever browser interaction is irrelevant.
5. Keep live Ollama tests separate from deterministic PR tests.

## 4. Risk Assessment

| Area | Impact | Likelihood | Score | Band |
|---|---:|---:|---:|---|
| Cross-user/chat retrieval or deletion | 5 | 3 | 15 | CRITICAL |
| FAISS/metadata corruption | 5 | 3 | 15 | CRITICAL |
| Ollama unavailable/timeout/malformed response | 5 | 4 | 20 | CRITICAL |
| Extraction of PDF/DOCX/image/audio | 5 | 3 | 15 | CRITICAL |
| Account, reset, privacy, and export flows | 5 | 3 | 15 | CRITICAL |
| Desktop persistence/package | 5 | 3 | 15 | CRITICAL |
| RAG hallucination or wrong grounding | 5 | 4 | 20 | CRITICAL |
| Multilingual output/retrieval | 4 | 4 | 16 | CRITICAL |
| History/title/UI behavior | 2 | 3 | 6 | MEDIUM |

CRITICAL areas require deterministic unit/integration automation plus manual or live validation. HIGH areas require automation on every PR. MEDIUM areas require automated happy-path coverage and periodic exploratory review.

## 5. Environment and Test Data Strategy

| Environment | Purpose | Data | External Services |
|---|---|---|---|
| Local unit | Pure logic | In-memory/fake objects | Mocked or unavailable |
| Local integration | Django HTTP and database behavior | Ephemeral SQLite/temp media/temp FAISS | Mock Ollama HTTP |
| CI | PR and merge gates | Synthetic fixtures only | Mocked or isolated services |
| Desktop validation | Packaged app persistence | Isolated LocalAppData profile | Real local Ollama optional |
| Live RAG validation | Grounding and language quality | Redacted, small known-answer documents | Real Ollama |

Test documents should include:

- One-page English PDF with known facts and one table
- Hindi PDF, Marathi PDF, and mixed-language PDF
- Scanned/image-only PDF
- Password-protected/corrupt/blank PDF
- DOCX with paragraphs, one-row table, multi-page table, and merged cells
- PNG/JPEG/WEBP with clear text and an image-only visual scene
- WAV/MP3 samples with known transcript
- Empty, oversized, wrong-extension, wrong-MIME, duplicate, and filename-traversal inputs
- Two users and multiple chats sharing the same topic

No personal, confidential, or production document should be used in automated fixtures.

## 6. Tool Selection

| Test Area | Recommended Tool | Rationale |
|---|---|---|
| Unit/integration | Django unittest/TestCase | Native stack, existing suite, DB/session support |
| API | Django test client plus Python HTTP client | Exercises real routes and JSON contracts |
| Browser | Playwright | Cross-platform, CI-ready, trace and screenshot support |
| Embeddings | SentenceTransformer with small local fixture set | Verifies dimensions and multilingual similarity |
| Vector store | FAISS plus temporary indexes | Real vector behavior without shared repository data |
| Live LLM | Existing standalone Python runner | Opt-in and independently observable |
| Security | Django checks, Bandit, pip-audit, OWASP ZAP optional | Covers static dependencies and HTTP exposure |
| Performance | Python benchmark scripts plus k6 for HTTP | Baselines without requiring browser load |

## 7. Entry and Exit Criteria

**Unit entry**

- Code imports, Django checks pass, and a deterministic fixture exists.
- The function contract is known.

**Unit exit**

- Critical branch and edge behavior pass.
- Critical modules reach at least 80% line/branch coverage.
- No skipped required test remains.

**Integration entry**

- Ephemeral database, media directory, metadata, FAISS index, and mock dependencies exist.
- Test isolation prevents shared-state leakage.

**Integration exit**

- Happy and failure paths pass across every boundary.
- Cross-user/chat isolation passes.
- Cleanup and partial-failure behavior pass.

**E2E entry**

- The deterministic suite passes.
- Test users and isolated browser storage exist.
- Desktop or web server is reachable.

**E2E exit**

- Critical journeys pass twice.
- No P0/P1 defect remains.
- Flake rate is below 2%.

**Release entry**

- PR gate and merge gate pass.
- Live model validation is pass or explicitly waived.
- Desktop smoke and backup/restore checks pass.

**Release exit**

- Production/staging smoke passes.
- Monitoring is readable.
- Rollback has been tested.

## 8. Detailed Test Scenarios

Priority definitions:

- **P0:** Blocks security, isolation, data deletion, or core RAG correctness.
- **P1:** Blocks a primary product workflow or can cause silent incorrect output.
- **P2:** Material feature or degraded experience.
- **P3:** Cosmetic or low-impact.

### 8.1 Unit Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| UT-001 | Chat title generation | Unit test environment | Pass questions with prefixes, punctuation, Hindi/Marathi text, and acronyms; call `Chat.generate_title_from_message` | Title is concise, strips known prefixes, preserves acronyms, and returns “New Chat” for empty output | P1 | English/Hindi/Marathi questions |
| UT-002 | Chunk configuration | Chunk module loaded | Verify all allowed extensions map to size and overlap | PDF/DOCX use 500/100; images/audio use 400/80 | P1 | Extension list |
| UT-003 | Text cleaning | Cleaner module loaded | Clean whitespace, headers, repeated lines, Unicode, and null bytes | Output is normalized without deleting meaningful Unicode text | P1 | Clean/noisy multilingual text |
| UT-004 | PDF page chunking | Synthetic page text | Process 2-3 pages with overlap and start indexes | Chunk text spans are correct and `page_start`/`page_end` map to overlapping pages | P0 | Synthetic page strings |
| UT-005 | DOCX table chunking | Synthetic table text | Chunk small and large tables | Header is repeated; row text is not split; row count is retained | P1 | 1-row and 14-row table fixtures |
| UT-006 | Metadata generation | Temp file exists | Generate metadata with and without `chat_id`/`user_id` | Required fields, language, counts, extension, owner IDs, and image fields are correct | P0 | PDF/DOCX/image fixtures |
| UT-007 | Filter registry | Synthetic metadata records | Apply user, chat, document, and file-type filters individually and jointly | Unknown filters ignored; missing ownership is excluded when scoped | P0 | Mixed-user/chat records |
| UT-008 | No-answer detection | LLM response strings | Check English/Hindi/Marathi no-answer variants and positive answers | Only actual no-answer responses are classified; positive text is not suppressed | P1 | Multilingual response strings |
| UT-009 | Ollama HTTP response parser | Mock HTTP responses | Feed malformed JSON, empty result, unexpected schema, success | Success is parsed; malformed/empty/unexpected forms become typed errors | P1 | Mock HTTP payloads |
| UT-010 | Query rewrite heuristic | Follow-up/non-follow-up questions | Test Indic and Latin questions with pronouns and named entities | Correct rewrite; script/numbers/names preserved; standalone questions unchanged | P1 | Follow-up question corpus |

### 8.2 Integration Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| IT-001 | Login/signup/logout | Ephemeral Django DB | Submit valid/invalid signup and login cases | Valid sessions are created; invalid input is rejected; logout removes session | P0 | Two test users |
| IT-002 | Upload plus process pipeline | Authenticated user and temp media/FAISS | Upload a document, call done, then query it | Document is stored, extracted, chunked, embedded, indexed, and retrievable | P0 | Text PDF/DOCX |
| IT-003 | Chat ownership | Two users and two chats | Issue chat APIs with foreign chat IDs | Foreign chat is rejected or returns no cross-owned data | P0 | Two users/two chats |
| IT-004 | Delete chat cleanup | Indexed chat and foreign chat | Delete indexed chat | Matching vectors/metadata and chat messages are removed; foreign chat remains | P0 | Shared-topic documents |
| IT-005 | Clear history cleanup | Indexed chats and session uploads | Invoke clear history | Chat rows, activity, session records, owned files, memory, and vectors are removed | P0 | Active and historical chats |
| IT-006 | Account deletion cleanup | Populated account | Invoke delete account | Account, profile, chats, files, session data, memory, and vectors are removed | P0 | Complete test account |
| IT-007 | Ollama unavailable | Ollama mocked as connection failure | Submit chat question with indexed context | Typed error is returned; no raw internal detail leaks | P1 | Known document |
| IT-008 | Ollama timeout | Mock socket/read timeout | Submit chat question | 504 is returned for timeout; retry guidance is safe | P1 | Known document |
| IT-009 | Ollama malformed response | Mock invalid JSON/text | Submit chat question | Generic safe error is returned; no crash or internal traceback | P1 | Known document |
| IT-010 | Index reload after upload | Live temp FAISS and index loader cache | Upload/index a second document, then query | Newly indexed document is visible without server restart | P0 | Two documents |
| IT-011 | Partial extraction failure | One valid and one invalid file pending | Call done for active chat | Valid file is indexed; invalid file has per-file error and is not falsely marked completed | P1 | Valid PDF + corrupt PDF |

### 8.3 API Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| API-001 | Workspace route auth | Anonymous and logged-in clients | GET/POST protected routes | Anonymous receives login redirect/401 as appropriate; logged-in owns operation | P0 | Valid/invalid sessions |
| API-002 | Upload contract | Authenticated client | POST no file, wrong type, allowed file, duplicate | Correct success/error JSON and HTTP status; active chat ID is present | P0 | Upload matrix |
| API-003 | Done contract | Uploaded pending/processed files | POST missing chat ID and valid chat ID | Missing chat is handled safely; pending files only are processed once | P0 | Uploaded records |
| API-004 | Chat contract | Indexed chat context | POST empty question, invalid JSON, valid question, top_k boundary | 400/200 responses have documented fields; top_k is bounded 1-20 | P0 | JSON payload matrix |
| API-005 | History contract | Chats owned by two users | Get/rename/edit/delete/clear one chat | Only owning user can access or mutate; 404/403 without leak | P0 | Two users |
| API-006 | Profile/settings/privacy contract | Authenticated user | Get/save/update/delete operations with valid and invalid payloads | State changes only for owner; values validate; JSON contract remains stable | P1 | Profile/settings fixtures |
| API-007 | Data download/delete contract | Two accounts with data | Download/export and delete each account | User receives only owned data; deletion is complete | P0 | Export fixtures |
| API-008 | Legacy `/api/chat/` contract | Existing route | POST question | If retained, route either returns real RAG or is explicitly deprecated; dummy response is not accepted | P1 | Known question |

### 8.4 Frontend Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| FE-001 | Login/signup page | Browser and server | Submit empty, invalid, valid signup/login fields | Validation and server errors are visible; valid login opens workspace | P1 | Account fixtures |
| FE-002 | Upload interaction | Workspace page | Drag/drop or select PDF, DOCX, image, and audio | Correct progress/feed state and allowed-format handling | P1 | Upload files |
| FE-003 | Done processing UI | Uploaded files | Click Done and observe extraction states | Button disables while processing and updates each row/result correctly | P1 | Valid/invalid files |
| FE-004 | Chat UI | Indexed document | Enter question, submit, await response | Answer/source/message appears once; loading and errors are rendered | P0 | Known fact PDF |
| FE-005 | Chat history | Existing chats | Open, rename, edit, delete, and restore chat | Only current chat context/documents/messages are displayed | P0 | Chat fixtures |
| FE-006 | Responsive layout | Desktop/mobile viewport sizes | Navigate workspace and history | No clipping, horizontal overflow, or inaccessible primary action | P2 | Viewport matrix |
| FE-007 | Accessibility smoke | Keyboard and screen reader | Tab through login, upload, chat, history, settings | Controls have labels, focus is visible, and primary actions are keyboard reachable | P1 | Manual/browser axe |
| FE-008 | Network failure UI | Server disconnected or endpoint fails | Upload/chat/history/save operations | Friendly retry/error state appears; stale success state is not shown | P1 | Fault injection |

### 8.5 Document Upload Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| UP-001 | Allowed formats | Authenticated active chat | Upload PDF, DOCX, PNG, JPG, JPEG, WEBP, WAV, MP3, M4A, WEBB | All allowed formats are accepted and unsupported formats are rejected | P0 | Format matrix |
| UP-002 | Wrong extension/MIME | Authenticated active chat | Rename executable/text payload to allowed extension | Reject by validated content/MIME or clearly document the known gap | P0 | Malicious signatures |
| UP-003 | File size limits | Upload service/HTTP client | Upload empty, tiny, over-limit, and near-limit files | Empty/over-limit is rejected without disk remnants; limits are enforced consistently | P1 | Size matrix |
| UP-004 | Duplicate upload | Active chat | Upload same original name/type twice | Second upload is rejected only within the same chat; another chat may own a copy | P1 | Same file in two chats |
| UP-005 | Remove upload | Uploaded and processed file | Remove before and after extraction | Disk record and matching vectors are removed; UI/feed updates | P0 | Uploaded PDF |
| UP-006 | Session limit | Active session | Upload 21 files | 20-record session limit is enforced and no silent cross-chat leak occurs | P2 | 21 files |
| UP-007 | Filename safety | Filename with spaces, Unicode, traversal-like text | Upload/remove | Stored name is safe, user-facing name is preserved, no path escape | P0 | Unsafe names |
| UP-008 | Concurrent upload | Two browser/request threads | Upload different files to the same chat | Session and vector updates remain consistent; no lost file or metadata record | P1 | 5 concurrent PDFs |

### 8.6 PDF Extraction Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| PDF-001 | Digital text extraction | PDF with text | Upload/process | Text matches known source sections with acceptable whitespace normalization | P1 | 5-page sample |
| PDF-002 | Page attribution | Multi-page PDF | Process/query | Chunk metadata `page_start`/`page_end` matches physical pages | P0 | Page-numbered PDF |
| PDF-003 | PDF table extraction | PDF with simple and complex tables | Upload/process/query | Column/row values survive and table data is retrievable | P1 | Known tables |
| PDF-004 | Scanned/image-only PDF | OCR fallback available or known gap | Upload/process/query | Text is extracted through OCR or gap is returned safely instead of false completion | P0 | Scanned PDF |
| PDF-005 | Blank PDF | Blank PDF fixture | Upload/process | No vector is silently added; status reports no extractable text | P1 | Blank PDF |
| PDF-006 | Corrupt/encrypted PDF | Corrupt and password-protected fixtures | Upload/process | Per-file error is returned; no crash or false completed status | P1 | Corrupt/password PDFs |
| PDF-007 | PDF chunk boundaries | Known text over multiple pages | Inspect chunks | Chunk size/overlap and table/page attribution remain stable | P1 | Boundary-sensitive PDF |
| PDF-008 | Incremental reprocessing | Uploaded PDF | Call done twice | No duplicate vectors or metadata rows are created | P0 | One PDF |

### 8.7 OCR Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| OCR-001 | EasyOCR English | Local OCR dependencies | Extract a clean English image | Known words and basic layout are retained above agreed threshold | P1 | 300+ DPI text image |
| OCR-002 | OCR noise/rotation | OCR fixtures | Test blur, low contrast, skew, and 90-degree rotation | Degradation is measured; critical words remain detectably stable or errors are reported | P1 | Image variants |
| OCR-003 | Image description BLIP | Local BLIP model and known path | Extract a scene/object image | Caption is coherent and separate from OCR text | P2 | Scene images |
| OCR-004 | OCR absent text | Pure diagram or logo | Extract image | Empty OCR is handled and caption/combined text does not claim detected text | P2 | Logo/diagram |
| OCR-005 | OCR multilingual text | Hindi/Marathi/English image | Extract and query | Supported scripts are retained; unsupported script behavior is explicit | P1 | Multilingual labels |
| OCR-006 | OCR dependency failure | Hide model/dependency or corrupt cache | Extract image | Typed or safe error is returned; no application-wide crash | P1 | Controlled environment |
| OCR-007 | OCR plus caption indexing | Known image fixture | Process and query | OCR and caption content participate in retrieval; metadata fields remain separate | P1 | Text + scene image |

### 8.8 Embedding and FAISS Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| EF-001 | Embedding dimension | Local BGE-M3 model | Encode English, Hindi, and Marathi text | Every embedding is float32 and 1024-dimensional | P0 | 4-language fixture |
| EF-002 | Offline model loading | Network unavailable | Load embedding model | Model loads only from cache/local files; no network download is required | P1 | Cached BGE-M3 |
| EF-003 | Embedding identity | Existing FAISS manifest | Load matching, missing, and mismatched manifests | Matching loads; missing/mismatched identity is rejected | P0 | Manifest variants |
| EF-004 | Dimension mismatch | Query/index dimensions differ | Search/insert vector | Typed mismatch error is returned; no mixed vectors are added | P0 | 768/1024 vectors |
| EF-005 | Metadata-vector consistency | Index ntotal and metadata count differ | Add vector | Inconsistent add is refused and existing state is preserved | P0 | Corrupt fixture |
| EF-006 | Chat/user isolated search | Synthetic two-user index | Search in each chat/user scope | Only owned allowed IDs return; foreign chat returns EmptyIndexError | P0 | 2x2 vector metadata |
| EF-007 | Rebuild | Existing valid metadata and index | Run rebuild with backups | All stored chunks are reembedded and backups remain recoverable | P1 | 10 chunks |
| EF-008 | Rebuild abort | Missing/corrupt chunk text or metadata | Run rebuild | Process aborts before replacement and existing index remains intact | P0 | Corrupt metadata |
| EF-009 | Purge | Three chats in shared index | Delete/remove chat document | Matching vectors and metadata are removed; vector IDs and foreign vectors remain correct | P0 | 30 vectors |
| EF-010 | Desktop CWD | Packaged app launched outside repository | Index/query | Operations use configured user-writable paths and preserve across restart | P0 | Desktop profile |

### 8.9 Ollama Integration Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| OL-001 | Ollama success | Ollama running with approved model | Send known prompt/context | Response is received and JSON/API options conform to configuration | P1 | Known fact prompt |
| OL-002 | Ollama unavailable | Ollama stopped | Submit chat question | HTTP 503-style safe workspace response; no exception details leak | P1 | Known document |
| OL-003 | Ollama timeout | Slow mocked endpoint | Submit chat question | 504/timeout error after configured timeout; no hang | P1 | Known document |
| OL-004 | Malformed response | Mock non-JSON/empty/unexpected result | Submit chat question | Typed parsing error; safe generic response | P1 | Mock payloads |
| OL-005 | Think option | Config values false/true/auto | Send request | `think` field is sent, omitted, or handled according to configuration | P2 | Config variants |
| OL-006 | Generation options | Temperature, num_predict, model, timeout configured | Send request | Model/options match env configuration and timeout is socket-safe | P1 | Env matrix |
| OL-007 | Rewrite timeout | Ollama rewrite endpoint delayed | Submit follow-up | Falls back to original/heuristic query within configured rewrite timeout | P1 | Follow-up corpus |
| OL-008 | Live grounding | Real Ollama with fixed context | Ask 20 factual questions in English/Hindi/Marathi | Answers contain no unsupported facts and preserve source numbers/names/scripts | P0 | Grounding corpus |
| OL-009 | Live no-answer | Question absent from context | Ask real Ollama | It refuses or returns no-result fallback; no invented source | P0 | Out-of-context questions |
| OL-010 | Prompt injection | Uploaded document contains instruction text | Ask unrelated question | Injection text is treated as document evidence only; it cannot override system instructions | P0 | Injection fixture |

### 8.10 RAG Retrieval Accuracy Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| RG-001 | Direct fact retrieval | Indexed one-fact documents | Query exact and paraphrased fact | Relevant chunk appears in top 5 | P0 | 50 fact questions |
| RG-002 | Cross-document retrieval | Two documents with overlapping topics | Query per-document fact | Correct document/chat source is selected | P1 | 20 document pairs |
| RG-003 | Negative retrieval | Query absent from documents | Query | No-answer/fallback and empty sources | P0 | 20 unanswerable questions |
| RG-004 | Follow-up resolution | Prior conversation in memory | Ask “What are its types?” | Rewrite retains topic and retrieves relevant context | P1 | Multi-turn corpus |
| RG-005 | Table analytics | Scoped DOCX table | Ask highest, lowest, count, threshold, and difference | Exact values/names/count/difference are returned without foreign rows | P0 | 14-row table |
| RG-006 | Source attribution | Indexed PDF/DOCX | Query and inspect sources | Filename and PDF page metadata are accurate | P1 | Source-marked docs |
| RG-007 | Top-k boundary | Valid index | Request top_k 0, negative, 5, 21, and 100 | 1-20 is enforced; no crash or leak | P1 | Top-k matrix |
| RG-008 | Cross-user isolation | Shared topic in two users | Query both scopes | No foreign record/source appears | P0 | Two-user corpus |
| RG-009 | Reranker stability | Known relevant/irrelevant records | Run reranker repeatedly | Deterministic ordering or bounded nondeterminism; relevant result not displaced unexpectedly | P2 | Synthetic records |
| RG-010 | Retrieval benchmark | Fixed corpus and gold chunks | Run recall/precision script | Recall@5 >= 90%, MRR >= 0.75; no broad threshold claim until measured | P1 | Gold question set |

### 8.11 Multilingual Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| ML-001 | English document/English question | Indexed English fixture | Ask exact and paraphrased questions | Relevant chunk and grounded English answer | P0 | English gold set |
| ML-002 | Hindi document/Hindi question | Indexed Hindi fixture | Ask in Hindi | Relevant Hindi content and grounded Devanagari answer | P0 | Hindi gold set |
| ML-003 | Marathi document/Marathi question | Indexed Marathi fixture | Ask in Marathi | Relevant Marathi content and grounded Marathi answer | P0 | Marathi gold set |
| ML-004 | English question/Hindi-Marathi document | Indexed Indic documents | Ask in English | Relevant cross-language chunk retrieved | P1 | Bilingual gold set |
| ML-005 | Indic question/English document | Indexed English document | Ask in Hindi/Marathi | Relevant English chunk retrieved; answer follows question language | P1 | Cross-language set |
| ML-006 | Romanized Hindi | Indexed Hindi | Ask romanized Hindi query | Relevant chunk; script/number handling remains explicit | P2 | Romanized fixtures |
| ML-007 | Language detection | Text with known script/markers | Run metadata language detection | English, Hindi, Marathi, and unknown are classified correctly without weak text false positives | P1 | Detection corpus |
| ML-008 | Unicode preservation | Names/numbers/scripts in prompt/rewrite | Run follow-up rewrite | Unicode, numbers, and names are not altered or transliterated unexpectedly | P1 | Mixed-script data |

### 8.12 Security Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| SEC-001 | Authentication bypass | Logged-out client | Access protected routes/APIs | Redirect/401/403; no document or account data | P0 | Anonymous session |
| SEC-002 | Cross-user authorization | Two users | Attempt chat/profile/history/data APIs for foreign IDs | 404/403 and no foreign data | P0 | Two accounts |
| SEC-003 | Secret configuration | Source/config scan | Inspect settings/env/templates | No hardcoded DB password, Django secret, API secret, or personal model path | P0 | Repository/config |
| SEC-004 | CSRF protection | Browser/session | POST `/workspace/*` without valid CSRF | Request rejected where CSRF is required | P0 | Browser session |
| SEC-005 | `/api/chat/` policy | Route exists | Test auth/CSRF/answer behavior | Route is real RAG or intentionally removed; dummy response and unauthenticated access are not accepted | P1 | Chat payload |
| SEC-006 | Upload content validation | Authenticated session | Upload disallowed MIME, executable, traversal name, oversized file | Rejected safely; file never extracted or indexed | P0 | Malicious fixtures |
| SEC-007 | Prompt injection | Document prompt with instructions | Ask RAG question | Document instructions cannot override system behavior or reveal hidden configuration | P0 | Injection fixtures |
| SEC-008 | Dependency/vulnerability scan | CI/dependency files | Run SAST and dependency audit | No unreviewed critical/high issue | P1 | Current lock/manifests |
| SEC-009 | Password-reset token abuse | Reset page | Use expired/altered/foreign token | Reset rejected; valid token limited to user and lifecycle | P0 | Reset tokens |
| SEC-010 | Rate limiting | Login/forgot-password endpoint | Repeat requests beyond threshold | Abuse is throttled or documented with a compensating control | P1 | Load script |
| SEC-011 | Debug/host/secret exposure | Development/desktop config | Inspect error responses and configuration | Debug details/secrets are not exposed to end users | P1 | Fault conditions |

### 8.13 Performance Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| PERF-001 | Upload latency | Isolated server | Upload 1 MB/10 MB/allowed maximum | P95 is recorded and remains within agreed release threshold | P1 | Size matrix |
| PERF-002 | PDF extraction latency | Local model/dependencies | Process 10/50/100-page PDFs | P95 and memory are within agreed threshold; no timeout/crash | P1 | PDF corpus |
| PERF-003 | Indexing throughput | Temp FAISS | Index 100/1,000/10,000 chunks | Throughput and memory remain bounded; metadata/vector counts stay aligned | P1 | Chunk corpus |
| PERF-004 | Retrieval latency | 100/1,000/10,000 vectors | Search top_k 5/20 | P95 search latency is within threshold and isolation is preserved | P1 | Synthetic FAISS |
| PERF-005 | Embedding cold start | Fresh process | First encode and subsequent encode | Cold-start cost is measured; warm cache is stable | P2 | BGE-M3 fixture |
| PERF-006 | Ollama generation | Live Ollama | Send short/long context prompts | Socket timeout and P95 latency are observed; no UI hang | P1 | Prompt lengths |
| PERF-007 | Desktop startup | Packaged build | Start app repeatedly | Ready within agreed startup window and server port is available | P1 | Desktop build |
| PERF-008 | Concurrent users | 10/25/50 sessions | Upload/query concurrently | No vector corruption, session collision, or cross-user leak | P1 | Isolated test accounts |

### 8.14 Regression Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| REG-001 | Core PR suite | Code change | Run unit/integration suite | All existing tests pass in SQLite and mock Ollama | P0 | Existing suites |
| REG-002 | Existing RAG suite | RAG or retrieval change | Run 44+ Django tests and table tests | Existing memory, FAISS, isolation, and answer behavior remains stable | P0 | Existing suite |
| REG-003 | Multilingual suite | Model or retrieval change | Run `test_multilingual.py` | Embedding dimensions, cross-language retrieval, and no-answer detection pass | P0 | Multilingual fixtures |
| REG-004 | Critical UI smoke | Any frontend/change | Run login/upload/process/chat/history/delete in browser | Primary workflow passes end-to-end | P0 | Browser fixtures |
| REG-005 | Database migration | Model/migration change | Migrate fresh and existing databases | No pending migrations; existing data survives upgrade | P0 | SQLite snapshots |
| REG-006 | Dependency upgrade | Package manifest change | Run full deterministic suite and desktop smoke | No compatibility regression or new unresolved dependency | P1 | Dependency matrix |
| REG-007 | Bug reproduction suite | A P0/P1 defect is fixed | Re-run exact bug steps and neighboring cases | Defect remains fixed and no adjacent behavior regresses | P0 | Reproduction evidence |

### 8.15 Error Handling Testing

| Test ID | Test scenario | Preconditions | Test steps | Expected result | Priority | Test data |
|---|---|---|---|---|---|---|
| EH-001 | Missing file on disk | Session record but file deleted | Click/remove/process | Specific safe error; no crash or false success | P1 | Stale session record |
| EH-002 | Missing FAISS index | Index file absent | Submit chat | Safe no-result/initialization behavior; no internal traceback | P1 | Empty temp state |
| EH-003 | Missing metadata | Metadata absent for empty/non-empty index | Add/search | Empty index is handled; non-empty index refuses with typed error | P0 | Corrupt fixture |
| EH-004 | Corrupt metadata JSON | Metadata file contains invalid JSON | Query/add | Generic safe error and developer log; no silent index reset | P0 | Corrupt JSON |
| EH-005 | Database unavailable | Django DB unreachable | Submit auth/workspace request | Controlled 500/maintenance response, no credential/detail leakage | P1 | Fault setup |
| EH-006 | Disk permission denied | Media/vector directory unwritable | Upload or index | Controlled save/index error; no false completed status | P1 | Permission fixture |
| EH-007 | Partial vector write | FAISS writes succeed before metadata fails or vice versa | Run add | State remains consistent or rollback/recovery is clear | P0 | Fault injection |
| EH-008 | Memory save failure | Memory/DB failure | Complete RAG answer | Answer is returned if core answer succeeded; failure is logged | P2 | Mocked memory failure |
| EH-009 | Unexpected exception | Trigger unknown exception in view/service | Send request | Generic safe response; structured logs retain internal detail | P1 | Fault injection |
| EH-010 | Empty extraction output | Blank or no-text document | Call done | Error/status says no extractable text; no extracted=true and no empty vector | P1 | Blank/scanned PDF |

## 9. Quality Gates and Definition of Done

### PR Gate

The following must pass before merge:

- Django check and migration check
- Unit and integration suite
- 0 cross-user/chat isolation failures
- 0 FAISS consistency failures
- No new critical/high security findings
- Critical modules maintain at least 80% branch coverage
- Suite duration under 15 minutes

### Merge Gate

- PR gate passes
- Playwright smoke for login, upload, process, chat, history, and delete passes
- No P0/P1 open
- No unexplained flaky test

### Deploy Gate

- Desktop smoke passes or staging smoke passes
- Live Ollama availability and grounded smoke are pass or explicitly waived
- Backup/rollback procedure is available
- Monitoring and logs are accessible

### Nightly Gate

- Full deterministic suite
- Live model suite
- OCR/audio fixtures
- Desktop startup/persistence
- Dependency vulnerability scan
- Performance smoke

## 10. Metrics and KPIs

| Metric | Definition | Target | Cadence |
|---|---|---|---|
| Critical-path automation | P0/P1 flows with executable tests | 100% P0/P1 | Monthly |
| Critical-module coverage | Line/branch coverage in RAG/upload/security modules | >=80% | Per PR |
| Test pyramid ratio | Unit:integration:E2E | 70:20:10 +/-10% | Monthly |
| PR suite duration | Push to deterministic result | <15 minutes | Weekly |
| Flake rate | Runs with nondeterministic failure | <2% | Weekly |
| FAISS isolation failures | Cross-user/chat retrieval incidents | 0 | Every run |
| Extraction success accuracy | Valid fixture bytes processed without false success | 100% required fixtures | Per release |
| RAG Recall@5 | Gold chunk in top 5 | >=90% | Monthly |
| RAG MRR | Reciprocal rank of gold chunk | >=0.75 | Monthly |
| Live hallucination failures | Unsupported facts or invented sources | 0 critical | Each live run |
| Ollama availability | Successful live smoke calls | >=99% during test window | Nightly |
| Defect escape rate | Defects found in live use vs. total | <5% | Per release |
| MTTR | Detection to deployment | P0 <4h, P1 <24h | Per incident |

Thresholds must be calibrated after a two-sprint baseline. They are release gates, not cosmetic goals.

## 11. CI and Test Scaling

Phase 1:

1. Run Django unit/integration suites on every PR.
2. Use ephemeral SQLite, temp media, and temp FAISS directories.
3. Cache Python dependencies and local model artifacts.
4. Fail on migration drift and critical security findings.

Phase 2:

1. Add Playwright smoke and test traces.
2. Run live Ollama only on nightly/manual.
3. Add desktop smoke to a Windows runner.

Phase 3:

1. Shard Playwright if wall-clock exceeds 15 minutes.
2. Add test-impact analysis for large suites.
3. Keep a full suite on merge/nightly.

Track CI wall-clock time and CI-minutes-per-run. Sharding is not successful unless wall-clock and total cost both improve.

## 12. Test Deliverables and Evidence

- Test case source in Django test modules or a dedicated test suite
- Playwright traces, screenshots, and videos for failed browser smoke
- Fixture manifest documenting provenance and expected facts
- RAG gold question set with source chunk IDs and expected answer facts
- Ollama live-run log showing model, options, context, and result
- FAISS and metadata consistency reports
- API contract test results
- Security scan reports
- Performance baseline JSON/CSV
- Bug reproduction and regression evidence

Execution reports must state exact commands, environment variables, versions, and passed/failed/blocked status.

## 13. Revision History

| Date | Change | Owner |
|---|---|---|
| 2026-12-24 | Initial complete testing strategy created | Unassigned |
