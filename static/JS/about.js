"use strict";

(function () {
    const overlay = document.getElementById("aboutOverlay");
    const closeBtn = document.getElementById("closeAboutBtn");
    const cancelBtn = document.getElementById("cancelAbout");
    const profileDropdown = document.getElementById("profileDropdown");

    let lastFocused = null;

    if (!overlay) return;

    function openAbout() {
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

    function closeAbout() {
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

    if (closeBtn) closeBtn.addEventListener("click", closeAbout);
    if (cancelBtn) cancelBtn.addEventListener("click", closeAbout);

    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            closeAbout();
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && overlay.dataset.open === "true") {
            closeAbout();
        }
    });

    window.openAboutModal = function () {
        openAbout();
    };
})();