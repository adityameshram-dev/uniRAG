# Task: Improve Extraction Workflow

## Steps

### Step 1: Backend — Add `no_new_files` field in process_done response
- [x] Edit `apps/workspace/services/upload_service.py` to include `"no_new_files": True` when no pending files exist.

### Step 2: Frontend — Rewrite Done button handler in index.js
- [x] Immediate UI feedback: disable button + "Processing..." + spinner on click (before fetch).
- [x] Handle "no new files" case: show message, restore button to normal "Done" state.
- [x] Handle success: restore button to "Done", update feed items with results.
- [x] Handle failure: restore button to "Done", display error.
- [x] Race condition prevention: dual guard with `state.isExtracting` + disabled button.
- [x] Reset `state.isExtracting = false` in all paths including no-new-files.

### Step 3: Verify changes
- [x] Review all changes for correctness and consistency.
- [x] Ensure no regressions introduced.

