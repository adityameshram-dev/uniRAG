"use strict";

(function () {
    const overlay = document.getElementById("myprofileOverlay");
    const closeBtn = document.getElementById("closeMyProfileBtn");
    const cancelBtn = document.getElementById("cancelMyProfile");
    const saveBtn = document.getElementById("saveMyProfile");
    const profileDropdown = document.getElementById("profileDropdown");

    let lastFocused = null;

    if (!overlay) return;

    function openMyProfile() {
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

    if (closeBtn) closeBtn.addEventListener("click", closeMyProfile);
    if (cancelBtn) cancelBtn.addEventListener("click", closeMyProfile);

    if (saveBtn) {
        saveBtn.addEventListener("click", function () {
            closeMyProfile();
        });
    }

    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeMyProfile();
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && overlay.dataset.open === "true") {
            closeMyProfile();
        }
    });

    document.querySelectorAll("#myprofileModal .setting-btn[data-action]").forEach(function (btn) {
        btn.addEventListener("click", function () {
            const action = this.dataset.action;
            console.log("Profile action:", action);
        });
    });

    window.openMyProfileModal = function () {
        openMyProfile();
    };
})();

