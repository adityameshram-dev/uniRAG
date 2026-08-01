"use strict";

(function () {
    const overlay = document.getElementById("historyOverlay");
    const closeBtn = document.getElementById("closeHistoryBtn");
    const cancelBtn = document.getElementById("cancelHistory");
    const clearBtn = document.getElementById("clearHistoryBtn");
    const historyList = document.getElementById("historyList");
    const profileDropdown = document.getElementById("profileDropdown");

    const typeChips = document.querySelectorAll("#historyModal .history-type-chip");
    const dateRange = document.getElementById("historyDateRange");

    let lastFocused = null;

    const sampleHistory = [
        { type: "search", title: "Machine learning research papers", meta: "3 results found", time: "2 hours ago" },
        { type: "upload", title: "meeting_notes.docx", meta: "12 pages", time: "5 hours ago" },
        { type: "extraction", title: "lecture_recording.mp3", meta: "Completed", time: "1 day ago" },
        { type: "search", title: "Climate change data analysis", meta: "8 results found", time: "2 days ago" },
        { type: "upload", title: "architecture_diagram.png", meta: "1.2 MB", time: "3 days ago" },
        { type: "search", title: "Neural network architectures", meta: "15 results found", time: "4 days ago" },
        { type: "extraction", title: "project_report.pdf", meta: "Completed", time: "5 days ago" },
        { type: "upload", title: "audio_recording.wav", meta: "45 MB", time: "1 week ago" },
    ];

    if (!overlay) return;

    function openHistory() {
        lastFocused = document.activeElement;

        overlay.dataset.open = "true";
        overlay.classList.remove("closing");
        overlay.setAttribute("aria-hidden", "false");

        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }

        document.body.style.overflow = "hidden";

        if (closeBtn) closeBtn.focus();

        renderHistory();
    }

    function closeHistory() {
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

    function renderHistory() {
        if (!historyList) return;

        const selectedType = document.querySelector("#historyModal .history-type-chip.active")?.dataset.type || "all";
        const selectedRange = dateRange ? dateRange.value : "all";

        let filtered = sampleHistory;
        if (selectedType !== "all") {
            filtered = sampleHistory.filter(function (item) {
                return item.type === selectedType;
            });
        }

        if (filtered.length === 0) {
            historyList.innerHTML = `
                <div class="history-empty-state">
                    <p>No history items found.</p>
                    <p class="history-empty-hint">Try changing your filters.</p>
                </div>
            `;
            return;
        }

        let html = "";
        filtered.forEach(function (item) {
            const iconMap = {
                search: "🔍",
                upload: "📄",
                extraction: "⚙️"
            };
            html += `
                <div class="history-item">
                    <div class="history-item-icon ${item.type}">
                        ${iconMap[item.type] || "📌"}
                    </div>
                    <div class="history-item-content">
                        <div class="history-item-title">${item.title}</div>
                        <div class="history-item-meta">${item.meta}</div>
                    </div>
                    <div class="history-item-time">${item.time}</div>
                </div>
            `;
        });

        historyList.innerHTML = html;
    }

    if (closeBtn) closeBtn.addEventListener("click", closeHistory);
    if (cancelBtn) cancelBtn.addEventListener("click", closeHistory);

    if (clearBtn) {
        clearBtn.addEventListener("click", function () {
            if (confirm("Are you sure you want to clear all history? This action cannot be undone.")) {
                if (historyList) {
                    historyList.innerHTML = `
                        <div class="history-empty-state">
                            <p>No history items found.</p>
                            <p class="history-empty-hint">Your activity will appear here once you start using UniRAG.</p>
                        </div>
                    `;
                }
            }
        });
    }

    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeHistory();
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && overlay.dataset.open === "true") {
            closeHistory();
        }
    });

    typeChips.forEach(function (chip) {
        chip.addEventListener("click", function () {
            typeChips.forEach(function (c) {
                c.classList.remove("active");
                const radio = c.querySelector("input[type='radio']");
                if (radio) radio.checked = false;
            });
            this.classList.add("active");
            const radio = this.querySelector("input[type='radio']");
            if (radio) radio.checked = true;
            renderHistory();
        });
    });

    if (dateRange) {
        dateRange.addEventListener("change", function () {
            renderHistory();
        });
    }

    window.openHistoryModal = function () {
        openHistory();
    };
})();

