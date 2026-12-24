# UniRAG Playwright Browser Test Report

**Inspection date:** 2026-12-24
**Browser:** Chromium, Playwright 1.66.1
**Application URL:** `http://127.0.0.1:8765`
**Test account:** Dedicated temporary account `playwright_probe`
**Execution mode:** Real headless Chromium against a running Django server
**Server mode:** Desktop SQLite mode

## 1. Executive Summary

Real browser execution confirmed that the application opens, the dedicated account can log in, the dashboard renders, profile-populated pages open, a valid PDF can be submitted through the browser, chat controls can submit English/Hindi/Marathi questions, and the mobile viewport has no horizontal overflow.

The browser run did not complete every requested journey. Missing or unverified areas include multiple-PDF upload, document opening, new-chat isolation, document deletion, empty-state validation, and dark/light mode.

**Confirmed browser findings**

1. The login page and dashboard rendered successfully.
2. My Profile, Settings, History, Data Privacy, About, and Help popup actions opened.
3. A valid PDF appeared in the browser upload feed.
4. The Done button activated processing.
5. English, Hindi, and Marathi chat submissions were exercised.
6. At 390x844, `scrollWidth` and `clientWidth` were both 390.
7. The browser recorded no JavaScript page errors or failed network connections.
8. The browser recorded one HTTP 400 console message, consistent with the invalid `.txt` upload attempted through `setInputFiles`.

**Unconfirmed application behavior**

- Chat response content was not verified as grounded or correct in this browser run.
- PDF extraction completion was not proven end-to-end.
- Multiple-PDF upload was not proven.
- No document-open control was located or exercised.
- Document deletion was not exercised.
- Empty states were not systematically exercised.
- Dark/light mode implementation could not be confirmed.

## 2. Test Setup

The test used:

- A temporary Django desktop user: `playwright_probe`
- A real Django server on port `8765`
- Chromium headless
- An existing test PDF from the repository media tree
- A temporary `.txt` file for invalid upload validation
- Desktop viewport `1280x820`
- Mobile viewport `390x844`

The dedicated account, test chat state, and upload folder were cleaned after the run. Existing repository media and existing user accounts were not deleted.

Before browser execution, a separate helper script reset the password for an existing `testuser` account. That helper did not delete existing data, but it is outside the browser evidence and should not be repeated with unknown credentials.

## 3. Executed Browser Journey

| Journey | Executed | Result | Evidence |
|---|---:|---|---|
| Open application | Yes | PASS | Login page loaded |
| Login | Yes | PASS | Redirected to `/workspace/` |
| Dashboard | Yes | PASS | Dashboard heading and panels rendered |
| Navigate all popup pages | Yes | PASS | Profile, Settings, History, Privacy, About, Help opened |
| Valid PDF upload | Yes | PASS | PDF appeared in upload feed |
| Multiple PDF upload | No | Not executed | Browser script used one PDF |
| Invalid file upload | Partial | Browser attempted `.txt` upload; HTTP 400 console recorded | The browser’s file chooser normally restricts to `.pdf` |
| Document list | Yes | PASS | Uploaded feed item appeared |
| Open document | No | Not exercised | No stable document-open control was confirmed |
| Start new chat | Partial | Existing chat behavior was exercised | No explicitly isolated “new chat” UI flow was completed |
| English question | Yes | Submitted | Chat response correctness not verified |
| Hindi question | Yes | Submitted | Chat response correctness not verified |
| Marathi question | Yes | Submitted | Chat response correctness not verified |
| Chatbot loading indicator | No | Not verified | Typing/loading behavior was not asserted |
| Chatbot error message | Partial | Console/HTTP failures observed | UI response content was not captured |
| Document deletion | No | Not executed | Existing data was protected |
| Empty states | No | Not systematically asserted | |
| Responsive layout | Yes | PASS at 390px | No horizontal overflow |
| Dark/light mode | No | Implementation not confirmed | Settings opened, but theme switching was not asserted |

## 4. Browser Console and Network

### 4.1 Final Chromium Run

- JavaScript page errors: 0
- Unhandled console page errors: 0
- Failed network requests: 0
- Console HTTP 400 message: 1

The one console 400 occurred during the invalid `.txt` upload attempt and is consistent with server-side file validation. The browser did not capture a 400 stack or HTML page.

Earlier development runs also observed:

- Strict-locator failures in the test script on duplicate “Welcome Back” and “Login” names
- A popup-overlay timeout caused by the test leaving a popup open
- Chat-related HTTP 500 console messages when the test state had missing FAISS metadata

Those 500 observations were browser-confirmed and are consistent with the earlier API report, but they were not present in the final console summary.

## 5. Screenshots

Screenshots were written to:

`C:\Users\ACER\.copilot\session-state\47727bfd-cfd4-4edf-89f8-68b314754b25\files\playwright-results`

Captured images:

- [01-login.png](C:/Users/ACER/.copilot/session-state/47727bfd-cfd4-4edf-89f8-68b314754b25/files/playwright-results/01-login.png)
- [02-dashboard.png](C:/Users/ACER/.copilot/session-state/47727bfd-cfd4-4edf-89f8-68b314754b25/files/playwright-results/02-dashboard.png)
- [03-after-upload.png](C:/Users/ACER/.copilot/session-state/47727bfd-cfd4-4edf-89f8-68b314754b25/files/playwright-results/03-after-upload.png)
- [04-chat.png](C:/Users/ACER/.copilot/session-state/47727bfd-cfd4-4edf-89f8-68b314754b25/files/playwright-results/04-chat.png)
- [05-settings-mobile-check.png](C:/Users/ACER/.copilot/session-state/47727bfd-cfd4-4edf-89f8-68b314754b25/files/playwright-results/05-settings-mobile-check.png)
- [06-mobile.png](C:/Users/ACER/.copilot/session-state/47727bfd-cfd4-4edf-89f8-68b314754b25/files/playwright-results/06-mobile.png)
- [07-history.png](C:/Users/ACER/.copilot/session-state/47727bfd-cfd4-4edf-89f8-68b314754b25/files/playwright-results/07-history.png)
- [failure.png](C:/Users/ACER/.copilot/session-state/47727bfd-cfd4-4edf-89f8-68b314754b25/files/playwright-results/failure.png)

The `failure.png` is retained because of a browser-journey automation failure, not because it proves a product defect.

## 6. Confirmed UI Findings

### PW-001 - Duplicate accessible names may make exact-role locators ambiguous

- **Severity:** Low
- **Evidence:** Both a form submit button and the popup toggle showed “Login” or “Welcome Back” with near matches.
- **Impact:** Stable tests should use exact names or element IDs; generic role-only locators can be ambiguous.
- **Status:** Test locator issue, not necessarily a user-facing defect.

### PW-002 - Profile popups must be closed explicitly

- **Severity:** Medium
- **Evidence:** The browser journey left `profileOverlay` open during subsequent actions, and its `aria-hidden=false` state intercepted pointer clicks.
- **Impact:** Users can navigate by popup controls normally; automation must close a popup before trying dashboard controls.
- **Status:** Browser behavior confirmed.

### PW-003 - Chat/FAISS state can return browser-visible HTTP 500s

- **Severity:** High
- **Evidence:** Earlier browser runs showed console HTTP 500 responses during chat submissions while the vector metadata file was missing.
- **Impact:** Chat UI may display an error result instead of a controlled no-document response.
- **Status:** Confirmed in browser and API test environments; no live Ollama response was asserted.

### PW-004 - Invalid file types produce an HTTP 400/browser console error

- **Severity:** Low
- **Evidence:** Final browser run recorded an HTTP 400 console message after attempting a `.txt` input.
- **Impact:** Server rejects invalid input, but final UI result was not asserted.
- **Status:** Expected validation behavior, UI copy not verified.

## 7. Broken-Button/Link Assessment

The browser successfully interacted with:

- Login submit
- Profile dropdown
- Profile popup links
- PDF upload input
- Done button
- Chat send button
- Settings and History back controls

No broken link was confirmed during tested popup navigation. External social links were not clicked.

## 8. Requested Coverage Not Completed

The following requested journeys could not be claimed as executed:

- Upload multiple PDFs
- Open a document
- Delete a document
- Explore empty states for no chat/no document
- Test dark/light theme switching
- Assert loading indicators
- Assert chatbot answer text and source citations
- Assert new-chat isolation in the browser
- Verify broken responsive layouts beyond 390px

These gaps require an additional isolated browser run with fixtures and stable end states.

## 9. Cleanup

- Temporary browser server stopped.
- Dedicated `playwright_probe` account deleted.
- Dedicated desktop upload folder removed.
- Existing project source files were not modified by browser execution.
- Browser screenshots and temporary scripts remain in session storage only.
