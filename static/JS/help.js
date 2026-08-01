/* =========================================================
   HELP MODAL
   - Centered popup overlay (same pattern as Settings)
   - Open from profile dropdown "Help"
   - Close: X button, Close, click backdrop, Escape
   - FAQ accordion with expand/collapse
   - Search help articles (placeholder)
   ========================================================= */
"use strict";

(function () {
    /* -----------------------------------------------------
       1. DOM references (null-safe)
       ----------------------------------------------------- */
    const overlay = document.getElementById("helpOverlay");
    const closeBtn = document.getElementById("closeHelpBtn");
    const cancelBtn = document.getElementById("cancelHelp");
    const tourBtn = document.getElementById("startTourBtn");
    const profileDropdown = document.getElementById("profileDropdown");

    // FAQ elements
    const faqItems = document.querySelectorAll("#helpModal .faq-item");
    const faqQuestions = document.querySelectorAll("#helpModal .faq-question");

    // Search elements
    const searchInput = document.getElementById("helpSearchInput");
    const searchBtn = document.getElementById("helpSearchBtn");

    // Element that had focus before the modal opened (for restore)
    let lastFocused = null;

    /* -----------------------------------------------------
       2. Guard: if overlay is missing, do nothing
       ----------------------------------------------------- */
    if (!overlay) return;

    /* -----------------------------------------------------
       3. Open / Close with fade + scale animation
       ----------------------------------------------------- */
    function openHelp() {
        lastFocused = document.activeElement;

        overlay.dataset.open = "true";
        overlay.classList.remove("closing");
        overlay.setAttribute("aria-hidden", "false");

        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }

        document.body.style.overflow = "hidden";

        if (closeBtn) closeBtn.focus();
    }

    function closeHelp() {
        overlay.classList.add("closing");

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

    /* -----------------------------------------------------
       4. Wire up close triggers
       ----------------------------------------------------- */
    if (closeBtn) closeBtn.addEventListener("click", closeHelp);
    if (cancelBtn) cancelBtn.addEventListener("click", closeHelp);

    // Start Tour button
    if (tourBtn) {
        tourBtn.addEventListener("click", function () {
            closeHelp();
            // Placeholder: start an interactive tour
            console.log("Start tour requested");
        });
    }

    // Clicking the dark backdrop closes the modal
    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeHelp();
        }
    });

    // Escape key closes the modal
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && overlay.dataset.open === "true") {
            closeHelp();
        }
    });

    /* -----------------------------------------------------
       5. FAQ Accordion
       ----------------------------------------------------- */
    faqQuestions.forEach(function (question) {
        question.addEventListener("click", function () {
            const faqItem = this.closest(".faq-item");
            if (!faqItem) return;

            const isOpen = faqItem.classList.contains("open");
            const answer = faqItem.querySelector(".faq-answer");

            // Toggle current item
            if (isOpen) {
                faqItem.classList.remove("open");
                this.setAttribute("aria-expanded", "false");
                if (answer) answer.hidden = true;
            } else {
                faqItem.classList.add("open");
                this.setAttribute("aria-expanded", "true");
                if (answer) answer.hidden = false;
            }
        });

        // Keyboard support: Enter/Space to toggle
        question.addEventListener("keydown", function (event) {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                this.click();
            }
        });
    });

    /* -----------------------------------------------------
       6. Search (placeholder)
       ----------------------------------------------------- */
    function performSearch(query) {
        if (!query.trim()) {
            // Show all FAQ items
            faqItems.forEach(function (item) {
                item.style.display = "";
            });
            return;
        }

        const lowerQuery = query.toLowerCase();

        faqItems.forEach(function (item) {
            const questionEl = item.querySelector(".faq-question span");
            const answerEl = item.querySelector(".faq-answer");
            if (!questionEl) return;

            const questionText = questionEl.textContent.toLowerCase();
            const answerText = answerEl ? answerEl.textContent.toLowerCase() : "";

            if (questionText.includes(lowerQuery) || answerText.includes(lowerQuery)) {
                item.style.display = "";
            } else {
                item.style.display = "none";
            }
        });
    }

    if (searchInput) {
        searchInput.addEventListener("input", function () {
            performSearch(this.value);
        });

        searchInput.addEventListener("keydown", function (event) {
            if (event.key === "Enter") {
                event.preventDefault();
                performSearch(this.value);
            }
        });
    }

    if (searchBtn) {
        searchBtn.addEventListener("click", function () {
            if (searchInput) {
                performSearch(searchInput.value);
            }
        });
    }

    /* -----------------------------------------------------
       7. Expose open function globally
       ----------------------------------------------------- */
    window.openHelpModal = function () {
        openHelp();
    };
})();
