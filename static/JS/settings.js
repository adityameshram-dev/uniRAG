"use strict";

/* ==================================================================
   UniRAG — Settings popup module
   Loaded by the shared ProfilePopup controller (index.js) via
   window.UniRAGPopupPages.settings.init(content).

   Follows the SAME popup architecture as myprofile.js / history.js /
   dataprivacy.js / help.js:
     - init(content) is called with the fragment root (#settingsContent)
       after the fragment is injected into #profileContent.
     - destroy(content) removes all listeners added by init so no
       duplicate listeners survive across opens/closes.

   Features:
     - Theme (light / dark / system) with persistence + live media query
       applied on page load AND when the popup opens.
     - Accent color that actually restyles the workspace (CSS variables)
     - Real EN/HI frontend translation system for Settings + workspace UI
     - Change Password (wired to /workspace/api/profile/password/)
     - Logout (real Django logout URL)
     - Delete Account (wired to /workspace/api/profile/delete/, requires
       typing DELETE, uses CSRF)

   Storage, Clear Cache and Delete All Uploads were removed per request.
================================================================== */

(function () {
    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    // ------------------------------------------------------------------
    // Persistence keys
    // ------------------------------------------------------------------
    var STORAGE_KEYS = {
        theme: "uniRAG_theme",
        accent: "uniRAG_accent",
        language: "uniRAG_language",
    };

    var DEFAULT_THEME = "system";
    var DEFAULT_ACCENT = "blue";
    var DEFAULT_LANGUAGE = "en";

    // Registry of active Settings instances. ProfilePopup calls
    // module.destroy() with no arguments, so we track cleanup functions
    // here and clear all of them on destroy().
    var activeCleanups = [];

    // ------------------------------------------------------------------
    // Storage helpers
    // ------------------------------------------------------------------
    function storageGet(key, fallback) {
        try {
            var value = localStorage.getItem(key);
            return value === null ? fallback : value;
        } catch (err) {
            return fallback;
        }
    }

    function storageSet(key, value) {
        try {
            localStorage.setItem(key, value);
            return true;
        } catch (err) {
            console.warn("[settings] Could not persist '" + key + "':", err);
            return false;
        }
    }

    // ------------------------------------------------------------------
    // CSRF helper
    // ------------------------------------------------------------------
    function getCsrfToken() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute("content") : "";
    }

    function postForm(url, fields) {
        var body = new URLSearchParams();
        Object.keys(fields).forEach(function (key) {
            body.append(key, fields[key]);
        });
        return fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "X-CSRFToken": getCsrfToken(),
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            },
            body: body.toString(),
        }).then(function (response) {
            // Django JSON endpoints return parseable JSON even on 400/500.
            return response.json().catch(function () {
                return { success: false, error: "Unexpected server response (" + response.status + ")." };
            });
        });
    }

    // ------------------------------------------------------------------
    // Localised toast (mirrors showProfileToast used by myprofile)
    // ------------------------------------------------------------------
    function showToast(message, type) {
        type = type || "success";
        var toast = document.getElementById("settingsToast");
        if (!toast) {
            toast = document.createElement("div");
            toast.id = "settingsToast";
            toast.className = "settings-toast";
            toast.setAttribute("role", "status");
            document.body.appendChild(toast);
        }
        toast.textContent = message;
        toast.classList.remove("success", "error", "show");
        toast.classList.add(type);
        // Force reflow so the show transition re-runs on repeated toasts.
        void toast.offsetWidth;
        toast.classList.add("show");

        clearTimeout(toast._timer);
        toast._timer = setTimeout(function () {
            toast.classList.remove("show");
        }, 3200);
    }

    function removeToast() {
        var toast = document.getElementById("settingsToast");
        if (toast && toast.parentNode) {
            clearTimeout(toast._timer);
            toast.parentNode.removeChild(toast);
        }
    }

    // ------------------------------------------------------------------
    // i18n — real frontend translation dictionary
    // ------------------------------------------------------------------
    var I18N = {
        en: {
            // Settings
            "settings.title": "Settings",
            "settings.subtitle": "Manage your account, appearance and data preferences.",
            "settings.appearance": "Appearance",
            "settings.theme": "Theme",
            "settings.themeLight": "Light",
            "settings.themeDark": "Dark",
            "settings.themeSystem": "System",
            "settings.accent": "Accent Color",
            "settings.language": "Language",
            "settings.displayLanguage": "Display Language",
            "settings.langEnglish": "English",
            "settings.langHindi": "Hindi",
            "settings.security": "Security",
            "settings.password": "Password",
            "settings.passwordDesc": "Change your account password.",
            "settings.changePassword": "Change Password",
            "settings.account": "Account",
            "settings.deleteAccount": "Delete Account",
            "settings.deleteAccountDesc": "Permanently delete your account and all associated data. This cannot be undone.",
            "settings.deleteAccountBtn": "Delete Account",
            "settings.logout": "Logout",
            "settings.logoutFull": "Log Out of UniRAG",
            "settings.cancel": "Cancel",
            "settings.save": "Save Changes",
            "settings.passwordTitle": "Change Password",
            "settings.passwordSubtitle": "Choose a strong password you don't use elsewhere.",
            "settings.currentPassword": "Current Password",
            "settings.newPassword": "New Password",
            "settings.confirmPassword": "Confirm New Password",
            "settings.updatePassword": "Update Password",
            "settings.strengthEmpty": "Enter a new password",
            "settings.strengthWeak": "Weak — try adding more characters",
            "settings.strengthFair": "Fair — mix upper and lower case",
            "settings.strengthGood": "Good — add a number or symbol",
            "settings.strengthStrong": "Strong password",
            "settings.typeDelete": "Type DELETE to confirm",
            "settings.deleteAccountMessage": "This will permanently delete your account, all uploaded files, and your entire chat history. This action cannot be undone.",

            // Workspace UI (translated via selector map, no HTML changes)
            "workspace.brandSub": "Universal Retrieval-Augmented Generation System",
            "workspace.myProfile": "My Profile",
            "workspace.settings": "Settings",
            "workspace.history": "History",
            "workspace.dataPrivacy": "Data Privacy",
            "workspace.about": "About",
            "workspace.help": "Help",
            "workspace.logout": "Logout",
            "workspace.ingestion": "Data Ingestion",
            "workspace.ingestionSub": "Upload and index your knowledge sources.",
            "workspace.uploadPdf": "Upload PDF",
            "workspace.uploadDocx": "Upload DOCX",
            "workspace.uploadImages": "Upload Images",
            "workspace.uploadAudio": "Upload Audio",
            "workspace.dragDrop": "Click or Drag & Drop",
            "workspace.imageFormats": "PNG • JPG • JPEG • WEBP",
            "workspace.audioFormats": "WAV • MP3 • M4A • WEBM",
            "workspace.done": "Done",
            "workspace.indexStats": "Index Statistics",
            "workspace.pdfFiles": "PDF files",
            "workspace.documents": "Documents",
            "workspace.images": "Images",
            "workspace.audioFiles": "Audio Files",
            "workspace.refreshIndex": "Refresh Index",
            "workspace.askTitle": "Ask UniRAG",
            "workspace.messagePlaceholder": "Message UniRAG...",
            "workspace.sources": "Sources",
            "workspace.sourcesSub": "Retrieved documents used to generate the answer.",
            "workspace.tabAll": "All",
            "workspace.tabDocuments": "Documents",
            "workspace.tabImages": "Images",
            "workspace.tabAudio": "Audio",
            "workspace.tabPdf": "PDF",
            "workspace.noSource": "No source available.",

            // Confirmation dialog copy
            "confirm.logout.title": "Log out of UniRAG?",
            "confirm.logout.message": "You'll need to sign in again to access your workspace.",
            "confirm.logout.btn": "Log Out",

            // Toast / status
            "toast.preferencesSaved": "Preferences saved.",
            "toast.passwordChanged": "Password updated successfully.",
            "toast.accountDeleted": "Account deleted.",
            "toast.error": "Something went wrong. Please try again.",
            "toast.deleteConfirmError": "Please type DELETE to confirm.",
        },
        hi: {
            // Settings
            "settings.title": "सेटिंग्स",
            "settings.subtitle": "अपने खाते, रूप और डेटा प्राथमिकताएँ प्रबंधित करें।",
            "settings.appearance": "रूप-रंग",
            "settings.theme": "थीम",
            "settings.themeLight": "लाइट",
            "settings.themeDark": "डार्क",
            "settings.themeSystem": "सिस्टम",
            "settings.accent": "एक्सेंट रंग",
            "settings.language": "भाषा",
            "settings.displayLanguage": "प्रदर्शन भाषा",
            "settings.langEnglish": "अंग्रेज़ी",
            "settings.langHindi": "हिंदी",
            "settings.security": "सुरक्षा",
            "settings.password": "पासवर्ड",
            "settings.passwordDesc": "अपना खाता पासवर्ड बदलें।",
            "settings.changePassword": "पासवर्ड बदलें",
            "settings.account": "खाता",
            "settings.deleteAccount": "खाता हटाएँ",
            "settings.deleteAccountDesc": "अपना खाता और सभी संबद्ध डेटा स्थायी रूप से हटाएँ। इसे पूर्ववत नहीं किया जा सकता।",
            "settings.deleteAccountBtn": "खाता हटाएँ",
            "settings.logout": "लॉगआउट",
            "settings.logoutFull": "UniRAG से लॉग आउट करें",
            "settings.cancel": "रद्द करें",
            "settings.save": "परिवर्तन सहेजें",
            "settings.passwordTitle": "पासवर्ड बदलें",
            "settings.passwordSubtitle": "एक मज़बूत पासवर्ड चुनें जिसका उपयोग आप कहीं और न करें।",
            "settings.currentPassword": "वर्तमान पासवर्ड",
            "settings.newPassword": "नया पासवर्ड",
            "settings.confirmPassword": "नया पासवर्ड पुष्टि करें",
            "settings.updatePassword": "पासवर्ड अपडेट करें",
            "settings.strengthEmpty": "नया पासवर्ड दर्ज करें",
            "settings.strengthWeak": "कमज़ोर — और वर्ण जोड़ने का प्रयास करें",
            "settings.strengthFair": "ठीक — अपर और लोअर केस मिलाएँ",
            "settings.strengthGood": "अच्छा — एक संख्या या प्रतीक जोड़ें",
            "settings.strengthStrong": "मज़बूत पासवर्ड",
            "settings.typeDelete": "पुष्टि करने के लिए DELETE टाइप करें",
            "settings.deleteAccountMessage": "यह आपके खाते, सभी अपलोड की गई फ़ाइलें और आपका पूरा चैट इतिहास स्थायी रूप से हटा देगा। इसे पूर्ववत नहीं किया जा सकता।",

            // Workspace UI
            "workspace.brandSub": "यूनिवर्सल रिट्रीवल-ऑगमेंटेड जेनरेशन सिस्टम",
            "workspace.myProfile": "मेरी प्रोफ़ाइल",
            "workspace.settings": "सेटिंग्स",
            "workspace.history": "इतिहास",
            "workspace.dataPrivacy": "डेटा गोपनीयता",
            "workspace.about": "परिचय",
            "workspace.help": "सहायता",
            "workspace.logout": "लॉगआउट",
            "workspace.ingestion": "डेटा इंजेशन",
            "workspace.ingestionSub": "अपने ज्ञान स्रोत अपलोड और अनुक्रमित करें।",
            "workspace.uploadPdf": "PDF अपलोड करें",
            "workspace.uploadDocx": "DOCX अपलोड करें",
            "workspace.uploadImages": "छवियाँ अपलोड करें",
            "workspace.uploadAudio": "ऑडियो अपलोड करें",
            "workspace.dragDrop": "क्लिक करें या खींचें और छोड़ें",
            "workspace.imageFormats": "PNG • JPG • JPEG • WEBP",
            "workspace.audioFormats": "WAV • MP3 • M4A • WEBM",
            "workspace.done": "पूर्ण",
            "workspace.indexStats": "इंडेक्स आँकड़े",
            "workspace.pdfFiles": "PDF फ़ाइलें",
            "workspace.documents": "दस्तावेज़",
            "workspace.images": "छवियाँ",
            "workspace.audioFiles": "ऑडियो फ़ाइलें",
            "workspace.refreshIndex": "इंडेक्स रीफ़्रेश करें",
            "workspace.askTitle": "UniRAG से पूछें",
            "workspace.messagePlaceholder": "UniRAG को संदेश लिखें...",
            "workspace.sources": "स्रोत",
            "workspace.sourcesSub": "उत्तर उत्पन्न करने के लिए उपयोग किए गए दस्तावेज़।",
            "workspace.tabAll": "सभी",
            "workspace.tabDocuments": "दस्तावेज़",
            "workspace.tabImages": "छवियाँ",
            "workspace.tabAudio": "ऑडियो",
            "workspace.tabPdf": "PDF",
            "workspace.noSource": "कोई स्रोत उपलब्ध नहीं।",

            // Confirmation dialog copy
            "confirm.logout.title": "UniRAG से लॉग आउट करें?",
            "confirm.logout.message": "अपने कार्यक्षेत्र तक पहुँचने के लिए आपको फिर से साइन इन करना होगा।",
            "confirm.logout.btn": "लॉग आउट",

            // Toast / status
            "toast.preferencesSaved": "प्राथमिकताएँ सहेज ली गईं।",
            "toast.passwordChanged": "पासवर्ड सफलतापूर्वक अपडेट हो गया।",
            "toast.accountDeleted": "खाता हटा दिया गया।",
            "toast.error": "कुछ गलत हो गया। कृपया पुनः प्रयास करें।",
            "toast.deleteConfirmError": "पुष्टि करने के लिए कृपया DELETE टाइप करें।",
        },
    };
    // ------------------------------------------------------------------
    // FIX (bug #3): safely write translated text into an element without
    // ever deleting existing child elements (e.g. decorative icon <span>s
    // inside .panel-title / .panel-subtitle). If the element has no
    // element children, this behaves exactly like `el.textContent = value`
    // did before. If it does have element children, only the element's
    // existing visible text node is rewritten — icons and other markup the
    // rest of the app relies on are left completely untouched.
    //
    // NOTE: we rewrite the text node that actually carries the visible
    // characters (the label between the icon and the "New Chat" link),
    // NOT the element's last child. Using el.lastChild was wrong for
    // .panel-center .panel-title, whose lastChild is the "New Chat" <a>
    // (or its trailing whitespace), so the translated label ("Ask UniRAG")
    // got appended AGAIN at the very end — producing a duplicate black
    // "Ask UniRAG" right after the "New Chat" button. Any such stray
    // duplicate text nodes are also cleared here so repeated opens stay
    // clean.
    // ------------------------------------------------------------------
    function setElementText(el, value) {
        var hasElementChild = false;
        var labelTextNode = null;

        for (var i = 0; i < el.childNodes.length; i++) {
            var child = el.childNodes[i];
            if (child.nodeType === 1) {
                hasElementChild = true;
                continue;
            }
            if (child.nodeType === 3 && /\S/.test(child.nodeValue || "")) {
                // A text node that actually carries visible characters.
                if (labelTextNode === null) {
                    labelTextNode = child;
                } else {
                    // Strip any extra/duplicate label text nodes so only
                    // one copy of the label remains in the element.
                    child.nodeValue = "";
                }
            }
        }

        if (!hasElementChild) {
            el.textContent = value;
            return;
        }

        if (labelTextNode) {
            labelTextNode.nodeValue = " " + value;
            return;
        }

        // No visible text node exists yet — insert the label right after
        // the first element child so it renders in the natural text
        // position rather than at the very end of the element.
        var firstElement = null;
        for (var j = 0; j < el.childNodes.length; j++) {
            if (el.childNodes[j].nodeType === 1) {
                firstElement = el.childNodes[j];
                break;
            }
        }
        var textNode = document.createTextNode(" " + value);
        if (firstElement && firstElement.nextSibling) {
            el.insertBefore(textNode, firstElement.nextSibling);
        } else {
            el.appendChild(textNode);
        }
    }

    // Selector map: [selector, attributeToSet, i18nKey]
    // Lets the language system translate the existing workspace UI
    // without requiring changes to index.html (out of scope).
    var WORKSPACE_I18N_SELECTORS = [
        [".brand-sub", "text", "workspace.brandSub"],
        ["#openMyProfile", "text", "workspace.myProfile"],
        ["#openSettings", "text", "workspace.settings"],
        ["#openHistory", "text", "workspace.history"],
        ["#openDataPrivacy", "text", "workspace.dataPrivacy"],
        ["#openAbout", "text", "workspace.about"],
        ["#openHelp", "text", "workspace.help"],
        [".logout-link", "text", "workspace.logout"],
        [".panel-left .panel-title", "text", "workspace.ingestion"],
        [".panel-left .panel-sub", "text", "workspace.ingestionSub"],
        ['[data-kind="pdf"] .upload-title', "text", "workspace.uploadPdf"],
        ['[data-kind="docx"] .upload-title', "text", "workspace.uploadDocx"],
        ['[data-kind="image"] .upload-title', "text", "workspace.uploadImages"],
        ['[data-kind="audio"] .upload-title', "text", "workspace.uploadAudio"],
        ['[data-kind="pdf"] .upload-hint', "text", "workspace.dragDrop"],
        ['[data-kind="docx"] .upload-hint', "text", "workspace.dragDrop"],
        ['[data-kind="image"] .upload-hint', "text", "workspace.imageFormats"],
        ['[data-kind="audio"] .upload-hint', "text", "workspace.audioFormats"],
        ["#doneBtnText", "text", "workspace.done"],
        [".panel-subtitle", "text", "workspace.indexStats"],
        [".status-list li:nth-child(1) span", "text", "workspace.pdfFiles"],
        [".status-list li:nth-child(2) span", "text", "workspace.documents"],
        [".status-list li:nth-child(3) span", "text", "workspace.images"],
        [".status-list li:nth-child(4) span", "text", "workspace.audioFiles"],
        ["#refreshBtn", "text", "workspace.refreshIndex"],
        [".panel-center .panel-title", "text", "workspace.askTitle"],
        ["#chatInput", "placeholder", "workspace.messagePlaceholder"],
        [".panel-right .panel-title", "text", "workspace.sources"],
        [".panel-right .panel-sub", "text", "workspace.sourcesSub"],
        ['.tab[data-tab="all"]', "text", "workspace.tabAll"],
        ['.tab[data-tab="document"]', "text", "workspace.tabDocuments"],
        ['.tab[data-tab="image"]', "text", "workspace.tabImages"],
        ['.tab[data-tab="audio"]', "text", "workspace.tabAudio"],
        ['.tab[data-tab="pdf"]', "text", "workspace.tabPdf"],
        [".results-empty", "text", "workspace.noSource"],
    ];

    var currentLanguage = DEFAULT_LANGUAGE;

    function dict() {
        return I18N[currentLanguage] || I18N[DEFAULT_LANGUAGE];
    }

    function translateKey(key, fallback) {
        return dict()[key] || fallback || key;
    }

    // Translate all [data-i18n] elements under root, plus the workspace
    // selector map (whole document) so the real workspace UI changes.
    function applyLanguage(lang, root) {
        currentLanguage = I18N[lang] ? lang : DEFAULT_LANGUAGE;
        var scope = root || document;

        var elements = scope.querySelectorAll("[data-i18n]");
        elements.forEach(function (el) {
            var key = el.getAttribute("data-i18n");
            if (dict()[key]) {
                setElementText(el, dict()[key]);
            }
        });

        WORKSPACE_I18N_SELECTORS.forEach(function (entry) {
            var selector = entry[0];
            var attr = entry[1];
            var key = entry[2];
            var value = dict()[key];
            if (!value) return;

            var els = document.querySelectorAll(selector);
            els.forEach(function (el) {
                if (attr === "text") {
                    setElementText(el, value);
                } else {
                    el.setAttribute(attr, value);
                }
            });
        });
    }

    // ------------------------------------------------------------------
    // Accent color (restyles the real workspace UI via CSS variables)
    // ------------------------------------------------------------------
    var ACCENT_VARS = {
        blue: {
            "--violet": "#6d5bd0",
            "--violet-dark": "#5b48c2",
            "--violet-soft": "#f2effd",
            "--settings-primary": "#10a37f",
            "--settings-primary-hover": "#0e8a6c",
        },
        purple: {
            "--violet": "#8b5cf6",
            "--violet-dark": "#7c3aed",
            "--violet-soft": "#f5f3ff",
            "--settings-primary": "#8b5cf6",
            "--settings-primary-hover": "#7c3aed",
        },
        green: {
            "--violet": "#10b981",
            "--violet-dark": "#059669",
            "--violet-soft": "#ecfdf5",
            "--settings-primary": "#10b981",
            "--settings-primary-hover": "#059669",
        },
        orange: {
            "--violet": "#f0973d",
            "--violet-dark": "#d9822a",
            "--violet-soft": "#fef1e3",
            "--settings-primary": "#f0973d",
            "--settings-primary-hover": "#d9822a",
        },
    };

    function applyAccent(color) {
        var vars = ACCENT_VARS[color] || ACCENT_VARS[DEFAULT_ACCENT];
        var rootEl = document.documentElement;
        Object.keys(vars).forEach(function (prop) {
            rootEl.style.setProperty(prop, vars[prop]);
        });
        storageSet(STORAGE_KEYS.accent, color);
    }

    // ------------------------------------------------------------------
    // Theme bootstrap — apply the saved theme on page load so dark mode
    // works immediately, independent of whether Settings is ever opened.
    // ------------------------------------------------------------------
    var darkMedia = window.matchMedia("(prefers-color-scheme: dark)");

    function applyTheme(theme) {
        var shouldBeDark =
            theme === "dark" || (theme === "system" && darkMedia.matches);
        document.documentElement.classList.toggle("dark-theme", shouldBeDark);
    }

    function saveTheme(theme) {
        storageSet(STORAGE_KEYS.theme, theme);
    }

    function bootstrapTheme() {
        applyTheme(storageGet(STORAGE_KEYS.theme, DEFAULT_THEME));
        if (darkMedia.addEventListener) {
            darkMedia.addEventListener("change", function () {
                var current = storageGet(STORAGE_KEYS.theme, DEFAULT_THEME);
                if (current === "system") applyTheme("system");
            }, { once: false });
        }
    }
    bootstrapTheme();

    // ------------------------------------------------------------------
    // Nested dialog controller (scoped to the fragment; no global ESC
    // stack collision with ProfilePopup).
    // ------------------------------------------------------------------
    function createDialog(overlayEl, options) {
        if (!overlayEl) return null;
        options = options || {};

        var lastFocused = null;
        var closeTimer = null;

        function getFocusables() {
            return Array.prototype.slice
                .call(
                    overlayEl.querySelectorAll(
                        'a[href], button:not([disabled]), input:not([disabled]), ' +
                            'select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
                    )
                )
                .filter(function (el) {
                    return el.offsetParent !== null;
                });
        }

        function onKeydown(event) {
            if (event.key !== "Tab") return;
            var focusables = getFocusables();
            if (!focusables.length) return;
            var first = focusables[0];
            var last = focusables[focusables.length - 1];
            if (event.shiftKey && document.activeElement === first) {
                event.preventDefault();
                last.focus();
            } else if (!event.shiftKey && document.activeElement === last) {
                event.preventDefault();
                first.focus();
            }
        }

        function finishClose() {
            if (overlayEl.dataset.open !== "true") return;
            overlayEl.dataset.open = "false";
            overlayEl.classList.remove("closing");
            overlayEl.setAttribute("aria-hidden", "true");
            if (lastFocused && typeof lastFocused.focus === "function") {
                lastFocused.focus();
            }
            if (typeof options.onClose === "function") {
                try {
                    options.onClose();
                } catch (err) {
                    console.error("[settings] onClose failed:", err);
                }
            }
        }

        var dialog = {
            overlay: overlayEl,
            open: function () {
                lastFocused = document.activeElement;
                overlayEl.dataset.open = "true";
                overlayEl.classList.remove("closing");
                overlayEl.setAttribute("aria-hidden", "false");
                overlayEl.addEventListener("keydown", onKeydown);

                var focusTarget = options.focusOnOpen
                    ? overlayEl.querySelector(options.focusOnOpen)
                    : getFocusables()[0];
                if (focusTarget) focusTarget.focus();

                if (typeof options.onOpen === "function") {
                    try {
                        options.onOpen();
                    } catch (err) {
                        console.error("[settings] onOpen failed:", err);
                    }
                }
            },
            close: function () {
                overlayEl.classList.add("closing");
                overlayEl.removeEventListener("keydown", onKeydown);
                clearTimeout(closeTimer);

                var prefersReduced =
                    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
                if (prefersReduced) {
                    finishClose();
                } else {
                    overlayEl.addEventListener("transitionend", finishClose, { once: true });
                    closeTimer = setTimeout(finishClose, 300);
                }
            },
            destroy: function () {
                overlayEl.removeEventListener("keydown", onKeydown);
                clearTimeout(closeTimer);
            },
        };

        overlayEl.addEventListener("click", function (event) {
            if (event.target === overlayEl) dialog.close();
        });

        return dialog;
    }

    // ------------------------------------------------------------------
    // Module
    // ------------------------------------------------------------------
    window.UniRAGPopupPages.settings = {
        init: function (content) {
            if (!content) return;
            var root = content;

            // Clean up any previously-initialised instance on this node.
            if (content.__settingsDestroy) {
                content.__settingsDestroy();
            }

            var listeners = [];
            var timers = [];
            var dialogs = [];
            var keyListener = null;
            var detachedDialogs = [];

            function on(node, event, fn, opts) {
                if (!node) return;
                node.addEventListener(event, fn, opts);
                listeners.push({ node: node, event: event, fn: fn, opts: opts });
            }

            // ------------------------------------------------------------
            // Element lookups (all scoped to the fragment root)
            // ------------------------------------------------------------
            var themeLight = root.querySelector("#themeLight");
            var themeDark = root.querySelector("#themeDark");
            var themeSystem = root.querySelector("#themeSystem");
            var accentButtons = root.querySelectorAll(".accent");
            var languageSelect = root.querySelector("#languageSelect");

            var passwordDialogEl = root.querySelector("#passwordDialogOverlay");
            var changePasswordBtn = root.querySelector("#changePasswordBtn");
            var passwordForm = root.querySelector("#passwordForm");
            var currentPasswordInput = root.querySelector("#currentPassword");
            var newPasswordInput = root.querySelector("#newPassword");
            var confirmPasswordInput = root.querySelector("#confirmPassword");
            var currentPasswordError = root.querySelector("#currentPasswordError");
            var confirmPasswordError = root.querySelector("#confirmPasswordError");
            var passwordFormError = root.querySelector("#passwordFormError");
            var strengthMeter = root.querySelector("#strengthMeter");
            var strengthLabel = root.querySelector("#strengthLabel");

            var confirmDialogEl = root.querySelector("#confirmDialogOverlay");
            var confirmTitleEl = root.querySelector("#confirmDialogTitle");
            var confirmMessageEl = root.querySelector("#confirmDialogMessage");

            var deleteAccountDialogEl = root.querySelector("#deleteAccountOverlay");
            var deleteAccountBtn = root.querySelector("#deleteAccountBtn");
            var deleteAccountInput = root.querySelector("#deleteAccountConfirmInput");
            var confirmDeleteAccountBtn = root.querySelector("#confirmDeleteAccountBtn");
            var deleteAccountError = root.querySelector("#deleteAccountError");

            var logoutSettingsBtn = root.querySelector("#logoutSettingsBtn");
            var saveSettingsBtn = root.querySelector("#saveSettings");
            var cancelSettingsBtn = root.querySelector("#cancelSettings");

            // ------------------------------------------------------------
            // Move the nested dialogs to document.body so their fixed
            // positioning is relative to the viewport, not clipped by the
            // popup modal's transform / overflow.
            //
            // NOTE: `root` here is the `content` argument the shared
            // ProfilePopup passes into init() — which is #profileContent
            // (the OUTER popup wrapper), not #settingsContent itself.
            // Since the dialogs' real parentNode is #settingsContent (one
            // level deeper), `el.parentNode === root` was never true, so
            // this move never ran. The dialogs stayed nested inside
            // #profileModal, which has `transform: scale(...)` applied —
            // and a `transform` on an ancestor creates a new containing
            // block for `position: fixed` descendants, so the "fixed"
            // dialog rendered relative to that ~720px-wide, scrollable
            // ancestor instead of the viewport, producing the large,
            // scrollable full-page look instead of a small centered modal.
            //
            // Checking "not already a child of document.body" instead
            // works correctly regardless of exactly which wrapper element
            // the popup controller passes in.
            // ------------------------------------------------------------
            [passwordDialogEl, confirmDialogEl, deleteAccountDialogEl].forEach(function (el) {
                if (el && el.parentNode !== document.body) {
                    document.body.appendChild(el);
                    detachedDialogs.push(el);
                }
            });

            // ------------------------------------------------------------
            // Theme (radios reflect + control the persisted theme)
            // ------------------------------------------------------------
            function setThemeRadios(theme) {
                if (themeLight) themeLight.checked = theme === "light";
                if (themeDark) themeDark.checked = theme === "dark";
                if (themeSystem) themeSystem.checked = theme === "system";
            }

            function loadTheme() {
                var saved = storageGet(STORAGE_KEYS.theme, DEFAULT_THEME);
                applyTheme(saved);
                setThemeRadios(saved);
                return saved;
            }

            [themeLight, themeDark, themeSystem].forEach(function (input) {
                if (!input) return;
                on(input, "change", function () {
                    if (!this.checked) return;
                    applyTheme(this.value);
                    saveTheme(this.value);
                });
            });

            // ------------------------------------------------------------
            // Accent color
            // ------------------------------------------------------------
            function setAccentSwatches(color) {
                accentButtons.forEach(function (btn) {
                    btn.classList.toggle("active", btn.dataset.accent === color);
                });
            }

            accentButtons.forEach(function (btn) {
                on(btn, "click", function () {
                    applyAccent(this.dataset.accent);
                    setAccentSwatches(this.dataset.accent);
                });
            });

            function loadAccent() {
                var saved = storageGet(STORAGE_KEYS.accent, DEFAULT_ACCENT);
                applyAccent(saved);
                setAccentSwatches(saved);
                return saved;
            }

            // ------------------------------------------------------------
            // Language
            // ------------------------------------------------------------
            function loadLanguage() {
                var saved = storageGet(STORAGE_KEYS.language, DEFAULT_LANGUAGE);
                if (languageSelect) languageSelect.value = saved;
                applyLanguage(saved, document);
                return saved;
            }

            if (languageSelect) {
                on(languageSelect, "change", function () {
                    var lang = this.value;
                    storageSet(STORAGE_KEYS.language, lang);
                    applyLanguage(lang, document);
                });
            }

            // ------------------------------------------------------------
            // Password change
            // ------------------------------------------------------------
            function showFieldError(input, errorEl, message) {
                if (input) input.classList.add("field-invalid");
                if (errorEl) {
                    errorEl.textContent = message;
                    errorEl.hidden = false;
                }
            }

            function clearFieldError(input, errorEl) {
                if (input) input.classList.remove("field-invalid");
                if (errorEl) {
                    errorEl.textContent = "";
                    errorEl.hidden = true;
                }
            }

            function resetPasswordForm() {
                if (passwordForm) passwordForm.reset();
                clearFieldError(currentPasswordInput, currentPasswordError);
                clearFieldError(confirmPasswordInput, confirmPasswordError);
                if (passwordFormError) passwordFormError.hidden = true;
                if (strengthMeter) strengthMeter.dataset.strength = "0";
                if (strengthLabel) {
                    strengthLabel.textContent = translateKey("settings.strengthEmpty");
                    strengthLabel.className = "strength-label";
                }
                (passwordDialogEl ? passwordDialogEl.querySelectorAll(".toggle-visibility-btn") : []).forEach(function (btn) {
                    var target = PASSWORD_INPUTS_BY_ID[btn.dataset.target];
                    if (target) target.type = "password";
                    btn.textContent = "👁";
                    btn.classList.remove("revealed");
                });
            }

            var passwordDialog = createDialog(passwordDialogEl, {
                focusOnOpen: "#currentPassword",
                onClose: resetPasswordForm,
            });
            if (passwordDialog) dialogs.push(passwordDialog);

            if (changePasswordBtn && passwordDialog) {
                on(changePasswordBtn, "click", function () {
                    passwordDialog.open();
                });
            }
           on(passwordDialogEl && passwordDialogEl.querySelector("#closePasswordDialogBtn"), "click", function () {
                if (passwordDialog) passwordDialog.close();
            });
            on(passwordDialogEl && passwordDialogEl.querySelector("#cancelPasswordDialog"), "click", function () {
                if (passwordDialog) passwordDialog.close();
            });

            // Show/hide password toggles — map data-target -> the already
            // pre-captured input reference instead of re-querying by id,
            // since the dialog now lives under document.body (not under
            // `root`) and root.querySelector would silently miss it.
            var PASSWORD_INPUTS_BY_ID = {
                currentPassword: currentPasswordInput,
                newPassword: newPasswordInput,
                confirmPassword: confirmPasswordInput,
            };

            (passwordDialogEl ? passwordDialogEl.querySelectorAll(".toggle-visibility-btn") : []).forEach(function (btn) {
                on(btn, "click", function () {
                    var target = PASSWORD_INPUTS_BY_ID[this.dataset.target];
                    if (!target) return;
                    var showing = target.type === "text";
                    target.type = showing ? "password" : "text";
                    this.textContent = showing ? "👁" : "🙈";
                    this.classList.toggle("revealed", !showing);
                });
            });

            function scorePasswordStrength(password) {
                if (!password) return 0;
                var score = 0;
                if (password.length >= 8) score++;
                if (password.length >= 12) score++;
                if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score++;
                if (/\d/.test(password) && /[^A-Za-z0-9]/.test(password)) score++;
                return Math.min(score, 4);
            }

            var STRENGTH_KEYS = [
                "settings.strengthEmpty",
                "settings.strengthWeak",
                "settings.strengthFair",
                "settings.strengthGood",
                "settings.strengthStrong",
            ];

            if (newPasswordInput) {
                on(newPasswordInput, "input", function () {
                    var score = scorePasswordStrength(this.value);
                    if (strengthMeter) strengthMeter.dataset.strength = String(score);
                    if (strengthLabel) {
                        strengthLabel.textContent = translateKey(STRENGTH_KEYS[score]);
                        strengthLabel.className =
                            "strength-label" +
                            (score === 1 ? " strength-weak" : "") +
                            (score === 2 ? " strength-fair" : "") +
                            (score === 3 ? " strength-good" : "") +
                            (score === 4 ? " strength-strong" : "");
                    }
                });
            }

            if (passwordForm) {
                on(passwordForm, "submit", function (event) {
                    event.preventDefault();

                    var valid = true;
                    clearFieldError(currentPasswordInput, currentPasswordError);
                    clearFieldError(confirmPasswordInput, confirmPasswordError);
                    if (passwordFormError) passwordFormError.hidden = true;

                    if (!currentPasswordInput.value.trim()) {
                        showFieldError(
                            currentPasswordInput,
                            currentPasswordError,
                            "Enter your current password."
                        );
                        valid = false;
                    }

                    if (newPasswordInput.value.length < 8) {
                        if (strengthLabel) {
                            strengthLabel.textContent = "Password must be at least 8 characters.";
                            strengthLabel.className = "strength-label strength-weak";
                        }
                        valid = false;
                    }

                    if (confirmPasswordInput.value !== newPasswordInput.value) {
                        showFieldError(
                            confirmPasswordInput,
                            confirmPasswordError,
                            "Passwords do not match."
                        );
                        valid = false;
                    }

                    if (!valid) return;

                    var submitBtn = root.querySelector("#updatePasswordBtn");
                    if (submitBtn) {
                        submitBtn.disabled = true;
                        submitBtn.textContent = "…";
                    }

                    postForm("/workspace/api/profile/password/", {
                        current_password: currentPasswordInput.value,
                        new_password: newPasswordInput.value,
                        confirm_password: confirmPasswordInput.value,
                    })
                        .then(function (data) {
                            if (data.success) {
                                showToast(translateKey("toast.passwordChanged"), "success");
                                if (passwordDialog) passwordDialog.close();
                            } else {
                                var message =
                                    data.error || translateKey("toast.error");
                                if (passwordFormError) {
                                    passwordFormError.textContent = message;
                                    passwordFormError.hidden = false;
                                }
                            }
                        })
                        .catch(function (err) {
                            console.error("[settings] Password change error:", err);
                            if (passwordFormError) {
                                passwordFormError.textContent = translateKey("toast.error");
                                passwordFormError.hidden = false;
                            }
                        })
                        .finally(function () {
                            if (submitBtn) {
                                submitBtn.disabled = false;
                                submitBtn.textContent = translateKey("settings.updatePassword");
                            }
                        });
                });
            }

            // ------------------------------------------------------------
            // Generic confirm dialog (Logout)
            // ------------------------------------------------------------
            var confirmDialog = createDialog(confirmDialogEl, {
                focusOnOpen: "#cancelConfirmDialog",
            });
            if (confirmDialog) dialogs.push(confirmDialog);

            on(root.querySelector("#closeConfirmDialogBtn"), "click", function () {
                if (confirmDialog) confirmDialog.close();
            });
            on(root.querySelector("#cancelConfirmDialog"), "click", function () {
                if (confirmDialog) confirmDialog.close();
            });

            function askConfirmation(config) {
                if (!confirmDialog || !confirmTitleEl || !confirmMessageEl) return;

                var actionBtn = root.querySelector("#confirmDialogActionBtn");
                if (!actionBtn) return;

                confirmTitleEl.textContent = translateKey(config.titleKey, config.title);
                confirmMessageEl.textContent = translateKey(config.messageKey, config.message);
                actionBtn.textContent = translateKey(config.confirmLabelKey, config.confirmLabel);
                actionBtn.classList.toggle("danger-btn", Boolean(config.danger));

                // Replace the button to guarantee only the latest handler is bound.
                var freshBtn = actionBtn.cloneNode(true);
                actionBtn.parentNode.replaceChild(freshBtn, actionBtn);
                freshBtn.addEventListener("click", function () {
                    try {
                        if (typeof config.onConfirm === "function") config.onConfirm();
                    } finally {
                        confirmDialog.close();
                    }
                });

                confirmDialog.open();
            }

            // Logout — real Django logout URL from the topbar dropdown.
            if (logoutSettingsBtn) {
                on(logoutSettingsBtn, "click", function () {
                    askConfirmation({
                        titleKey: "confirm.logout.title",
                        title: "Log out of UniRAG?",
                        messageKey: "confirm.logout.message",
                        message: "You'll need to sign in again to access your workspace.",
                        confirmLabelKey: "confirm.logout.btn",
                        confirmLabel: "Log Out",
                        danger: true,
                        onConfirm: function () {
                            var logoutLink = document.querySelector(".logout-link");
                            var href = logoutLink
                                ? logoutLink.getAttribute("href")
                                : "/logout/";
                            window.location.href = href;
                        },
                    });
                });
            }

            // ------------------------------------------------------------
            // Save / Cancel
            // ------------------------------------------------------------
            if (cancelSettingsBtn) {
                on(cancelSettingsBtn, "click", function () {
                    if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                        window.ProfilePopup.close();
                    }
                });
            }

            if (saveSettingsBtn) {
                on(saveSettingsBtn, "click", function () {
                    // Preferences are applied + persisted live (theme, accent,
                    // language). Also persist to the backend session so the
                    // saved settings survive across devices/logins.
                    var theme = storageGet(STORAGE_KEYS.theme, DEFAULT_THEME);
                    var accent = storageGet(STORAGE_KEYS.accent, DEFAULT_ACCENT);

                    postForm("/workspace/api/settings/save/", {
                        theme: theme,
                        font_size: "medium",
                        accent_color: accent,
                    })
                        .then(function (data) {
                            if (!data.success && data.error) {
                                console.warn("[settings] Backend save warning:", data.error);
                            }
                            showToast(translateKey("toast.preferencesSaved"), "success");
                        })
                        .catch(function (err) {
                            console.warn("[settings] Backend save failed (prefs kept locally):", err);
                            showToast(translateKey("toast.preferencesSaved"), "success");
                        });

                    if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                        window.ProfilePopup.close();
                    }
                });
            }

            // ------------------------------------------------------------
            // Delete Account — requires typing DELETE
            // ------------------------------------------------------------
            var deleteAccountDialog = createDialog(deleteAccountDialogEl, {
                focusOnOpen: "#deleteAccountConfirmInput",
                onClose: function () {
                    if (deleteAccountInput) {
                        deleteAccountInput.value = "";
                        deleteAccountInput.classList.remove("confirm-match");
                    }
                    if (confirmDeleteAccountBtn) confirmDeleteAccountBtn.disabled = true;
                    if (deleteAccountError) deleteAccountError.hidden = true;
                },
            });
            if (deleteAccountDialog) dialogs.push(deleteAccountDialog);

            on(deleteAccountBtn, "click", function () {
                if (deleteAccountDialog) deleteAccountDialog.open();
            });
            on(deleteAccountDialogEl && deleteAccountDialogEl.querySelector("#closeDeleteAccountBtn"), "click", function () {
                if (deleteAccountDialog) deleteAccountDialog.close();
            });
            on(deleteAccountDialogEl && deleteAccountDialogEl.querySelector("#cancelDeleteAccount"), "click", function () {
                if (deleteAccountDialog) deleteAccountDialog.close();
            });

            if (deleteAccountInput && confirmDeleteAccountBtn) {
                on(deleteAccountInput, "input", function () {
                    var matches = this.value.trim() === "DELETE";
                    this.classList.toggle("confirm-match", matches);
                    confirmDeleteAccountBtn.disabled = !matches;
                    if (deleteAccountError) deleteAccountError.hidden = true;
                });

                on(confirmDeleteAccountBtn, "click", function () {
                    if (this.disabled) return;
                    if (!deleteAccountInput.value.trim() || deleteAccountInput.value.trim() !== "DELETE") {
                        if (deleteAccountError) {
                            deleteAccountError.textContent = translateKey("toast.deleteConfirmError");
                            deleteAccountError.hidden = false;
                        }
                        return;
                    }

                    var btn = this;
                    btn.disabled = true;

                    postForm("/workspace/api/profile/delete/", {})
                        .then(function (data) {
                            if (data.success) {
                                showToast(translateKey("toast.accountDeleted"), "success");
                                // Backend logs the user out; redirect to login.
                                setTimeout(function () {
                                    window.location.href = "/";
                                }, 500);
                            } else {
                                btn.disabled = false;
                                if (deleteAccountError) {
                                    deleteAccountError.textContent =
                                        data.error || translateKey("toast.error");
                                    deleteAccountError.hidden = false;
                                }
                            }
                        })
                        .catch(function (err) {
                            console.error("[settings] Delete account error:", err);
                            btn.disabled = false;
                            if (deleteAccountError) {
                                deleteAccountError.textContent = translateKey("toast.error");
                                deleteAccountError.hidden = false;
                            }
                        });
                });
            }

            // ------------------------------------------------------------
            // ESC closes the top-most nested dialog, then the popup itself.
            // ------------------------------------------------------------
            keyListener = function (event) {
                if (event.key !== "Escape") return;

                var openDialogs = dialogs.filter(function (d) {
                    return d.overlay.dataset.open === "true";
                });

                if (openDialogs.length) {
                    var top = openDialogs[openDialogs.length - 1];
                    top.close();
                    return;
                }

                // No nested dialog open: close the shared popup.
                if (document.activeElement && root.contains(document.activeElement)) {
                    if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                        window.ProfilePopup.close();
                    }
                }
            };
            document.addEventListener("keydown", keyListener);

            // ------------------------------------------------------------
            // Init load
            // ------------------------------------------------------------
            loadTheme();
            loadAccent();
            loadLanguage();

            // ------------------------------------------------------------
            // destroy(): remove everything so re-opening never duplicates
            // listeners or leaves stale state.
            // ------------------------------------------------------------
            var cleanup = function () {
                listeners.forEach(function (l) {
                    l.node.removeEventListener(l.event, l.fn, l.opts);
                });
                listeners.length = 0;

                timers.forEach(clearTimeout);
                timers.length = 0;

                if (keyListener) {
                    document.removeEventListener("keydown", keyListener);
                }

                dialogs.forEach(function (d) {
                    if (typeof d.destroy === "function") d.destroy();
                });
                dialogs.length = 0;

                // Move detached dialogs back under the root so the fragment
                // is fully re-usable and no orphan body nodes remain.
                detachedDialogs.forEach(function (el) {
                    if (el && el.parentNode === document.body) {
                        root.appendChild(el);
                    }
                });
                detachedDialogs.length = 0;

                // A stray toast from an in-flight action shouldn't outlive
                // the popup that triggered it.
                removeToast();

                content.__settingsDestroy = null;

                var idx = activeCleanups.indexOf(cleanup);
                if (idx !== -1) activeCleanups.splice(idx, 1);
            };

            content.__settingsDestroy = cleanup;
            activeCleanups.push(cleanup);

            return cleanup;
        },

        // ProfilePopup's shared close path calls destroy() and, depending
        // on its version, may or may not pass the content node back in.
        // Support both: prefer the node-specific cleanup when given one,
        // otherwise fall back to running every cleanup we've registered
        // (safe — each cleanup is idempotent and removes itself from
        // activeCleanups as it runs).
        destroy: function (content) {
            if (content && content.__settingsDestroy) {
                content.__settingsDestroy();
                return;
            }

            var cleanups = activeCleanups.slice();
            cleanups.forEach(function (fn) {
                try {
                    fn();
                } catch (err) {
                    console.error("[settings] cleanup error:", err);
                }
            });
            activeCleanups.length = 0;
        },
    };
})();