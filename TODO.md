y
# UniRAG Settings Fix — Task Tracker

## Approved plan
1. Fix nested dialog move-to-body bug in `static/JS/settings.js`
   - [x] Fix guard so Password/Confirm/Delete-account dialogs move to `document.body`
   - [x] Prevent duplicate dialog listeners (dedupe overlay click listener in `createDialog`)
   - [ ] Preserve backend endpoints + password validation + language switching
2. Fix dark theme
   - [x] Add page-load theme/accent bootstrap in `settings.js`
   - [x] Complete dark-theme CSS overrides in `settings.css`
   - [ ] Keep light/dark/system controls working; don't change language system
3. Remove ONLY Storage + Clear Cache
   - [x] Remove Storage UI + Clear Cache from `templetes/workspace/settings.html`
   - [x] Remove clearCache/renderStorageUsage/PREFERENCE_KEYS + i18n keys from `settings.js`
   - [x] Remove `.storage-*` CSS rules from `settings.css`
   - [x] Keep Delete All Uploads + backend `/workspace/api/data/delete/`
4. Preserve everything else (language, accent, password API, delete account, logout, confirm dialogs, save/cancel, popup architecture, backend routes)
5. [ ] Run syntax/structure checks on modified JS + verify selectors
