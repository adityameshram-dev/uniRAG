/* =========================================================
   DATA PRIVACY MODAL
   - Centered popup overlay (same pattern as Settings)
   - Open from profile dropdown "Data Privacy"
   - Close: X button, Cancel, click backdrop, Escape
   - Toggle switches for privacy preferences
   ========================================================= */
"use strict";

(function () {
    /* -----------------------------------------------------
       1. DOM references (null-safe)
       ----------------------------------------------------- */
    const overlay = document.getElementById("dataprivacyOverlay");
    const closeBtn = document.getElementById("closeDataPrivacyBtn");
    const cancelBtn = document.getElementById("cancelDataPrivacy");
    const saveBtn = document.getElementById("saveDataPrivacy");
    const profileDropdown = document.getElementById("profileDropdown");

    // Toggle switches
    const analyticsToggle = document.getElementById("analyticsToggle");
    const trainingToggle = document.getElementById("trainingToggle");
    const thirdPartyToggle = document.getElementById("thirdPartyToggle");
    const functionalCookies = document.getElementById("functionalCookies");
    const analyticsCookies = document.getElementById("analyticsCookies");

    // Action buttons
    const downloadBtn = document.querySelector("#dataprivacyModal .setting-btn[data-action='download-data']");
    const deleteBtn = document.querySelector("#dataprivacyModal .setting-btn[data-action='delete-data']");

    const STORAGE_KEY = "uniRAG_privacy";

    // Element that had focus before the modal opened (for restore)
    let lastFocused = null;

    /* -----------------------------------------------------
       2. Guard: if overlay is missing, do nothing
       ----------------------------------------------------- */
    if (!overlay) return;

    /* -----------------------------------------------------
       3. Open / Close with fade + scale animation
       ----------------------------------------------------- */
    function openDataPrivacy() {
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

    function closeDataPrivacy() {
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
    if (closeBtn) closeBtn.addEventListener("click", closeDataPrivacy);
    if (cancelBtn) cancelBtn.addEventListener("click", closeDataPrivacy);

    // Save Preferences: persist to localStorage
    if (saveBtn) {
        saveBtn.addEventListener("click", function () {
            savePrivacyPreferences();
            closeDataPrivacy();
        });
    }

    // Clicking the dark backdrop closes the modal
    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeDataPrivacy();
        }
    });

    // Escape key closes the modal
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && overlay.dataset.open === "true") {
            closeDataPrivacy();
        }
    });

    /* -----------------------------------------------------
       5. Privacy preferences persistence
       ----------------------------------------------------- */
    function loadPrivacyPreferences() {
        try {
            const saved = localStorage.getItem(STORAGE_KEY);
            if (saved) {
                const prefs = JSON.parse(saved);
                if (analyticsToggle) analyticsToggle.checked = prefs.analytics !== false;
                if (trainingToggle) trainingToggle.checked = prefs.training === true;
                if (thirdPartyToggle) thirdPartyToggle.checked = prefs.thirdParty === true;
                if (functionalCookies) functionalCookies.checked = prefs.functionalCookies !== false;
                if (analyticsCookies) analyticsCookies.checked = prefs.analyticsCookies === true;
            }
        } catch (e) {
            console.warn("Unable to load privacy preferences:", e);
        }
    }

    function savePrivacyPreferences() {
        try {
            const prefs = {
                analytics: analyticsToggle ? analyticsToggle.checked : true,
                training: trainingToggle ? trainingToggle.checked : false,
                thirdParty: thirdPartyToggle ? thirdPartyToggle.checked : false,
                functionalCookies: functionalCookies ? functionalCookies.checked : true,
                analyticsCookies: analyticsCookies ? analyticsCookies.checked : false,
            };
            localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
            console.log("Privacy preferences saved:", prefs);
        } catch (e) {
            console.warn("Unable to save privacy preferences:", e);
        }
    }

    /* -----------------------------------------------------
       6. Action buttons (placeholder)
       ----------------------------------------------------- */
    if (downloadBtn) {
        downloadBtn.addEventListener("click", function () {
            console.log("Download data requested");
            // Placeholder: trigger backend download
        });
    }

    if (deleteBtn) {
        deleteBtn.addEventListener("click", function () {
            if (confirm("Are you sure you want to permanently delete all your data? This action cannot be undone.")) {
                console.log("Delete data requested");
                // Placeholder: trigger backend deletion
            }
        });
    }

    /* -----------------------------------------------------
       7. Initialize
       ----------------------------------------------------- */
    loadPrivacyPreferences();

    /* -----------------------------------------------------
       8. Expose open function globally
       ----------------------------------------------------- */
    window.openDataPrivacyModal = function () {
        openDataPrivacy();
    };
})();
