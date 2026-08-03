# UniRAG Help Center — Premium SaaS Upgrade

## Objective
Upgrade the existing Help Center (help.html, help.css, help.js) into a premium
production-ready SaaS Help Center **without redesigning, rebuilding, or changing**
the existing UI, layout, or UX. Preserve all classes, IDs, variables, functions,
behavior, and the `window.openHelpModal` public contract.

## Plan

### 1. HTML — help.html (semantic & accessibility polish)
- [x] Add `<svg role="img">` + `<title>` for decorative icons where context is needed.
- [x] Keep heading hierarchy (h2 dialog name, h3/h4 sequence) logical.
- [x] Add `aria-label` to the FAQ list group and refine landmark/grouping attributes.
- [x] Refine descriptive HTML comments.
- [x] No class/ID renames, no structure changes, no new sections.

### 2. CSS — help.css (premium polish only, no redesign)
- [ ] Add consistent spacing tokens and refine typography scale.
- [ ] Improve focus-visible states with a consistent premium focus ring token.
- [ ] Refine card hover/active transitions, shadows, borders.
- [ ] Extend `prefers-reduced-motion` to new elements.
- [ ] Improve scrollbar styling (Firefox + WebKit).
- [ ] Add `@media (max-width: 480px)` refinement and tablet workflow tweaks.
- [ ] Keep ALL existing selectors, colors, tokens, breakpoints intact.

### 3. JS — help.js (professional refactor, no behavior change)
- [ ] Break into modular functions: Modal, Accordion, Search, QuickActions, init().
- [ ] Cache DOM lookups once; keep `window.openHelpModal` contract.
- [ ] Keep search via `data-search-item` / `data-search-arrow` (debounce, case-insensitive,
      whitespace normalization, section auto-hide, No-Results, collapse-on-hide).
- [ ] Improve comments and organization; add passive listeners where appropriate.
- [ ] Preserve every existing behavior exactly.

## Dependencies
- Files to edit: `templetes/workspace/help.html`, `static/CSS/help.css`, `static/JS/help.js`.
- No changes to index.html, settings.css, index.js, or any other file.

## Follow-up
- [ ] Manually verify in browser: open Help, search (all sections), FAQ accordion,
      Escape/outside-click close, focus trap, dark mode, mobile responsiveness,
      reduced-motion.
