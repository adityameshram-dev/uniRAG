# UniRAG Profile Popup System — Implementation Checklist

## Backend
- [x] Add profile/settings/history/privacy JSON endpoints + fragment pages in `workspace/views.py`
- [x] Register new URLs in `apps/workspace/urls.py`
- [x] Use existing Django User model; only add minimal models if genuinely necessary
- [x] Apply avatar color / initials templatetags in fragments

## Templates / Frontend
- [x] Create `editprofile.html` fragment
- [x] Convert `settings.html` fragment: back-arrow header, scrollable body
- [x] Convert `myprofile.html` fragment: back-arrow header, scrollable body
- [x] Convert `history.html` fragment: back-arrow header, scrollable body
- [x] Convert `dataprivacy.html` fragment: back-arrow header, scrollable body
- [x] Convert `help.html` fragment: back-arrow header, scrollable body
- [x] Create `about_content.html` fragment (About loaded in popup)
- [x] Update `index.html`: single shared popup with `#profileContent`, remove static includes, wire dropdown items

## CSS
- [x] `settings.css`: fixed header + scrollable body, back-arrow button, polish
- [x] `index.css`: popup container + shared back-button + loading state
- [x] `myprofile.css`, `history.css`, `dataprivacy.css`, `help.css`: small polish
- [x] Create `editprofile.css`

## JavaScript
- [x] `index.js`: `ProfilePopup` controller (fetch, lifecycle, back/close, focus, avatar refresh, custom events); wire dropdown; keep all existing logic intact
- [x] `settings.js`: real API init/destroy lifecycle
- [x] `myprofile.js`: real API init/destroy lifecycle
- [x] `history.js`: real API init/destroy lifecycle (fixed `this.render` scoping bug)
- [x] `dataprivacy.js`: real API init/destroy lifecycle
- [x] `help.js`: real API init/destroy lifecycle
- [x] Create `editprofile.js`

## Validation
- [x] Dropdown opens; every item opens in popup via fetch
- [x] Sticky back arrow works; only body scrolls; header never moves
- [x] Popup closes correctly; dropdown still works afterwards
- [x] No duplicate listeners / memory leaks (init once per open)
- [x] Backend endpoints work with CSRF + validation + error handling
- [x] Upload/chat/results/logout untouched
- [x] `node --check` passes on all 8 JS files
- [x] `python manage.py check` passes (no issues)
- [x] All popup fragment URLs resolve correctly
