"use strict";

(function () {
    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    function escapeHtml(str) {
        var s = String(str == null ? "" : str);
        return s.replace(/&/g, '&amp;')
                .replace(/</g, '<')
                .replace(/>/g, '>')
                .replace(/"/g, '"')
                .replace(/'/g, '&#39;');
    }

    window.UniRAGPopupPages.history = {
        // Passed a container (the #profileContent fragment root)
        init: function (container) {
            const historyList = container.querySelector("#historyList");
            const typeChips = container.querySelectorAll(".history-type-chip");
            const dateRange = container.querySelector("#historyDateRange");
            const clearBtn = container.querySelector("#clearHistoryBtn");
            const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

            let items = [];
            let activeType = "all";
            let activeRange = "all";

            const self = this;

            this.render = function () {
                if (!historyList) return;

                let filtered = items;
                if (activeType !== "all") {
                    filtered = items.filter(function (item) {
                        return item.type === activeType;
                    });
                }

                if (filtered.length === 0) {
                    historyList.innerHTML = `
                        <div class="history-empty-state">
                            <p>No history items found.</p>
                            <p class="history-empty-hint">Your activity will appear here once you start using UniRAG.</p>
                        </div>
                    `;
                    return;
                }

                let html = "";
                const iconMap = { search: "🔍", upload: "📄", extraction: "⚙️" };
                filtered.forEach(function (item) {
                    html += `
                        <div class="history-item">
                            <div class="history-item-icon ${item.type}">
                                ${iconMap[item.type] || "📌"}
                            </div>
                            <div class="history-item-content">
                                <div class="history-item-title">${escapeHtml(item.title)}</div>
                                <div class="history-item-meta">${escapeHtml(item.meta)}</div>
                            </div>
                            <div class="history-item-time">${escapeHtml(item.time)}</div>
                        </div>
                    `;
                });
                historyList.innerHTML = html;
            };

            // Type chips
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
                    activeType = this.dataset.type;
                    self.render();
                });
            });

            if (dateRange) {
                dateRange.addEventListener("change", function () {
                    activeRange = this.value;
                    self.render();
                });
            }

            if (clearBtn) {
                clearBtn.addEventListener("click", function () {
                    if (confirm("Are you sure you want to clear all history? This action cannot be undone.")) {
                        fetch("/workspace/api/history/clear/", {
                            method: "POST",
                            headers: { "X-CSRFToken": csrf }
                        })
                            .then(function (res) { return res.json(); })
                            .then(function (data) {
                                if (data.success) {
                                    items = [];
                                    self.render();
                                }
                            })
                            .catch(function (err) {
                                console.error("Clear history error:", err);
                            });
                    }
                });
            }

            // Load history from backend
            fetch("/workspace/api/history/get/", {
                headers: { "X-Requested-With": "XMLHttpRequest" }
            })
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    if (data.success && Array.isArray(data.history)) {
                        items = data.history;
                    }
                    self.render();
                })
                .catch(function (err) {
                    console.error("Load history error:", err);
                    self.render();
                });
        },

        destroy: function () {
            // No persistent listeners to clean up
        }
    };
})();
