# UniRAG Feature Inventory

**Status legend**

- **Confirmed implementation:** code exists and behavior is identifiable statically.
- **Confirmed test execution:** test suite or standalone test executed successfully.
- **Potential only:** implemented but not validated end-to-end.

## Authentication and Account Management

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| Login by username or email | Confirmed implementation | Confirmed: login page and login tests passed | Password validation through Django authenticate |
| Signup | Confirmed implementation | Confirmed: signup test passed | Creates Django User and logs in |
| Duplicate username/email rejection | Confirmed implementation | Potential | Covered in code, no executed test |
| Password reset request | Confirmed implementation | Potential | SMTP and reset token code |
| Password reset completion | Confirmed implementation | Potential | Token decoding and password update |
| Password change | Confirmed implementation | Potential | Workspace API |
| Profile image | Confirmed implementation | Potential | ImageField plus media storage |
| Account deletion | Confirmed implementation | Potential | Purges user chats/files/vectors |

## Workspace and Navigation

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| Workspace dashboard | Confirmed implementation | Confirmed: Django render test passed | Server-rendered template |
| About/help/data privacy pages | Confirmed implementation | Potential | Template routes |
| Settings page | Confirmed implementation | Potential | JavaScript plus API persistence |
| Language preferences | Confirmed implementation | Potential | Settings API/session/local frontend |
| History page | Confirmed implementation | Potential | Chat and activity history |

## Chat and Conversation

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| New chat creation | Confirmed implementation | Potential | Created automatically on upload or question |
| Chat title generation | Confirmed implementation | Confirmed: title tests passed | Rule-based cleanup and formatting |
| Persistent chat messages | Confirmed implementation | Confirmed: table/RAG test data; edit test passed | Chat/ChatMessage models |
| Edit user message | Confirmed implementation | Confirmed: edit test passed | No assistant regeneration |
| Rename chat | Confirmed implementation | Potential | Ownership-enforced endpoint |
| Delete chat | Confirmed implementation | Potential | Chat deletion plus vector purge |
| Clear history | Confirmed implementation | Potential; clear bug present | Deletes chats but does not purge vectors |
| Chat-scoped document restoration | Confirmed implementation | Potential | Session and FAISS metadata merge |

## Document Upload and Processing

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| PDF upload | Confirmed implementation | Potential | Validated extension; extraction untested live |
| DOCX upload | Confirmed implementation | Confirmed: extraction/table tests passed | Table structure preserved |
| PNG/JPG/JPEG/WEBP upload | Confirmed implementation | Potential | EasyOCR plus BLIP |
| WAV/MP3/M4A/WEBM upload | Confirmed implementation | Potential | Whisper transcription |
| 20-file session limit | Confirmed implementation | Potential | Per session upload list |
| Duplicate upload rejection | Confirmed implementation | Potential | Scoped to name/type/chat |
| Remove file | Confirmed implementation | Potential | Disk deletion plus vector purge |
| Extract and index | Confirmed implementation | Potential | Live pipeline not executed through browser |

## PDF Processing

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| Digital text extraction | Confirmed implementation | Potential | PyMuPDF |
| Table extraction | Confirmed implementation | Potential | Table region removal and row reconstruction |
| Per-page extraction | Confirmed implementation | Potential | Page-aware chunk metadata |
| Page start/end metadata | Confirmed implementation | Potential | Offset mapping |
| OCR fallback for scanned PDF | Not confirmed | No test | PDF flow uses embedded text only |

## DOCX Processing

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| Paragraph order extraction | Confirmed implementation | Confirmed: test fixture passed | Iterates document body |
| Table extraction | Confirmed implementation | Confirmed: test fixture passed | Header/row representation |
| Table chunking | Confirmed implementation | Confirmed: 9 table tests passed | Repeats header across chunks |
| Table analytics | Confirmed implementation | Confirmed: 9 table tests passed | Highest/lowest/count/difference/above-threshold |

## Image Processing

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| EasyOCR text | Confirmed implementation | Not executed | Local reader |
| BLIP image description | Confirmed implementation | Not executed | Machine-specific model path |
| Combined OCR/caption text | Confirmed implementation | Potential | Feeds normal RAG pipeline |

## Audio Processing

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| Whisper transcription | Confirmed implementation | Not executed | Tiny model |
| Audio format support | Confirmed implementation | Not executed | wav/mp3/m4a/webm |

## Embeddings and Vector Storage

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| BGE-M3 embeddings | Confirmed implementation | Confirmed: standalone test passed | 1024 dimensions |
| Offline model loading | Confirmed implementation | Confirmed: local model loaded | `HF_HUB_OFFLINE`/`TRANSFORMERS_OFFLINE` |
| FAISS IndexFlatL2 | Confirmed implementation | Confirmed: isolation and dimension tests passed | Unnormalized squared L2 |
| Embedding identity manifest | Confirmed implementation | Confirmed: mismatch tests passed | Rejects missing/different identity |
| Metadata/vector count validation | Confirmed implementation | Confirmed: RAG tests passed | Refuses inconsistent writes |
| Explicit index rebuild | Confirmed implementation | Confirmed: rebuild test passed | Preserves backups |

## Retrieval and Generation

| Feature | Implementation Status | Test Status | Notes |
|---|---|---|---|
| Chat/user scoped retrieval | Confirmed implementation | Confirmed: standalone and Django tests passed | Defensive filtering |
| Document type/document filters | Confirmed implementation | Potential | Registry-based filters |
| Reranking | Confirmed implementation | Potential | Inspect implementation during follow-up |
| Context assembly | Confirmed implementation | Confirmed: integration tests passed | Character limit and metadata options |
| Ollama answer generation | Confirmed implementation | Mocked HTTP tests passed; live not run | `/api/generate` |
| Ollama offline/timeout errors | Confirmed implementation | Confirmed: mocked tests passed | 503/504 workspace mapping |
| Follow-up query rewriting | Confirmed implementation | Confirmed: unit tests passed | Ollama plus heuristic fallback |
| No-answer detection | Confirmed implementation | Confirmed: multilingual tests passed | Multilingual phrases |
| Short-term memory | Confirmed implementation | Confirmed: Django tests passed | DB-backed/turn buffer |
| Long-term memory | Confirmed implementation | Confirmed: Django tests passed | Preference/concept memories |
| Memory retrieval | Confirmed implementation | Confirmed: Django tests passed | Embedding-based |

## APIs

| Route Family | Status |
|---|---|
| Authentication | Confirmed |
| Workspace upload/remove/done/chat | Confirmed |
| Profile APIs | Confirmed implementation |
| Settings APIs | Confirmed implementation |
| History APIs | Confirmed implementation |
| Privacy/data APIs | Confirmed implementation |
| `/api/chat/` | Placeholder only |

## Desktop and Distribution

| Feature | Implementation Status | Test Status |
|---|---|---|
| Waitress + pywebview local server | Confirmed implementation | Not executed |
| Free localhost port discovery | Confirmed implementation | Not executed |
| PyInstaller UniRAG executable | Build artifacts exist | Packaged app not executed |
| Desktop SQLite mode | Confirmed implementation | Not executed |
| Desktop user-writable media/data dirs | Partially implemented | Vectorstore mismatch risk |

## Missing or Incomplete Features

- Browser E2E suite.
- REST API framework/contracts for JSON APIs.
- Document ORM model.
- Real `/api/chat/` RAG integration.
- OCR fallback for scanned PDFs.
- Production CI/CD pipeline.
- Environment-specific secrets/configuration.
- File MIME validation and upload size limits.
- Automated UI accessibility and visual regression.
- Synthetic/production monitoring.
