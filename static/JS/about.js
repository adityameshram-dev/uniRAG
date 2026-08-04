"use strict";

/**
 * UniRAG About — Profile Popup fragment module.
 * ----------------------------------------------------------------------------
 * Renders inside the shared #profileContent popup (via /workspace/page/about/).
 * The About fragment is mostly static content, so init() is intentionally
 * minimal — it only wires any [data-action] buttons for future extension.
 */

(function () {
    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    window.UniRAGPopupPages.about = {
        init: function (container) {
            // Leftover data-action buttons (e.g. links) can be handled here.
            container.querySelectorAll("[data-action]").forEach(function (btn) {
                btn.addEventListener("click", function () {
                    const action = this.dataset.action;
                    console.log("About action:", action);
                });
            });
        },

        destroy: function () {
            // No persistent listeners to clean up
        }
    };
})();
