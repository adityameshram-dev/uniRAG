"use strict";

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
    const overlay = document.getElementById("settingsOverlay");
    const closeBtn = document.getElementById("closeSettingsBtn");
    const cancelBtn = document.getElementById("cancelSettings");
    const saveBtn = document.getElementById("saveSettings");
    const profileDropdown = document.getElementById("profileDropdown");

    const themeLight = document.getElementById("themeLight");
    const themeDark = document.getElementById("themeDark");
    const themeSystem = document.getElementById("themeSystem");

    const fontSizeSelect = document.getElementById("fontSize");
    const accentButtons = document.querySelectorAll(".accent");

    const STORAGE_KEY = "uniRAG_theme";

    let lastFocused = null;

    if (!overlay) return;

    function openSettings() {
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

    function closeSettings() {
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

    if (closeBtn) closeBtn.addEventListener("click", closeSettings);
    if (cancelBtn) cancelBtn.addEventListener("click", closeSettings);

    if (saveBtn) {
        saveBtn.addEventListener("click", function () {
            closeSettings();
        });
    }

    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeSettings();
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && overlay.dataset.open === "true") {
            closeSettings();
        }
    });

    window.openSettingsModal = function () {
        openSettings();
    };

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
        } catch (error) {
            console.warn("Unable to save theme to localStorage:", error);
        }
    }

    function loadTheme() {
        let saved = null;
        try {
            saved = localStorage.getItem(STORAGE_KEY);
        } catch (error) {
            console.warn("Unable to read theme from localStorage:", error);
        }

        const theme = saved || "system";
        applyTheme(theme);

        if (themeLight && themeDark && themeSystem) {
            themeLight.checked = theme === "light";
            themeDark.checked = theme === "dark";
            themeSystem.checked = theme === "system";
        }
    }

    function bindThemeControls() {
        if (themeLight) {
            themeLight.addEventListener("change", function () {
                if (this.checked) {
                    applyTheme("light");
                    saveTheme("light");
                }
            });
        }

        if (themeDark) {
            themeDark.addEventListener("change", function () {
                if (this.checked) {
                    applyTheme("dark");
                    saveTheme("dark");
                }
            });
        }

        if (themeSystem) {
            themeSystem.addEventListener("change", function () {
                if (this.checked) {
                    applyTheme("system");
                    saveTheme("system");
                }
            });
        }

        if (darkMedia.addEventListener) {
            darkMedia.addEventListener("change", function () {
                let current = null;
                try {
                    current = localStorage.getItem(STORAGE_KEY);
                } catch (error) {
                    current = "system";
                }
                if (current === "system") {
                    applyTheme("system");
                }
            });
        }
    }

    function bindUiOnlyControls() {
        if (fontSizeSelect) {
            fontSizeSelect.addEventListener("change", function () {
                console.log("Font size changed to:", this.value);
            });
        }

        accentButtons.forEach(function (button) {
            button.addEventListener("click", function () {
                accentButtons.forEach(function (btn) {
                    btn.classList.remove("active");
                });
                this.classList.add("active");

                console.log("Accent color selected:", this.dataset.accent);
            });
        });
    }

    loadTheme();
    bindThemeControls();
    bindUiOnlyControls();
})();

