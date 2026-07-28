# Refactor Upload & Extraction Workflow

## Implementation Steps

### Step 1: Backend - Refactor `upload_service.py`
- [x] Remove extraction from `process_upload()` (upload only)
- [x] Add `stored_as` to session record for deletion
- [x] Add `remove_file()` static method
- [x] Add `process_done()` static method

### Step 2: Backend - Update `views.py`
- [x] Add `remove_file` view (POST)
- [x] Add `done` view (POST)

### Step 3: Backend - Update `urls.py`
- [x] Add `remove/` route
- [x] Add `done/` route

### Step 4: Frontend - Update `index.html`
- [x] Add Done button
- [x] Update feed items with file states and `data-stored` attribute
- [x] Add loading spinner element

### Step 5: Frontend - Refactor `index.js`
- [x] Refactor `processUpload()` - upload only, no extraction
- [x] Refactor `attachDeleteEvent()` - call backend to delete file
- [x] Add `processDone()` / Done button click handler
- [x] Add loading/disabled states for Done button
- [x] Track file states (uploaded → extracting → completed)

### Step 6: Frontend - Update `index.css`
- [x] Add Done button styles with gradient
- [x] Add loading spinner styles (CSS animation)
- [x] Add file state indicator styles (status colors)


