/* =========================================================
   MY PROFILE MODAL
   - Centered popup overlay (same pattern as Settings)
   - Open from profile dropdown "My Profile"
   - Close: X button, Cancel, click backdrop, Escape
   - Profile information display with edit actions
   ========================================================= */
"use strict";

(function () {
    /* -----------------------------------------------------
       1. DOM references (null-safe)
       ----------------------------------------------------- */
    const overlay = document.getElementById("myprofileOverlay");
    const closeBtn = document.getElementById("closeMyProfileBtn");
    const cancelBtn = document.getElementById("cancelMyProfile");
    const saveBtn = document.getElementById("saveMyProfile");
    const profileDropdown = document.getElementById("profileDropdown");

    // Element that had focus before the modal opened (for restore)
    let lastFocused = null;

    /* -----------------------------------------------------
       2. Guard: if overlay is missing, do nothing
       ----------------------------------------------------- */
    if (!overlay) return;

    /* -----------------------------------------------------
       3. Open / Close with fade + scale animation
       ----------------------------------------------------- */
    function openMyProfile() {
        lastFocused = document.activeElement;

        overlay.dataset.open = "true";
        overlay.classList.remove("closing");
        overlay.setAttribute("aria-hidden", "false");

        // Close the profile dropdown when opening the modal
        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }

        // Prevent background scrolling
        document.body.style.overflow = "hidden";

        // Move focus into the modal (a11y)
        if (closeBtn) closeBtn.focus();
    }

    function closeMyProfile() {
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
    if (closeBtn) closeBtn.addEventListener("click", closeMyProfile);
    if (cancelBtn) cancelBtn.addEventListener("click", closeMyProfile);

    // Save Changes: placeholder for future backend integration
    if (saveBtn) {
        saveBtn.addEventListener("click", function () {
            closeMyProfile();
        });
    }

    // Clicking the dark backdrop closes the modal
    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeMyProfile();
        }
    });

    // Escape key closes the modal
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && overlay.dataset.open === "true") {
            closeMyProfile();
        }
    });

    /* -----------------------------------------------------
       5. Bind profile edit buttons (placeholder)
       ----------------------------------------------------- */
    document.querySelectorAll("#myprofileModal .setting-btn[data-action]").forEach(function (btn) {
        btn.addEventListener("click", function () {
            const action = this.dataset.action;
            console.log("Profile action:", action);
            // Placeholder: open edit form / modal for each action
        });
    });

    /* -----------------------------------------------------
       6. Expose open function globally so index.js / the
          profile dropdown can trigger the modal.
       ----------------------------------------------------- */
    window.openMyProfileModal = function () {
        openMyProfile();
    };
})();
