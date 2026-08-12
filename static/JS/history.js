"use strict";

(function () {
    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    function escapeHtml(str) {
        var s = String(str == null ? "" : str);
        return s.replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;')
                .replace(/'/g, '&#39;');
    }

    // Parse a history timestamp ("YYYY-MM-DD HH:MM:SS" or ISO-like) into a Date.
    function parseHistoryTime(value) {
        if (!value) return null;
        var m = String(value).match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})/);
        if (m) {
            return new Date(
                Number(m[1]),
                Number(m[2]) - 1,
                Number(m[3]),
                Number(m[4]),
                Number(m[5]),
                Number(m[6])
            );
        }
        var d = new Date(String(value).replace(" ", "T"));
        return isNaN(d.getTime()) ? null : d;
    }

    // Check whether an item's timestamp falls inside the selected date range.
    function matchesDateRange(itemTime, range) {
        if (!range || range === "all" || range === "custom") return true;
        var date = parseHistoryTime(itemTime);
        if (!date) return false;

        var now = new Date();
        var startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        var startOfYesterday = new Date(startOfToday);
        startOfYesterday.setDate(startOfToday.getDate() - 1);

        switch (range) {
            case "today":
                return date >= startOfToday;
            case "yesterday":
                return date >= startOfYesterday && date < startOfToday;
            case "last7": {
                var cutoff7 = new Date(startOfToday);
                cutoff7.setDate(startOfToday.getDate() - 7);
                return date >= cutoff7;
            }
            case "last30": {
                var cutoff30 = new Date(startOfToday);
                cutoff30.setDate(startOfToday.getDate() - 30);
                return date >= cutoff30;
            }
            default:
                return true;
        }
    }

    window.UniRAGPopupPages.history = {
        // Passed a container (the #profileContent fragment root)
        init: function (container) {
            const historyList = container.querySelector("#historyList");
            const typeChips = container.querySelectorAll(".history-type-chip");
            const dateRange = container.querySelector("#historyDateRange");
            const clearBtn = container.querySelector("#clearHistoryBtn");
            const clearModal = container.querySelector("#clearHistoryModal");
            const confirmClearBtn = container.querySelector("#confirmClearHistoryBtn");
            const renameModal = container.querySelector("#renameChatModal");
            const renameInput = container.querySelector("#renameChatInput");
            const confirmRenameBtn = container.querySelector("#confirmRenameChatBtn");
            const deleteModal = container.querySelector("#deleteChatModal");
            const confirmDeleteBtn = container.querySelector("#confirmDeleteChatBtn");
            const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

            let items = [];
            let activeType = "all";
            let activeRange = "all";
            let pendingRenameChatId = null;
            let pendingDeleteChatId = null;

            const self = this;

            this.render = function () {
                if (!historyList) return;

                let filtered = items;
                if (activeType === "all") {
                    filtered = filtered.filter(function (item) {
                        return item.type !== "chat";
                    });
                } else if (activeType !== "all") {
                    filtered = filtered.filter(function (item) {
                        return item.type === activeType;
                    });
                }
                if (activeRange !== "all") {
                    filtered = filtered.filter(function (item) {
                        return matchesDateRange(item.time, activeRange);
                    });
                }

                if (filtered.length === 0) {
                    const hasItems = items.length > 0;
                    historyList.innerHTML = `
                        <div class="history-empty-state">
                            <p>${hasItems ? "No history items match your filters." : "No history items found."}</p>
                            <p class="history-empty-hint">${hasItems
                                ? "Try changing the date range or activity type."
                                : "Your activity will appear here once you start using UniRAG."}</p>
                        </div>
                    `;
                    return;
                }

                let html = "";
                const iconMap = { search: "🔍", chat: "💬", upload: "📄", extraction: "⚙️" };
                filtered.forEach(function (item) {
                    const isChat = item.type === "chat";
                    const chatId = item.chat_id != null ? String(item.chat_id) : "";

                    if (isChat) {
                        html += `
                            <div class="history-item history-item-chat" data-chat-id="${escapeHtml(chatId)}">
                                <div class="history-item-icon chat">
                                    ${iconMap[item.type] || "💬"}
                                </div>
                                <div class="history-item-content">
                                    <div class="history-item-title">${escapeHtml(item.title)}</div>
                                    <div class="history-item-meta">${escapeHtml(item.meta)}</div>
                                </div>
                                <div class="history-item-actions">
                                    <div class="history-item-actions-row">
                                        <button type="button" class="history-item-action history-item-action-edit"
                                            data-edit-chat="${escapeHtml(chatId)}" title="Rename chat" aria-label="Rename chat">
                                            ✏️
                                        </button>
                                        <button type="button" class="history-item-action history-item-action-delete"
                                            data-delete-chat="${escapeHtml(chatId)}" title="Delete chat" aria-label="Delete chat">
                                            🗑️
                                        </button>
                                    </div>
                                    <div class="history-item-time">${escapeHtml(item.time)}</div>
                                </div>
                            </div>
                        `;
                    } else {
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
                    }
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

            // ---- Clear All History confirmation modal ----
            function openClearModal() {
                if (clearModal) clearModal.classList.add("open");
            }

            function closeClearModal() {
                if (clearModal) clearModal.classList.remove("open");
            }

            if (clearBtn) {
                clearBtn.addEventListener("click", function () {
                    openClearModal();
                });
            }

            if (clearModal) {
                clearModal.querySelectorAll("[data-close-clear-history-modal]").forEach(function (el) {
                    el.addEventListener("click", closeClearModal);
                });
            }

            if (confirmClearBtn) {
                confirmClearBtn.addEventListener("click", function () {
                    closeClearModal();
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
                });
            }

            // ---- Per-chat actions (event delegation: survives re-renders) ----
            if (historyList) {
                historyList.addEventListener("click", function (event) {
                    const editBtn = event.target.closest("[data-edit-chat]");
                    if (editBtn) {
                        event.stopPropagation();
                        openRenameModal(editBtn.getAttribute("data-edit-chat"));
                        return;
                    }

                    const delBtn = event.target.closest("[data-delete-chat]");
                    if (delBtn) {
                        event.stopPropagation();
                        openDeleteModal(delBtn.getAttribute("data-delete-chat"));
                        return;
                    }

                    const chatItem = event.target.closest(".history-item-chat");
                    if (chatItem) {
                        const chatId = chatItem.getAttribute("data-chat-id");
                        if (!chatId) return;
                        if (window.UniRAGChat && typeof window.UniRAGChat.loadChatConversation === 'function') {
                            window.UniRAGChat.loadChatConversation(chatId);
                            ProfilePopup.close();
                        }
                    }
                });
            }

            // ---- Rename single chat ----
            function openRenameModal(chatId) {
                if (!renameModal) return;
                pendingRenameChatId = chatId;
                const chat = items.find(function (i) {
                    return String(i.chat_id) === String(chatId);
                });
                renameInput.value = (chat && chat.title) || "";
                renameModal.classList.add("open");
                setTimeout(function () { renameInput.focus(); renameInput.select(); }, 60);
            }

            function closeRenameModal() {
                if (!renameModal) return;
                renameModal.classList.remove("open");
                pendingRenameChatId = null;
            }

            if (confirmRenameBtn) {
                confirmRenameBtn.addEventListener("click", function () {
                    const newTitle = renameInput.value.trim();
                    if (!newTitle || !pendingRenameChatId) return;

                    fetch(`/workspace/api/history/chat/${encodeURIComponent(pendingRenameChatId)}/rename/`, {
                        method: "POST",
                        headers: { "X-CSRFToken": csrf },
                        body: new URLSearchParams({ title: newTitle })
                    })
                        .then(function (res) { return res.json(); })
                        .then(function (data) {
                            if (data.success) {
                                const chat = items.find(function (i) {
                                    return String(i.chat_id) === String(data.chat_id);
                                });
                                if (chat) {
                                    chat.title = data.title || newTitle;
                                }
                                self.render();
                            }
                        })
                        .catch(function (err) {
                            console.error("Rename chat error:", err);
                        })
                        .finally(function () {
                            closeRenameModal();
                        });
                });
            }

            if (renameModal) {
                renameModal.querySelectorAll("[data-close-rename-chat-modal]").forEach(function (el) {
                    el.addEventListener("click", closeRenameModal);
                });
                renameInput.addEventListener("keydown", function (event) {
                    event.stopPropagation();
                    if (event.key === "Enter") {
                        event.preventDefault();
                        if (confirmRenameBtn) confirmRenameBtn.click();
                    } else if (event.key === "Escape") {
                        closeRenameModal();
                    }
                });
            }

            // ---- Delete single chat ----
            function openDeleteModal(chatId) {
                if (!deleteModal) return;
                pendingDeleteChatId = chatId;
                deleteModal.classList.add("open");
            }

            function closeDeleteModal() {
                if (!deleteModal) return;
                deleteModal.classList.remove("open");
                pendingDeleteChatId = null;
            }

            if (confirmDeleteBtn) {
                confirmDeleteBtn.addEventListener("click", function () {
                    if (!pendingDeleteChatId) return;

                    fetch(`/workspace/api/history/chat/${encodeURIComponent(pendingDeleteChatId)}/delete/`, {
                        method: "POST",
                        headers: { "X-CSRFToken": csrf }
                    })
                        .then(function (res) { return res.json(); })
                        .then(function (data) {
                            if (data.success) {
                                items = items.filter(function (i) {
                                    return String(i.chat_id) !== String(data.chat_id);
                                });
                                self.render();
                            }
                        })
                        .catch(function (err) {
                            console.error("Delete chat error:", err);
                        })
                        .finally(function () {
                            closeDeleteModal();
                        });
                });
            }

            if (deleteModal) {
                deleteModal.querySelectorAll("[data-close-delete-chat-modal]").forEach(function (el) {
                    el.addEventListener("click", closeDeleteModal);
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
