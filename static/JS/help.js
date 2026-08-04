"use strict";

/**
 * UniRAG Help Center — Profile Popup fragment module.
 * ----------------------------------------------------------------------------
 * Renders inside the shared #profileContent popup. It exposes the
 * UniRAGPopupPages.help.init() / destroy() lifecycle the popup controller
 * calls after fetching the fragment.
 *
 * Features:
 *   - FAQ accordion (one item open at a time, correct ARIA state).
 *   - Real-time, case-insensitive, whitespace-tolerant search that filters
 *     every card / FAQ item / section and shows a "No Results" state.
 *   - Quick Actions that jump to the relevant part of the workspace.
 *
 * All listeners are scoped to the container so no duplicate listeners are
 * created when the popup is reopened.
 */

(function () {
    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    window.UniRAGPopupPages.help = {
        init: function (container) {
            const searchInput = container.querySelector("#helpSearchInput");
            const searchClear = container.querySelector("#helpSearchClear");
            const noResults = container.querySelector("#helpNoResults");
            const noResultsQuery = container.querySelector("#helpNoResultsQuery");
            const faqList = container.querySelector("#helpFaqList");

            let searchItems = [];
            let sections = [];

            /* ------------------------------------------------------------------
             * FAQ accordion — one item open at a time, correct ARIA.
             * ------------------------------------------------------------------ */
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

            /* ------------------------------------------------------------------
             * Search — real-time, case-insensitive, ignores extra spaces.
             * ------------------------------------------------------------------ */
            function normalize(text) {
                return String(text || "").toLowerCase().replace(/\s+/g, " ").trim();
            }

            function cacheSearchData() {
                searchItems = [];
                sections = [];

                const items = container.querySelectorAll("[data-search-item]");
                items.forEach(function (item) {
                    searchItems.push({
                        el: item,
                        text: normalize(item.getAttribute("data-search-item")),
                        section: item.closest(".help-section")
                    });
                });

                container.querySelectorAll(".help-section").forEach(function (section) {
                    const title = section.querySelector(".help-section-title");
                    sections.push({
                        el: section,
                        titleText: title ? normalize(title.textContent) : "",
                        hasItems: section.querySelectorAll("[data-search-item]").length > 0
                    });
                });
            }

            function setItemVisible(item, visible) {
                item.el.hidden = !visible;
                if (!visible && item.el.classList.contains("help-faq-item")) {
                    collapseFaqItem(item.el);
                }
            }

            function updateWorkflowArrows() {
                container.querySelectorAll("[data-search-arrow]").forEach(function (arrow) {
                    const prev = arrow.previousElementSibling;
                    const next = arrow.nextElementSibling;
                    const prevVisible = !prev || !prev.hidden;
                    const nextVisible = !next || !next.hidden;
                    arrow.hidden = !(prevVisible && nextVisible);
                });
            }

            function applySearch(query) {
                const q = normalize(query);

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
                    return;
                }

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

                const hasResults = visibleCount > 0;
                if (noResults) {
                    noResults.hidden = hasResults;
                    if (noResultsQuery) noResultsQuery.textContent = query.trim();
                }
                if (searchClear) searchClear.hidden = false;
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

                let debounceTimer = null;
                searchInput.addEventListener("input", function () {
                    if (debounceTimer) clearTimeout(debounceTimer);
                    debounceTimer = setTimeout(function () {
                        applySearch(searchInput.value);
                    }, 90);
                });

                if (searchClear) {
                    searchClear.addEventListener("click", function () {
                        resetSearch();
                        searchInput.focus();
                    });
                }

                searchInput.addEventListener("keydown", function (event) {
                    if (event.key === "Escape" && searchInput.value) {
                        event.stopPropagation();
                        resetSearch();
                    }
                });
            }

            /* ------------------------------------------------------------------
             * Quick Actions: jump to the relevant part of the workspace.
             * ------------------------------------------------------------------ */
            const quickCards = container.querySelectorAll(".help-quick-card");

            quickCards.forEach(function (card) {
                card.addEventListener("click", function () {
                    const action = card.dataset.quick;

                    switch (action) {
                        case "upload": {
                            if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                                window.ProfilePopup.close();
                            }
                            const firstUpload = document.querySelector(".upload-row");
                            if (firstUpload) firstUpload.scrollIntoView({ behavior: "smooth", block: "center" });
                            break;
                        }
                        case "ask":
                        case "search": {
                            if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                                window.ProfilePopup.close();
                            }
                            const chatInput = document.getElementById("chatInput");
                            if (chatInput) {
                                chatInput.scrollIntoView({ behavior: "smooth", block: "center" });
                                setTimeout(function () { chatInput.focus(); }, 350);
                            }
                            break;
                        }
                        case "sources": {
                            if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                                window.ProfilePopup.close();
                            }
                            const resultsPanel = document.querySelector(".panel-right");
                            if (resultsPanel) resultsPanel.scrollIntoView({ behavior: "smooth", block: "center" });
                            break;
                        }
                        case "export":
                            console.log("Export Chat — coming soon.");
                            break;
                        case "workspace":
                            if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                                window.ProfilePopup.close();
                            }
                            break;
                    }
                });
            });

            initSearch();
        },

        destroy: function () {
            // No persistent listeners to clean up (all listeners are scoped to the container)
        }
    };
})();
