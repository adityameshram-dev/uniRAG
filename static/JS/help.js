"use strict";

// Make the Help Center work both as a standalone modal (legacy) and as a
// dynamic popup fragment loaded into the shared `ProfilePopup` controller.
(function () {
    function normalize(text) {
        return String(text || "").toLowerCase().replace(/\s+/g, " ").trim();
    }

    function createController(root) {
        const overlay = root.querySelector("#helpOverlay");
        if (!overlay) return null;

        const closeBtn = overlay.querySelector("#closeHelpBtn");
        const profileDropdown = document.getElementById("profileDropdown");
        const faqList = overlay.querySelector("#helpFaqList");

        const searchInput = overlay.querySelector("#helpSearchInput");
        const searchClear = overlay.querySelector("#helpSearchClear");
        const searchStatus = overlay.querySelector("#helpSearchStatus");
        const noResults = overlay.querySelector("#helpNoResults");
        const noResultsQuery = overlay.querySelector("#helpNoResultsQuery");

        let lastFocused = null;
        let searchItems = [];
        let sections = [];

        const listeners = [];

        function on(node, ev, fn, opts) {
            if (!node) return;
            node.addEventListener(ev, fn, opts);
            listeners.push({ node, ev, fn, opts });
        }

        function offAll() {
            listeners.forEach(l => l.node.removeEventListener(l.ev, l.fn, l.opts));
            listeners.length = 0;
        }

        function openHelp() {
            lastFocused = document.activeElement;
            resetSearch();

            overlay.dataset.open = "true";
            overlay.classList.remove("closing");
            overlay.setAttribute("aria-hidden", "false");

            if (profileDropdown) profileDropdown.classList.remove("show");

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
                if (lastFocused && typeof lastFocused.focus === "function") lastFocused.focus();
            };

            const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
            if (prefersReduced) {
                finishClose();
            } else {
                overlay.addEventListener("transitionend", finishClose, { once: true });
                setTimeout(finishClose, 300);
            }
        }

        function trapFocus(event) {
            if (event.key !== "Tab" || overlay.dataset.open !== "true") return;
            const focusables = overlay.querySelectorAll('button:not([disabled]), a[href], input:not([disabled]), [tabindex]:not([tabindex="-1"])');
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

        if (closeBtn) on(closeBtn, "click", closeHelp);

        on(overlay, "click", function (event) { if (event.target === overlay) closeHelp(); });

        on(document, "keydown", function (event) { if (event.key === "Escape" && overlay.dataset.open === "true") closeHelp(); });

        // FAQ accordion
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
            faqList.querySelectorAll(".help-faq-question").forEach(function (btn) {
                on(btn, "click", function () {
                    const item = btn.closest(".help-faq-item");
                    const isOpen = btn.getAttribute("aria-expanded") === "true";
                    faqList.querySelectorAll(".help-faq-item.open").forEach(function (openItem) {
                        if (openItem !== item) collapseFaqItem(openItem);
                    });
                    if (isOpen) collapseFaqItem(item); else openFaqItem(item);
                });
            });
        }

        // Search
        function cacheSearchData() {
            searchItems = [];
            sections = [];
            const items = overlay.querySelectorAll("[data-search-item]");
            items.forEach(function (item) {
                searchItems.push({ el: item, text: normalize(item.getAttribute("data-search-item")), section: item.closest(".help-section") });
            });
            overlay.querySelectorAll(".help-section").forEach(function (section) {
                const title = section.querySelector(".help-section-title");
                sections.push({ el: section, titleText: title ? normalize(title.textContent) : "", hasItems: section.querySelectorAll("[data-search-item]").length > 0 });
            });
        }
        function setItemVisible(item, visible) {
            item.el.hidden = !visible;
            if (!visible && item.el.classList.contains("help-faq-item")) collapseFaqItem(item.el);
        }
        function updateWorkflowArrows() {
            overlay.querySelectorAll("[data-search-arrow]").forEach(function (arrow) {
                const prev = arrow.previousElementSibling; const next = arrow.nextElementSibling;
                const prevVisible = !prev || !prev.hidden; const nextVisible = !next || !next.hidden;
                arrow.hidden = !(prevVisible && nextVisible);
            });
        }
        function applySearch(query) {
            const q = normalize(query);
            if (!q) {
                searchItems.forEach(i => i.el.hidden = false);
                sections.forEach(s => s.el.hidden = false);
                updateWorkflowArrows(); if (noResults) noResults.hidden = true; if (searchClear) searchClear.hidden = true; if (searchStatus) searchStatus.textContent = ""; return;
            }
            let visibleCount = 0;
            sections.forEach(function (section) {
                const sectionTitleMatch = section.titleText.indexOf(q) !== -1; let anyVisible = false;
                searchItems.forEach(function (item) { if (item.section !== section.el) return; const itemMatch = item.text.indexOf(q) !== -1; const visible = itemMatch || sectionTitleMatch; setItemVisible(item, visible); if (visible) { anyVisible = true; visibleCount++; } });
                section.el.hidden = !anyVisible;
            });
            updateWorkflowArrows(); const hasResults = visibleCount > 0; if (noResults) { noResults.hidden = hasResults; if (noResultsQuery) noResultsQuery.textContent = query.trim(); } if (searchClear) searchClear.hidden = false; if (searchStatus) searchStatus.textContent = hasResults ? visibleCount + " result" + (visibleCount === 1 ? "" : "s") + " found" : "No results found";
        }
        function resetSearch() { if (!searchInput) return; searchInput.value = ""; applySearch(""); }
        function initSearch() {
            if (!searchInput) return; cacheSearchData(); applySearch(""); let debounceTimer = null; on(searchInput, "input", function () { if (debounceTimer) clearTimeout(debounceTimer); debounceTimer = setTimeout(function () { applySearch(searchInput.value); }, 90); }); if (searchClear) on(searchClear, "click", function () { resetSearch(); searchInput.focus(); }); on(searchInput, "keydown", function (event) { if (event.key === "Escape" && searchInput.value) { event.stopPropagation(); resetSearch(); } });
        }

        // Quick actions
        const quickCards = overlay.querySelectorAll(".help-quick-card");
        quickCards.forEach(function (card) {
            on(card, "click", function () {
                const action = card.dataset.quick;
                switch (action) {
                    case "upload": { closeHelp(); const firstUpload = document.querySelector(".upload-row"); if (firstUpload) firstUpload.scrollIntoView({ behavior: "smooth", block: "center" }); break; }
                    case "ask":
                    case "search": { closeHelp(); const chatInput = document.getElementById("chatInput"); if (chatInput) { chatInput.scrollIntoView({ behavior: "smooth", block: "center" }); setTimeout(function () { chatInput.focus(); }, 350); } break; }
                    case "sources": { closeHelp(); const resultsPanel = document.querySelector(".panel-right"); if (resultsPanel) resultsPanel.scrollIntoView({ behavior: "smooth", block: "center" }); break; }
                    case "export": console.log("Export Chat — coming soon."); break;
                    case "workspace": closeHelp(); break;
                }
            });
        });

        initSearch();

        return {
            open: openHelp,
            close: closeHelp,
            destroy: function () { offAll(); }
        };
    }

    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    // Module used by the shared ProfilePopup controller. `content` is the
    // element into which the fragment HTML was inserted.
    window.UniRAGPopupPages.help = {
        init: function (content) {
            if (!content) return;
            // Create controller for this instance and store it on the content
            // element so it can be destroyed later.
            const controller = createController(content);
            if (controller) content.__helpController = controller;
        },
        destroy: function (content) {
            if (!content) return;
            const controller = content.__helpController;
            if (controller && typeof controller.destroy === "function") controller.destroy();
            delete content.__helpController;
        }
    };

    // Legacy support: if the help overlay exists in the initial DOM (full
    // page load), initialize it immediately and expose `openHelpModal`.
    document.addEventListener("DOMContentLoaded", function () {
        const root = document;
        const overlay = root.getElementById("helpOverlay");
        if (!overlay) return;
        const controller = createController(root);
        if (controller) window.openHelpModal = controller.open;
    });

})();