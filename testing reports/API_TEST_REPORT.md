# UniRAG API Test Report

**Inspection date:** 2026-12-24
**Testing environment:** Django desktop SQLite mode
**Tool:** Django test client
**Live browser/server:** Not used
**Live Ollama:** Not used

## 1. Executive Summary

The Django test client successfully exercised authentication, workspace, upload, chat, profile, settings, history, privacy, data, and legacy chat routes. JSON APIs generally validate missing parameters and unknown owners, but several contract gaps remain.

**Confirmed defects**

1. `POST /workspace/chat/` returns HTTP 500 when an empty or newly initialized FAISS state has no `metadata.json`; the response incorrectly exposes an internal category while still sanitizing the body.
2. The application has no explicit HTTP 401/403 JSON contract for anonymous API access; protected API routes redirect to login with 302.
3. `POST /api/chat/` is CSRF-exempt and returns a placeholder response; it is not real RAG.
4. No endpoint returns HTTP 201 for resource creation.
5. Account and history deletion cleanup behavior is not database-complete according to existing source review.

**Safety results**

- Foreign chat IDs returned 404 and did not mutate foreign chats.
- Missing required parameters returned 400 or equivalent 200 HTML validation contracts.
- Wrong HTTP methods returned 405 where Django method decorators applied.
- CSRF-protected workspace POST routes returned 403 without a CSRF cookie.
- The legacy chat API returned 400 for malformed/missing JSON and 200 for valid JSON.

## 2. Test Environment

- Django in desktop mode with SQLite.
- Temporary probe users prefixed `api_probe_`.
- Probe users and chats were removed after testing.
- Django test client with `testserver` added only in process.
- CSRF checks were enabled for a separate client.
- No live Ollama request was used.
- FAISS was empty and had no metadata file during chat probes.

## 3. Endpoint Inventory

| Area | Route | Allowed Method |
|---|---|---|
| Auth | `/` | GET/POST |
| Auth | `/logout/` | GET |
| Auth | `/forgot-password/` | GET/POST |
| Auth | `/reset-password/<uidb64>/<token>/` | GET/POST |
| Admin | `/admin/` | Django admin methods |
| Workspace | `/workspace/` | GET |
| Upload | `/workspace/upload/` | POST |
| Remove | `/workspace/remove/` | POST |
| Process | `/workspace/done/` | POST |
| Page | `/workspace/about/` | GET |
| Page | `/workspace/myprofile/` | GET |
| Page | `/workspace/settings/` | GET |
| Chat | `/workspace/chat/` | POST |
| Page fragment | `/workspace/page/<page_name>/` | GET |
| Profile | `/workspace/api/profile/` | GET |
| Profile | `/workspace/api/profile/update/` | POST |
| Password | `/workspace/api/profile/password/` | POST |
| Account delete | `/workspace/api/profile/delete/` | POST |
| Settings | `/workspace/api/settings/get/` | GET |
| Settings | `/workspace/api/settings/save/` | POST |
| History | `/workspace/api/history/get/` | GET |
| Conversation | `/workspace/api/history/chat/<chat_id>/` | GET |
| Clear history | `/workspace/api/history/clear/` | POST |
| Rename | `/workspace/api/history/chat/<chat_id>/rename/` | POST |
| Edit message | `/workspace/api/history/chat/<chat_id>/message/<message_id>/edit/` | POST |
| Delete chat | `/workspace/api/history/chat/<chat_id>/delete/` | POST |
| Privacy | `/workspace/api/privacy/get/` | GET |
| Privacy | `/workspace/api/privacy/save/` | POST |
| Data | `/workspace/api/data/download/` | GET |
| Data | `/workspace/api/data/delete/` | POST |
| Legacy chat | `/api/chat/` | POST |

## 4. Executed Probe Matrix

### 4.1 Authentication and Pages

| Test | Request | Observed Status | Result |
|---|---|---|---|
| Login page | `GET /` | 200 HTML | Passed |
| Invalid login | `POST /` with missing account | 200 HTML | Passed validation; no 401 contract |
| Valid login | `POST /` | 302 to workspace | Passed |
| Anonymous workspace | `GET /workspace/` | 302 login | Authorization works |
| Logout | `GET /logout/` | 302 login | Passed |
| Forgot password page | `GET /forgot-password/` | 200 HTML | Passed |
| Missing reset email | `POST /forgot-password/` | 200 HTML | Passed validation |
| Invalid reset token | `GET /reset-password/bad/bad/` | 200 HTML containing invalid-link message | Passed no crash; status is not 404 |

### 4.2 Upload and Processing

| Test | Request | Observed Status | Body/Result |
|---|---|---|---|
| Missing upload file | `POST /workspace/upload/` | 400 JSON | `success:false`, `No file provided.` |
| Wrong upload method | `GET /workspace/upload/` | 405 | Method rejected |
| Valid PDF upload | `POST /workspace/upload/` with chat ID/file/type | 200 JSON | Success with filename, stored_as, chat_id |
| Missing remove name | `POST /workspace/remove/` | 400 JSON | `No stored_name provided.` |
| Done without chat | `POST /workspace/done/` | 200 JSON | Friendly no-pending result |
| Upload without CSRF | CSRF-enforced POST | 403 HTML | CSRF enforced |
| Processing without CSRF | CSRF-enforced POST | 403 HTML | CSRF enforced |

Valid upload status is 200 because no 201 contract exists. No content-signature or file-size probe was performed in this HTTP run.

### 4.3 Workspace Chat

| Test | Request | Observed Status | Result |
|---|---|---|---|
| Missing question | `POST /workspace/chat/` | 400 JSON | `No question provided.` |
| Invalid `top_k` | `POST /workspace/chat/` | 400 JSON | `top_k must be an integer.` |
| 100,000-character question | `POST /workspace/chat/` | 500 JSON | Sanitized no-result body; server log showed missing metadata |
| Empty index | `POST /workspace/chat/` | 500 JSON | Confirmed defect: missing metadata returned 500 |
| Chat wrong/no CSRF | CSRF-enforced POST | 403 HTML | CSRF enforced |

The 100,000-character question did not trigger a crash-level response leak, but it reached retrieval and returned 500 because the FAISS metadata file was absent.

### 4.4 Profile, Password, Settings, and Privacy

| Test | Request | Observed Status | Result |
|---|---|---|---|
| Anonymous profile | `GET /workspace/api/profile/` | 302 | Login redirect |
| Owner profile | `GET /workspace/api/profile/` | 200 JSON | Exact success/profile shape observed |
| Missing profile fields | `POST update_profile` | 400 JSON | Username/email validation |
| Wrong current password | `POST password` | 400 JSON | Current-password error |
| Missing settings | `POST save_settings` | 400 JSON | `Missing settings.` |
| Privacy GET | `GET privacy/get` | 200 JSON | success/privacy shape |
| Privacy POST | `POST privacy/save` | 200 JSON | Defaults/boolean conversion shape |

No HTTP 401 or 403 JSON body was observed for anonymous API access.

### 4.5 History and Chat Ownership

| Test | Request | Observed Status | Result |
|---|---|---|---|
| Owner history | `GET history/get` | 200 JSON | success/history shape |
| Owner conversation | `GET chat/<owned_id>/` | 200 JSON | success/chat/messages/documents shape |
| Foreign conversation | `GET chat/<foreign_id>/` | 404 JSON | `Chat not found.` |
| Foreign edit | `POST edit` | 404 JSON | Foreign chat denied |
| Foreign rename | `POST rename` | 404 JSON | Foreign chat denied |
| Foreign delete | `POST delete` | 404 JSON | Foreign chat denied |
| Clear history | `POST clear_history` | 200 JSON | Success contract observed |
| Download data | `GET download_data` | 200 JSON | Content-Disposition attached JSON |
| Delete data | `POST delete_user_data` | 200 JSON | Success contract observed |

Foreign access was denied by chat ownership checks. There was no 403; the API deliberately returned 404.

### 4.6 Legacy `/api/chat/`

| Test | Request | Observed Status | Result |
|---|---|---|---|
| Invalid JSON | POST malformed body | 400 JSON | `Request body is not valid JSON.` |
| Missing question | POST `{}` | 400 JSON | `Field 'question' must be a string.` |
| Valid question | POST `{"question":"hello"}` | 200 JSON | `Chat API is working.` placeholder |
| Wrong method | GET | 405 HTML | Method rejected |

This endpoint is CSRF-exempt but does not require authentication. It is therefore callable anonymously. `/api/chat/` should not be described as RAG until it delegates to `RAGService`.

## 5. Response Contract Findings

### 5.1 JSON Success/Failure Shapes

Observed successful JSON roots:

- `{"success": true, ...}`
- Profile/update/settings/privacy/history/download/data variants
- Legacy chat `{"success": true, "answer": "..."}`

Observed JSON failure roots:

- `{"success": false, "error": "..."}`
- Validation roots with `{"success": false, "errors": [...]}`

The exact shapes differ by endpoint but are internally consistent within each route family.

### 5.2 Headers

- JSON endpoints used `application/json`.
- Wrong-method and protected-route responses used HTML/text content types.
- Download data set `Content-Disposition: attachment; filename="uniraq_data.json"`.
- No cache-control assertion was available in the probe.
- No rate-limit headers were observed.

## 6. Status Code Assessment

| Status | Observed | Assessment |
|---|---|---|
| 200 | Most successful and HTML validation responses | Present but overused for invalid form/reset cases |
| 201 | None | No creation endpoint currently uses 201 |
| 400 | Invalid JSON, missing/invalid fields | Appropriate |
| 401 | None | Not implemented as JSON; session auth redirects |
| 403 | CSRF failures | Appropriate for CSRF; no permission-specific JSON |
| 404 | Foreign chats and unknown routes | Appropriate where ownership is hidden |
| 405 | Wrong HTTP methods | Appropriate |
| 500 | Empty/missing metadata chat and 100k chat | Defect/incorrect contract |

## 7. Database and State Checks

### 7.1 Confirmed

- Valid login created an authenticated session.
- Valid upload created a session upload record and disk file.
- Foreign chat queries did not expose foreign chat messages.
- Missing fields did not mutate settings/profile state.
- Probe users, chats, and messages were cleaned from the test database.

### 7.2 Not Confirmed

- Vector cleanup after clear-history was not exercised with real vectors.
- Account deletion vector cleanup was not exercised with real vectors.
- Upload removal and done indexing were not completed against real PDF extraction.
- Concurrent duplicate POST behavior was not tested.
- Large 100 MB file behavior was not tested.

## 8. Security and Information Leakage

**Confirmed**

- Protected Django routes redirect anonymous users.
- CSRF is enforced on workspace POST endpoints.
- Foreign chat APIs return 404 rather than exposing data.
- JSON chat failures do not expose internal FAISS paths in the body.

**Confirmed or potential risks**

- `/api/chat/` is anonymous and CSRF-exempt.
- Session auth is not an API 401/403 contract.
- Login and invalid form responses use 200 HTML, making machine error handling harder.
- Admin routes were not probed against authorization.
- Forgot-password behavior is account-preserving but returns success-like HTML.

## 9. Endpoint Coverage Completion

**Directly executed**

- `/`
- `/logout/`
- `/forgot-password/`
- `/reset-password/bad/bad/`
- `/workspace/`
- `/workspace/upload/`
- `/workspace/remove/`
- `/workspace/done/`
- `/workspace/chat/`
- `/workspace/api/profile/`
- `/workspace/api/profile/update/`
- `/workspace/api/profile/password/`
- `/workspace/api/settings/get/`
- `/workspace/api/settings/save/`
- `/workspace/api/history/get/`
- `/workspace/api/history/chat/<id>/`
- `/workspace/api/history/chat/<id>/rename/`
- `/workspace/api/history/chat/<id>/message/<id>/edit/`
- `/workspace/api/history/chat/<id>/delete/`
- `/workspace/api/history/clear/`
- `/workspace/api/privacy/get/`
- `/workspace/api/privacy/save/`
- `/workspace/api/data/download/`
- `/workspace/api/data/delete/`
- `/api/chat/`

**Not live-probed**

- `/workspace/about/`, `/workspace/myprofile/`, `/workspace/settings/`
- `/workspace/page/<page_name>/`
- `/workspace/api/profile/delete/`
- `/admin/`
- Valid reset-token POST
- Valid profile photo upload/update
- Valid rename/edit/delete operations for owned chats
- Complete done/extraction with real PDF or OCR

These routes were omitted from live HTTP execution because they require real browser interactions or live extraction/model dependencies.

## 10. Recommendations

P0:

1. Convert missing/empty FAISS state into a normal no-document response rather than 500.
2. Add tests for chat with missing index, missing metadata, and corrupt metadata.
3. Implement `/api/chat/` through RAG or remove/deprecate the route.

P1:

1. Define JSON 401/403 responses for protected API routes or document 302 redirects.
2. Add exact JSON schemas to profile, chat, history, upload, and data endpoints.
3. Add 201 only if a contract change is explicitly desired.
4. Add cache-control and rate-limit headers where required.
5. Test clear-history, account deletion, upload removal, and delete-chat with real FAISS state.

P2:

1. Add API test modules using Django TestCase and the test client.
2. Add multipart upload and file-size/MIME tests.
3. Add concurrent duplicate POST and lost-reply tests for any future write endpoints.
