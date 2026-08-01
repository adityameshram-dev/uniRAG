"use strict";
(function () {
    const overlay = document.getElementById("helpOverlay");
    const closeBtn = document.getElementById("closeHelpBtn");
    const cancelBtn = document.getElementById("cancelHelp");
    const tourBtn = document.getElementById("startTourBtn");
    const profileDropdown = document.getElementById("profileDropdown");
    const faqItems = document.querySelectorAll("#helpModal .faq-item");
    const faqQuestions = document.querySelectorAll("#helpModal .faq-question");
    const searchInput = document.getElementById("helpSearchInput");
    const searchBtn = document.getElementById("helpSearchBtn");
    let lastFocused = null;

    if (!overlay) return;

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

    if (closeBtn) closeBtn.addEventListener("click", closeHelp);
    if (cancelBtn) cancelBtn.addEventListener("click", closeHelp);

    if (tourBtn) {
        tourBtn.addEventListener("click", function () {
            closeHelp();
            console.log("Start tour requested");
        });
    }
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
    faqQuestions.forEach(function (question) {
        question.addEventListener("click", function () {
            const faqItem = this.closest(".faq-item");
            if (!faqItem) return;
            const isOpen = faqItem.classList.contains("open");
            const answer = faqItem.querySelector(".faq-answer");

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

        question.addEventListener("keydown", function (event) {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                this.click();
            }
        });
    });

    function performSearch(query) {
        if (!query.trim()) {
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

    window.openHelpModal = function () {
        openHelp();
    };
})();

