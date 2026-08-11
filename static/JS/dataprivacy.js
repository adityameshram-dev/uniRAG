"use strict";

(function () {
    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    function loadToggles(container, prefs) {
        var map = {
            analyticsToggle: "analytics",
            trainingToggle: "training",
            thirdPartyToggle: "thirdParty",
            functionalCookies: "functionalCookies",
            analyticsCookies: "analyticsCookies"
        };
        Object.keys(map).forEach(function (id) {
            var el = container.querySelector("#" + id);
            if (el) {
                el.checked = prefs[map[id]] !== false;
            }
        });
    }

    function collectToggles(container) {
        var map = {
            analyticsToggle: "analytics",
            trainingToggle: "training",
            thirdPartyToggle: "thirdParty",
            functionalCookies: "functionalCookies",
            analyticsCookies: "analyticsCookies"
        };
        var prefs = {};
        Object.keys(map).forEach(function (id) {
            var el = container.querySelector("#" + id);
            prefs[map[id]] = el ? el.checked : true;
        });
        return prefs;
    }

    window.UniRAGPopupPages.dataprivacy = {
        init: function (container) {
            const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
            const saveBtn = container.querySelector("#saveDataPrivacy");
            const cancelBtn = container.querySelector("#cancelDataPrivacy");
            const downloadBtn = container.querySelector("[data-action='download-data']");
            const deleteBtn = container.querySelector("[data-action='delete-data']");
            const banner = container.querySelector("#privacySaveBanner");
            const downloadModal = container.querySelector("#downloadDataModal");
            const deleteModal = container.querySelector("#deleteDataModal");
            const confirmDownloadBtn = container.querySelector("#confirmDownloadDataBtn");
            const confirmDeleteBtn = container.querySelector("#confirmDeleteDataBtn");

            // Load saved preferences from backend
            fetch("/workspace/api/privacy/get/", {
                headers: { "X-Requested-With": "XMLHttpRequest" }
            })
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    if (data.success && data.privacy) {
                        loadToggles(container, data.privacy);
                    }
                })
                .catch(function (err) {
                    console.error("Load privacy error:", err);
                });

            function closePopup() {
                if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                    window.ProfilePopup.close();
                }
            }

            function openModal(modal) {
                if (modal) modal.classList.add("open");
            }

            function closeModal(modal) {
                if (modal) modal.classList.remove("open");
            }

            if (saveBtn) {
                saveBtn.addEventListener("click", function () {
                    const prefs = collectToggles(container);
                    const body = new URLSearchParams();
                    Object.keys(prefs).forEach(function (key) {
                        body.append(key, prefs[key] ? "1" : "0");
                    });

                    fetch("/workspace/api/privacy/save/", {
                        method: "POST",
                        headers: {
                            "X-CSRFToken": csrf,
                            "Content-Type": "application/x-www-form-urlencoded"
                        },
                        body: body.toString()
                    })
                        .then(function (res) { return res.json(); })
                        .then(function (data) {
                            if (data.success) {
                                if (banner) banner.hidden = false;
                                setTimeout(closePopup, 600);
                            } else {
                                console.error("Save privacy failed:", data.error);
                            }
                        })
                        .catch(function (err) {
                            console.error("Save privacy error:", err);
                        });
                });
            }

            // Cancel button closes the popup
            if (cancelBtn) {
                cancelBtn.addEventListener("click", closePopup);
            }

            // ---- Confirmation modals (same pattern as Clear All History) ----
            if (downloadBtn) {
                downloadBtn.addEventListener("click", function () {
                    openModal(downloadModal);
                });
            }

            if (deleteBtn) {
                deleteBtn.addEventListener("click", function () {
                    openModal(deleteModal);
                });
            }

            if (downloadModal) {
                downloadModal.querySelectorAll("[data-close-download-data-modal]").forEach(function (el) {
                    el.addEventListener("click", function () {
                        closeModal(downloadModal);
                    });
                });
            }

            if (deleteModal) {
                deleteModal.querySelectorAll("[data-close-delete-data-modal]").forEach(function (el) {
                    el.addEventListener("click", function () {
                        closeModal(deleteModal);
                    });
                });
            }

            if (confirmDownloadBtn) {
                confirmDownloadBtn.addEventListener("click", function () {
                    closeModal(downloadModal);
                    window.location.href = "/workspace/api/data/download/";
                });
            }

            if (confirmDeleteBtn) {
                confirmDeleteBtn.addEventListener("click", function () {
                    closeModal(deleteModal);
                    fetch("/workspace/api/data/delete/", {
                        method: "POST",
                        headers: { "X-CSRFToken": csrf }
                    })
                        .then(function (res) { return res.json(); })
                        .then(function (data) {
                            if (data.success) {
                                // Show a success toast (same pattern as the
                                // "Profile updated successfully" toast in My Profile).
                                if (typeof showProfileToast === "function") {
                                    showProfileToast("Your data has been deleted successfully.", "success");
                                }
                                // Immediately reflect the deletion on the dashboard
                                // (upload feed, stats, chat log, and sources) so the
                                // user does not have to manually refresh the page.
                                resetDashboardAfterDelete();
                                // Close the popup after the toast is visible.
                                setTimeout(closePopup, 900);
                            } else {
                                console.error("Delete data failed:", data.error);
                            }
                        })
                        .catch(function (err) {
                            console.error("Delete data error:", err);
                        });
                });
            }

            // Reset the main workspace dashboard state right after delete so it
            // reflects the cleared data without requiring a page reload.
            function resetDashboardAfterDelete() {
                try {
                    // Reset upload feed list.
                    const feed = document.getElementById("uploadFeed");
                    if (feed) feed.innerHTML = "";

                    // Reset index statistics in-memory state.
                    if (typeof state === "object" && state && state.stats) {
                        state.stats.pdfs = 0;
                        state.stats.documents = 0;
                        state.stats.images = 0;
                        state.stats.audios = 0;
                    }
                    if (typeof updateStatistics === "function") {
                        updateStatistics();
                    }

                    // Clear the chat log and sources panel.
                    const chat = document.getElementById("chatLog");
                    if (chat) chat.innerHTML = "";
                    const sources = document.getElementById("sourcesBody");
                    if (sources) {
                        sources.innerHTML =
                            '<p class="results-empty">No source available.</p>';
                    }
                    // Reset sources state so filters don't resurrect old items.
                    if (typeof state === "object" && state) {
                        state.sources = [];
                        state.currentTab = "all";
                    }
                } catch (e) {
                    // Best-effort refresh — never break the delete flow.
                    console.error("Dashboard refresh error:", e);
                }
            }
        },

        destroy: function () {
            // No persistent listeners to clean up
        }
    };
})();
