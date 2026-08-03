"use strict";

/**
 * UniRAG Help Center
 * ----------------------------------------------------------------------------
 * Production-grade, dependency-free (Vanilla JS) help modal.
 *
 * Responsibilities:
 *   - Modal open / close with focus management, focus trap, Escape + outside
 *     click handling, scroll locking, and focus restoration.
 *   - FAQ accordion (one item open at a time, correct ARIA state).
 *   - Real-time, case-insensitive, whitespace-tolerant search that filters
 *     every card / FAQ item / section and shows a "No Results" state.
 *   - Quick Actions that jump to the relevant part of the workspace.
 *
 * All existing behavior is preserved (window.openHelpModal contract, modal
 * mechanics, accordion, quick actions). No classes, IDs, or variables that
 * are part of the public behavior were renamed.
 */

(function () {
    const overlay = document.getElementById("helpOverlay");
    const closeBtn = document.getElementById("closeHelpBtn");
    const profileDropdown = document.getElementById("profileDropdown");
    const faqList = document.getElementById("helpFaqList");

    // Search controls
    const searchInput = document.getElementById("helpSearchInput");
    const searchClear = document.getElementById("helpSearchClear");
    const searchStatus = document.getElementById("helpSearchStatus");
    const noResults = document.getElementById("helpNoResults");
    const noResultsQuery = document.getElementById("helpNoResultsQuery");

    let lastFocused = null;
    let searchItems = [];       // cached, normalized search data
    let sections = [];          // cached section containers + guards

    if (!overlay) return;

    /* ----------------------------------------------------------------------
     * Modal open / close (same pattern original settings.js harmonizes with)
     * -------------------------------------------------------------------- */

    function openHelp() {
        lastFocused = document.activeElement;
        resetSearch();

        overlay.dataset.open = "true";
        overlay.classList.remove("closing");
        overlay.setAttribute("aria-hidden", "false");

        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }

        document.body.style.overflow = "hidden";

        if (closeBtn) closeBtn.focus();
        document.addEventListener("keydown", trapFocus);
    }

    function closeHelp() {
        overlay.classList.add("closing");
        document.removeEventListener("keydown", trapFocus);

        const finishClose = function () {
            if (!overlay.classList.contains("closing")) return;

            overlay.dataset.open = "false";
            overlay.classList.remove("closing");
            overlay.setAttribute("aria-hidden", "true");
            document.body.style.overflow = "";

            if (lastFocused && typeof lastFocused.focus === "function") {
                lastFocused.focus();
            }
        };

        const prefersReduced =
            window.matchMedia("(prefers-reduced-motion: reduce)").matches;

        if (prefersReduced) {
            finishClose();
        } else {
            overlay.addEventListener("transitionend", finishClose, { once: true });
            setTimeout(finishClose, 300);
        }
    }

    if (closeBtn) closeBtn.addEventListener("click", closeHelp);

    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeHelp();
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && overlay.dataset.open === "true") {
            closeHelp();
        }
    });

    // Keep keyboard focus inside the modal while it is open.
    function trapFocus(event) {
        if (event.key !== "Tab" || overlay.dataset.open !== "true") return;

        const focusables = overlay.querySelectorAll(
            'button:not([disabled]), a[href], input:not([disabled]), [tabindex]:not([tabindex="-1"])'
        );
        if (!focusables.length) return;

        const first = focusables[0];
        const last = focusables[focusables.length - 1];

        if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
        }
    }

    window.openHelpModal = function () {
        openHelp();
    };

    /* ----------------------------------------------------------------------
     * FAQ accordion — one item open at a time, correct ARIA.
     * -------------------------------------------------------------------- */

    function openFaqItem(item) {
        const btn = item.querySelector(".help-faq-question");
        const answer = item.querySelector(".help-faq-answer");
        if (!btn || !answer) return;

        btn.setAttribute("aria-expanded", "true");
        answer.hidden = false;
        item.classList.add("open");
    }

    function collapseFaqItem(item) {
        const btn = item.querySelector(".help-faq-question");
        const answer = item.querySelector(".help-faq-answer");
        if (!btn || !answer) return;

        btn.setAttribute("aria-expanded", "false");
        answer.hidden = true;
        item.classList.remove("open");
    }

    if (faqList) {
        const questions = faqList.querySelectorAll(".help-faq-question");

        questions.forEach(function (btn) {
            btn.addEventListener("click", function () {
                const item = btn.closest(".help-faq-item");
                const isOpen = btn.getAttribute("aria-expanded") === "true";

                // Collapse every other item first (one-open-at-a-time).
                faqList.querySelectorAll(".help-faq-item.open").forEach(function (openItem) {
                    if (openItem !== item) collapseFaqItem(openItem);
                });

                if (isOpen) {
                    collapseFaqItem(item);
                } else {
                    openFaqItem(item);
                }
            });
        });
    }

    /* ----------------------------------------------------------------------
     * Search — real-time, case-insensitive, ignores extra spaces.
     * -------------------------------------------------------------------- */

    // Normalize text: lowercase, collapse whitespace, trim.
    function normalize(text) {
        return String(text || "")
            .toLowerCase()
            .replace(/\s+/g, " ")
            .trim();
    }

    // Cache the search items + their normalized content once.
    function cacheSearchData() {
        searchItems = [];
        sections = [];

        const items = overlay.querySelectorAll("[data-search-item]");
        items.forEach(function (item) {
            searchItems.push({
                el: item,
                text: normalize(item.getAttribute("data-search-item")),
                section: item.closest(".help-section")
            });
        });

        overlay.querySelectorAll(".help-section").forEach(function (section) {
            const title = section.querySelector(".help-section-title");
            sections.push({
                el: section,
                titleText: title ? normalize(title.textContent) : "",
                hasItems: section.querySelectorAll("[data-search-item]").length > 0
            });
        });
    }

    // Show / hide a single item. FAQ items are collapsed when hidden.
    function setItemVisible(item, visible) {
        item.el.hidden = !visible;
        if (!visible && item.el.classList.contains("help-faq-item")) {
            collapseFaqItem(item.el);
        }
    }

    // Workflow arrows link two steps; hide an arrow if either neighbor is hidden.
    function updateWorkflowArrows() {
        overlay.querySelectorAll("[data-search-arrow]").forEach(function (arrow) {
            const prev = arrow.previousElementSibling;
            const next = arrow.nextElementSibling;
            const prevVisible = !prev || !prev.hidden;
            const nextVisible = !next || !next.hidden;
            arrow.hidden = !(prevVisible && nextVisible);
        });
    }

    // Apply the current query to the DOM.
    function applySearch(query) {
        const q = normalize(query);

        // Empty query -> restore everything.
        if (!q) {
            searchItems.forEach(function (item) {
                item.el.hidden = false;
            });
            sections.forEach(function (section) {
                section.el.hidden = false;
            });
            updateWorkflowArrows();
            if (noResults) noResults.hidden = true;
            if (searchClear) searchClear.hidden = true;
            if (searchStatus) searchStatus.textContent = "";
            return;
        }

        // Filter items; a section whose title matches also shows all its items.
        let visibleCount = 0;

        sections.forEach(function (section) {
            const sectionTitleMatch = section.titleText.indexOf(q) !== -1;

            let anyVisible = false;
            searchItems.forEach(function (item) {
                if (item.section !== section.el) return;
                const itemMatch = item.text.indexOf(q) !== -1;
                const visible = itemMatch || sectionTitleMatch;
                setItemVisible(item, visible);
                if (visible) {
                    anyVisible = true;
                    visibleCount++;
                }
            });

            section.el.hidden = !anyVisible;
        });

        updateWorkflowArrows();

        // "No Results Found" state.
        const hasResults = visibleCount > 0;
        if (noResults) {
            noResults.hidden = hasResults;
            if (noResultsQuery) noResultsQuery.textContent = query.trim();
        }
        if (searchClear) searchClear.hidden = false;

        // Announce result count to screen readers.
        if (searchStatus) {
            searchStatus.textContent = hasResults
                ? visibleCount + " result" + (visibleCount === 1 ? "" : "s") + " found"
                : "No results found";
        }
    }

    function resetSearch() {
        if (!searchInput) return;
        searchInput.value = "";
        applySearch("");
    }

    function initSearch() {
        if (!searchInput) return;

        cacheSearchData();
        applySearch("");

        // Debounced real-time filtering.
        let debounceTimer = null;
        searchInput.addEventListener("input", function () {
            if (debounceTimer) clearTimeout(debounceTimer);
            debounceTimer = setTimeout(function () {
                applySearch(searchInput.value);
            }, 90);
        });

        // Clear button restores the full list and refocuses the input.
        if (searchClear) {
            searchClear.addEventListener("click", function () {
                resetSearch();
                searchInput.focus();
            });
        }

        // Escape inside the search field clears it first (if not empty).
        searchInput.addEventListener("keydown", function (event) {
            if (event.key === "Escape" && searchInput.value) {
                event.stopPropagation();
                resetSearch();
            }
        });
    }

    /* ----------------------------------------------------------------------
     * Quick Actions: jump to the relevant part of the workspace.
     * -------------------------------------------------------------------- */

    const quickCards = document.querySelectorAll(".help-quick-card");

    quickCards.forEach(function (card) {
        card.addEventListener("click", function () {
            const action = card.dataset.quick;

            switch (action) {
                case "upload": {
                    closeHelp();
                    const firstUpload = document.querySelector(".upload-row");
                    if (firstUpload) firstUpload.scrollIntoView({ behavior: "smooth", block: "center" });
                    break;
                }
                case "ask":
                case "search": {
                    closeHelp();
                    const chatInput = document.getElementById("chatInput");
                    if (chatInput) {
                        chatInput.scrollIntoView({ behavior: "smooth", block: "center" });
                        setTimeout(function () { chatInput.focus(); }, 350);
                    }
                    break;
                }
                case "sources": {
                    closeHelp();
                    const resultsPanel = document.querySelector(".panel-right");
                    if (resultsPanel) resultsPanel.scrollIntoView({ behavior: "smooth", block: "center" });
                    break;
                }
                case "export":
                    console.log("Export Chat — coming soon.");
                    break;
                case "workspace":
                    closeHelp();
                    break;
            }
        });
    });

    initSearch();
})();
