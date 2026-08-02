/* =========================================================
   SETTINGS MODAL
   - Centered popup overlay (NOT a separate page)
   - Open from profile dropdown "Settings"
   - Close: X button, Cancel, click backdrop, Escape
   - Theme (Light / Dark / System) persists in localStorage
   - Font Size & Accent Color are UI-only (placeholders)
   ========================================================= */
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
    /* -----------------------------------------------------
       1. DOM references (null-safe)
       ----------------------------------------------------- */
    const overlay = document.getElementById("settingsOverlay");
    const closeBtn = document.getElementById("closeSettingsBtn");
    const cancelBtn = document.getElementById("cancelSettings");
    const saveBtn = document.getElementById("saveSettings");
    const profileDropdown = document.getElementById("profileDropdown");

    // Theme radios
    const themeLight = document.getElementById("themeLight");
    const themeDark = document.getElementById("themeDark");
    const themeSystem = document.getElementById("themeSystem");

    // UI-only controls
    const fontSizeSelect = document.getElementById("fontSize");
    const accentButtons = document.querySelectorAll(".accent");

    const STORAGE_KEY = "uniRAG_theme";

    // Element that had focus before the modal opened (for restore)
    let lastFocused = null;

    /* -----------------------------------------------------
       2. Guard: if overlay is missing, do nothing
       ----------------------------------------------------- */
    if (!overlay) return;

    /* -----------------------------------------------------
       3. Open / Close with fade + scale animation
       ----------------------------------------------------- */
    function openSettings() {
        // Remember the element that opened the modal
        lastFocused = document.activeElement;

        overlay.dataset.open = "true";
        overlay.classList.remove("closing");
        overlay.setAttribute("aria-hidden", "false");

        // Close the profile dropdown when opening the modal
        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }

        // Prevent background scrolling while the modal is open
        document.body.style.overflow = "hidden";

        // Move focus into the modal (a11y)
        if (closeBtn) closeBtn.focus();
    }

    function closeSettings() {
        // Play the closing animation, then fully hide
        overlay.classList.add("closing");

        const finishClose = function () {
            // Guard: if the user reopened the modal while the closing
            // animation was running, do not force it shut.
            if (!overlay.classList.contains("closing")) return;

            overlay.dataset.open = "false";
            overlay.classList.remove("closing");
            overlay.setAttribute("aria-hidden", "true");
            document.body.style.overflow = "";

            // Restore focus to the triggering element
            if (lastFocused && typeof lastFocused.focus === "function") {
                lastFocused.focus();
            }
        };

        // If reduced-motion is enabled, the transition is disabled,
        // so fall back to a direct hide.
        const prefersReduced =
            window.matchMedia("(prefers-reduced-motion: reduce)").matches;

        if (prefersReduced) {
            finishClose();
        } else {
            // Wait for the CSS transition to end before hiding
            overlay.addEventListener("transitionend", finishClose, { once: true });

            // Safety fallback in case the transition never fires
            setTimeout(finishClose, 300);
        }
    }

    /* -----------------------------------------------------
       4. Wire up close triggers
       ----------------------------------------------------- */
    if (closeBtn) closeBtn.addEventListener("click", closeSettings);
    if (cancelBtn) cancelBtn.addEventListener("click", closeSettings);

    // Save Changes: placeholder for future backend integration
    if (saveBtn) {
        saveBtn.addEventListener("click", function () {
            closeSettings();
        });
    }

    // Clicking the dark backdrop closes the modal
    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeSettings();
        }
    });

    // Escape key closes the modal
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && overlay.dataset.open === "true") {
            closeSettings();
        }
    });

    /* -----------------------------------------------------
       5. Expose open function globally so index.js / the
          profile dropdown can trigger the modal.
       ----------------------------------------------------- */
    window.openSettingsModal = function () {
        openSettings();
    };

    /* -----------------------------------------------------
       6. THEME functionality (Light / Dark / System)
       ----------------------------------------------------- */

    // Dark media query — used for "System" mode
    const darkMedia = window.matchMedia("(prefers-color-scheme: dark)");

    // Apply a theme to the <html> root
    function applyTheme(theme) {
        const root = document.documentElement;

        if (theme === "dark") {
            root.classList.add("dark-theme");
        } else if (theme === "light") {
            root.classList.remove("dark-theme");
        } else {
            // System: follow the OS preference
            if (darkMedia.matches) {
                root.classList.add("dark-theme");
            } else {
                root.classList.remove("dark-theme");
            }
        }
    }

    // Persist the selected theme
    function saveTheme(theme) {
        try {
            localStorage.setItem(STORAGE_KEY, theme);
        } catch (error) {
            console.warn("Unable to save theme to localStorage:", error);
        }
    }

    // Restore the saved theme and sync the radio buttons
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

    // Handle theme radio changes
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

        // When OS theme changes while in "System" mode, re-apply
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

    /* -----------------------------------------------------
       7. UI-only controls (Font Size, Accent Color)
       These are intentionally non-functional placeholders.
       Connect them to your backend / theming engine later.
       ----------------------------------------------------- */

    function bindUiOnlyControls() {
        // Font Size — UI only
        if (fontSizeSelect) {
            fontSizeSelect.addEventListener("change", function () {
                // Placeholder: no-op
                console.log("Font size changed to:", this.value);
            });
        }

        // Accent Color — UI only
        accentButtons.forEach(function (button) {
            button.addEventListener("click", function () {
                accentButtons.forEach(function (btn) {
                    btn.classList.remove("active");
                });
                this.classList.add("active");

                // Placeholder: no-op
                console.log("Accent color selected:", this.dataset.accent);
            });
        });
    }

    /* -----------------------------------------------------
       8. Initialize
       ----------------------------------------------------- */
    loadTheme();
    bindThemeControls();
    bindUiOnlyControls();
})();

