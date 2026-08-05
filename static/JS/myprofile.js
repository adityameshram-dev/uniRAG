"use strict";

(function () {
    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    window.UniRAGPopupPages.myprofile = {
        init: function (container) {
            // "Edit Profile" button opens the Edit Profile page in the popup
            const editBtn = container.querySelector("#editProfileBtn");
            if (editBtn) {
                editBtn.addEventListener("click", function () {
                    if (window.ProfilePopup && typeof window.ProfilePopup.open === "function") {
                        window.ProfilePopup.open("editprofile");
                    }
                });
            }

            // Any leftover data-action buttons (e.g. change avatar) can be handled here
            container.querySelectorAll("[data-action]").forEach(function (btn) {
                btn.addEventListener("click", function () {
                    const action = this.dataset.action;
                    console.log("Profile action:", action);
                });
            });
        },

        destroy: function () {
            // No persistent listeners to clean up
        }
    };
})();
