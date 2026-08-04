 "use strict";

// Theme initialization – runs once on page load (independent of popup)
(function () {
    try {
        var theme = localStorage.getItem('uniRAG_theme') || 'system';
        var dark = theme === 'dark' ||
            (theme === 'system' &&
                window.matchMedia('(prefers-color-scheme: dark)').matches);
        if (dark) document.documentElement.classList.add('dark-theme');
    } catch (e) { }
})();

(function () {
    // Bind theme controls globally (they live in the settings fragment)
    const STORAGE_KEY = "uniRAG_theme";
    const darkMedia = window.matchMedia("(prefers-color-scheme: dark)");

    function applyTheme(theme) {
        const root = document.documentElement;
        if (theme === "dark") {
            root.classList.add("dark-theme");
        } else if (theme === "light") {
            root.classList.remove("dark-theme");
        } else {
            if (darkMedia.matches) {
                root.classList.add("dark-theme");
            } else {
                root.classList.remove("dark-theme");
            }
        }
    }

    function saveTheme(theme) {
        try {
            localStorage.setItem(STORAGE_KEY, theme);
        } catch (e) {
            console.warn("Unable to save theme:", e);
        }
    }

    // Load saved theme and apply
    (function loadTheme() {
        var saved = null;
        try { saved = localStorage.getItem(STORAGE_KEY); } catch (e) {}
        applyTheme(saved || "system");
    })();

    // Dark media change listener (for system theme)
    if (darkMedia.addEventListener) {
        darkMedia.addEventListener("change", function () {
            var current = null;
            try { current = localStorage.getItem(STORAGE_KEY); } catch (e) { current = "system"; }
            if (current === "system") applyTheme("system");
        });
    }

    // Register settings page module
    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    window.UniRAGPopupPages.settings = {
        init: function (container) {
            // Theme radios
            var themeLight = container.querySelector("#themeLight");
            var themeDark = container.querySelector("#themeDark");
            var themeSystem = container.querySelector("#themeSystem");
            var fontSizeSelect = container.querySelector("#fontSize");
            var accentButtons = container.querySelectorAll(".accent");
            var saveBtn = container.querySelector("#saveSettings");
            var cancelBtn = container.querySelector("#cancelSettings");
            var banner = container.querySelector("#settingsSaveBanner");
            var csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

            // Selected accent data
            var activeAccent = "blue";

            // Load saved settings from backend
            fetch("/workspace/api/settings/get/", {
                headers: { "X-Requested-With": "XMLHttpRequest" }
            })
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    if (data.success && data.settings) {
                        var s = data.settings;
                        if (themeLight && themeDark && themeSystem) {
                            themeLight.checked = s.theme === "light";
                            themeDark.checked = s.theme === "dark";
                            themeSystem.checked = s.theme === "system";
                        }
                        if (fontSizeSelect && s.font_size) {
                            fontSizeSelect.value = s.font_size;
                        }
                        if (s.accent_color && accentButtons.length) {
                            activeAccent = s.accent_color;
                            accentButtons.forEach(function (b) {
                                b.classList.toggle("active", b.dataset.accent === s.accent_color);
                            });
                        }
                    }
                })
                .catch(function (err) {
                    console.error("Load settings error:", err);
                });

            function bindRadio(radio, theme) {
                if (!radio) return;
                radio.addEventListener("change", function () {
                    if (this.checked) {
                        applyTheme(theme);
                        saveTheme(theme);
                    }
                });
            }
            bindRadio(themeLight, "light");
            bindRadio(themeDark, "dark");
            bindRadio(themeSystem, "system");

            // Font size (local)
            if (fontSizeSelect) {
                fontSizeSelect.addEventListener("change", function () {
                    try {
                        localStorage.setItem("uniRAG_fontSize", this.value);
                    } catch (e) {}
                });
            }

            // Accent color
            accentButtons.forEach(function (btn) {
                btn.addEventListener("click", function () {
                    accentButtons.forEach(function (b) { b.classList.remove("active"); });
                    this.classList.add("active");
                    activeAccent = this.dataset.accent;
                });
            });

            // Save button – persist to backend
            if (saveBtn) {
                saveBtn.addEventListener("click", function () {
                    var theme = "system";
                    if (themeDark && themeDark.checked) theme = "dark";
                    else if (themeLight && themeLight.checked) theme = "light";

                    var body = new URLSearchParams();
                    body.append("theme", theme);
                    body.append("font_size", fontSizeSelect ? fontSizeSelect.value : "medium");
                    body.append("accent_color", activeAccent);

                    fetch("/workspace/api/settings/save/", {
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
                                setTimeout(function () {
                                    if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                                        window.ProfilePopup.close();
                                    }
                                }, 600);
                            } else {
                                console.error("Save settings failed:", data.error);
                            }
                        })
                        .catch(function (err) {
                            console.error("Save settings error:", err);
                        });
                });
            }

            // Cancel button
            if (cancelBtn) {
                cancelBtn.addEventListener("click", function () {
                    if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                        window.ProfilePopup.close();
                    }
                });
            }

            // Action buttons: "Edit" buttons navigate to edit-profile popup
            container.querySelectorAll("[data-action='edit-profile']").forEach(function (btn) {
                btn.addEventListener("click", function () {
                    if (window.ProfilePopup && typeof window.ProfilePopup.open === "function") {
                        window.ProfilePopup.open("editprofile");
                    }
                });
            });

            // Delete account action
            container.querySelectorAll("[data-action='delete-account']").forEach(function (btn) {
                btn.addEventListener("click", function () {
                    if (confirm("Are you sure you want to permanently delete your account? This action cannot be undone.")) {
                        fetch("/workspace/api/profile/delete/", {
                            method: "POST",
                            headers: { "X-CSRFToken": csrf }
                        })
                            .then(function (res) { return res.json(); })
                            .then(function (data) {
                                if (data.success) {
                                    window.location.href = "/logout/";
                                } else {
                                    alert(data.error || "Failed to delete account.");
                                }
                            })
                            .catch(function (err) {
                                console.error("Delete account error:", err);
                                alert("An unexpected error occurred.");
                            });
                    }
                });
            });
        },

        destroy: function () {
            // No persistent listeners to clean up (everything is inside the container)
        }
    };
})();

