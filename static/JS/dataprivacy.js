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
            const downloadBtn = container.querySelector("[data-action='download-data']");
            const deleteBtn = container.querySelector("[data-action='delete-data']");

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
                                if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                                    window.ProfilePopup.close();
                                }
                            } else {
                                console.error("Save privacy failed:", data.error);
                            }
                        })
                        .catch(function (err) {
                            console.error("Save privacy error:", err);
                        });
                });
            }

            if (downloadBtn) {
                downloadBtn.addEventListener("click", function () {
                    window.location.href = "/workspace/api/data/download/";
                });
            }

            if (deleteBtn) {
                deleteBtn.addEventListener("click", function () {
                    if (confirm("Are you sure you want to permanently delete all your data? This action cannot be undone.")) {
                        fetch("/workspace/api/data/delete/", {
                            method: "POST",
                            headers: { "X-CSRFToken": csrf }
                        })
                            .then(function (res) { return res.json(); })
                            .then(function (data) {
                                if (data.success) {
                                    if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                                        window.ProfilePopup.close();
                                    }
                                }
                            })
                            .catch(function (err) {
                                console.error("Delete data error:", err);
                            });
                    }
                });
            }
        },

        destroy: function () {
            // No persistent listeners to clean up
        }
    };
})();
