"use strict";
const csrftoken = document.querySelector('meta[name="csrf-token"]')?.content || "";
const state = {
    currentTab: "all",
    currentChatId: null,
    sources: [],
    isProcessing: false,
    isExtracting: false,
    stats: {
        pdfs: Number(document.getElementById("statPDF").textContent),
        documents: Number(document.getElementById("statDocuments").textContent),
        images: Number(document.getElementById("statImages").textContent),
        audios: Number(document.getElementById("statAudio").textContent),
    }
};
const uploadFeed = document.getElementById("uploadFeed");
const chatLog = document.getElementById("chatLog");

// Read the user's first name from a meta tag injected by the template.
const userFirstName = document.querySelector('meta[name="user-first-name"]')?.content || "";

const welcomeGreetings = [
    `Welcome back, ${userFirstName}`,
    `Good to see you, ${userFirstName}`,
    "Let’s learn something new",
    `Ready when you are, ${userFirstName}`,
    "What’s on your mind?",
    "Let’s explore something new",
    "What shall we discover today?",
    `Ready to dive in, ${userFirstName}?`,
    "Let’s make today insightful"
];

applyAvatarColors();
const sourcesBody = document.getElementById("sourcesBody");
const refreshBtn = document.getElementById("refreshBtn");
const logoutBtn = document.getElementById("logoutBtn");
const doneBtn = document.getElementById("doneBtn");
const doneBtnText = document.getElementById("doneBtnText");
const doneSpinner = document.getElementById("doneSpinner");
const uploadRows =
    document.querySelectorAll(".upload-row");

function applyAvatarColors() {
    document.querySelectorAll("[data-avatar-color]").forEach((element) => {
        const color = element.getAttribute("data-avatar-color");
        if (color) {
            element.style.backgroundColor = color;
        }
    });
}

function updateStatistics() {
    document.getElementById("statPDF").textContent =
        state.stats.pdfs;
    document.getElementById("statDocuments").textContent =
        state.stats.documents;
    document.getElementById("statImages").textContent =
        state.stats.images;
    document.getElementById("statAudio").textContent =
        state.stats.audios;
}

function addFeedItem(name, type, storedAs, status = "uploaded") {
    if (type === "system-error") {
        const existingMessage = uploadFeed.querySelector(
            '.feed-item[data-type="system-error"]'
        );

        if (existingMessage) {
            return;
        }
    }

    if (status === "info") {
        const existingInfo = uploadFeed.querySelector('.feed-item[data-status="info"]');
        if (existingInfo) {
            const textEl = existingInfo.querySelector(".feed-text");
            if (textEl) textEl.textContent = name;
            return;
        }
    }

    const item = document.createElement("div");
    item.className = status === "error" || status === "no_text"
        ? "feed-item error"
        : "feed-item ok"; item.dataset.type = type;
    item.dataset.stored = storedAs;
    item.dataset.status = status;

    item.innerHTML = `
    <span class="feed-text">${name}</span>
    <span class="feed-status">${status === "no_text" ? "no text" : status}</span>
    <img src="/static/images/cross.png"
         class="feed-delete"
         alt="Delete"
         title="Remove">
`;

    const deleteBtn = item.querySelector(".feed-delete");
    attachDeleteEvent(deleteBtn);
    uploadFeed.prepend(item);
    while (uploadFeed.children.length > 8) {
        uploadFeed.removeChild(
            uploadFeed.lastElementChild
        );
    }
}

function updateFeedItemStatus(storedAs, newStatus) {
    const items = uploadFeed.querySelectorAll(".feed-item");
    for (const item of items) {
        if (item.dataset.stored === storedAs) {
            item.dataset.status = newStatus;
            const statusEl = item.querySelector(".feed-status");
            if (statusEl) {
                statusEl.textContent = newStatus;
            }
            break;
        }
    }
}

function updateAllFeedItemsStatus(newStatus) {
    const items = uploadFeed.querySelectorAll(".feed-item");
    for (const item of items) {
        item.dataset.status = newStatus;
        const statusEl = item.querySelector(".feed-status");
        if (statusEl) {
            statusEl.textContent = newStatus;
        }
    }
}

function attachDeleteEvent(deleteBtn) {
    deleteBtn.addEventListener("click", async function (e) {
        e.stopPropagation();

        const feedItem = this.closest(".feed-item");

        if (!feedItem) return;

        const storedName = feedItem.dataset.stored;
        const type = feedItem.dataset.type;

        if (!storedName) {
            feedItem.remove();
            decrementStat(type);
            updateStatistics();
            return;
        }

        try {
            const formData = new FormData();
            formData.append("stored_name", storedName);
            if (state.currentChatId) {
                formData.append("chat_id", String(state.currentChatId));
            }

            const response = await fetch("/workspace/remove/", {
                method: "POST",
                body: formData,
                headers: {
                    "X-CSRFToken": csrftoken
                }
            });

            const data = await response.json();

            if (data.success) {
                decrementStat(type);
                updateStatistics();
                feedItem.remove();
            } else {
                console.error("Delete failed:", data.error);
                decrementStat(type);
                updateStatistics();
                feedItem.remove();
            }
        } catch (error) {
            console.error("Delete error:", error);
            decrementStat(type);
            updateStatistics();
            feedItem.remove();
        }
    });
}

function decrementStat(type) {
    switch (type) {
        case "pdf":
            if (state.stats.pdfs > 0) state.stats.pdfs--;
            break;
        case "docx":
            if (state.stats.documents > 0) state.stats.documents--;
            break;
        case "image":
            if (state.stats.images > 0) state.stats.images--;
            break;
        case "audio":
            if (state.stats.audios > 0) state.stats.audios--;
            break;
    }
}

// Replace the upload feed with the active chat's documents (used when a chat is
// reopened from History). The feed and statistics reflect ONLY the active chat.
function renderDocumentsForChat(documents) {
    uploadFeed.innerHTML = "";
    state.stats = { pdfs: 0, documents: 0, images: 0, audios: 0 };

    (documents || []).forEach(function (d) {
        const type = String(d.type || "").toLowerCase();
        addFeedItem(
            d.name || d.stored_as || "File",
            type,
            d.stored_as,
            d.status || "extracted"
        );
        if (type === "pdf") state.stats.pdfs++;
        else if (type === "docx") state.stats.documents++;
        else if (type === "image") state.stats.images++;
        else if (type === "audio") state.stats.audios++;
    });

    updateStatistics();
}

// Clear the upload feed and stats for a brand-new chat (no documents yet).
function resetDocumentsForNewChat() {
    uploadFeed.innerHTML = "";
    state.stats = { pdfs: 0, documents: 0, images: 0, audios: 0 };
    updateStatistics();
}

document.querySelectorAll(".feed-delete").forEach(btn => {
    attachDeleteEvent(btn);
});

function removeInfoFeedItems() {
    const infoItems = uploadFeed.querySelectorAll('.feed-item[data-status="info"]');
    infoItems.forEach(item => item.remove());
}

async function processUpload(file, type) {
    removeInfoFeedItems();

    const formData = new FormData();
    formData.append("file", file);
    formData.append("type", type);
    if (state.currentChatId) {
        formData.append("chat_id", String(state.currentChatId));
    }

    try {
        const response = await fetch("/workspace/upload/", {
            method: "POST",
            body: formData,
            headers: {
                "X-CSRFToken": csrftoken
            }
        });
        const data = await response.json();
        if (data.success) {
            if (data.chat_id) {
                state.currentChatId = Number(data.chat_id);
            }
            switch (type) {
                case "pdf":
                    state.stats.pdfs++;
                    break;
                case "docx":
                    state.stats.documents++;
                    break;
                case "image":
                    state.stats.images++;
                    break;
                case "audio":
                    state.stats.audios++;
                    break;
            }
            updateStatistics();
            addFeedItem(file.name, type, data.stored_as, "uploaded");
            console.log(data);
        } else {
            addFeedItem(data.error, "error", "", "error");
        }
    } catch (error) {
        console.log(error);
    }
}

doneBtn.addEventListener("click", async function () {
    if (state.isExtracting) return;

    if (doneBtn.disabled) return;

    doneBtn.disabled = true;
    doneBtnText.textContent = "Processing...";
    doneSpinner.classList.remove("hidden");
    state.isExtracting = true;

    try {
        const formData = new FormData();
        if (state.currentChatId) {
            formData.append("chat_id", String(state.currentChatId));
        }

        const response = await fetch("/workspace/done/", {
            method: "POST",
            body: formData,
            headers: {
                "X-CSRFToken": csrftoken
            }
        });

        const data = await response.json();

        if (data.no_new_files) {
            addFeedItem("No new files to extract.", "ok", "", "info");
            doneBtn.disabled = false;
            doneBtnText.textContent = "Done";
            doneSpinner.classList.add("hidden");
            state.isExtracting = false;
            return;
        }

        doneBtn.disabled = true;
        doneBtnText.textContent = "Extracting...";
        doneSpinner.classList.remove("hidden");

        const items = uploadFeed.querySelectorAll(".feed-item");

        for (const item of items) {
            if (item.dataset.status === "uploaded") {
                item.dataset.status = "extracting";
            }
        }

        if (data.success && data.results) {
            for (const result of data.results) {
                if (result.status === "completed") {
                    const items = uploadFeed.querySelectorAll(".feed-item");
                    for (const item of items) {
                        const textEl = item.querySelector(".feed-text");
                        if (textEl && textEl.textContent.trim() === result.filename) {
                            item.classList.add("extracted");
                            break;
                        }
                    }
                } else if (result.status === "error") {
                    const items = uploadFeed.querySelectorAll(".feed-item");
                    for (const item of items) {
                        const textEl = item.querySelector(".feed-text");
                        if (textEl && textEl.textContent.trim() === result.filename) {
                            item.dataset.status = "error";

                            const statusEl = item.querySelector(".feed-status");
                            if (statusEl) {
                                statusEl.textContent = "error";
                            }

                            item.classList.remove("ok");
                            item.classList.add("error");

                            break;
                        }
                    }
                } else if (result.status === "no_text") {
                    const items = uploadFeed.querySelectorAll(".feed-item");
                    for (const item of items) {
                        const textEl = item.querySelector(".feed-text");
                        if (textEl && textEl.textContent.trim() === result.filename) {
                            item.dataset.status = "no_text";
                            const statusEl = item.querySelector(".feed-status");
                            if (statusEl) statusEl.textContent = "no text";
                            item.classList.remove("ok");
                            item.classList.add("error");
                            item.title = result.error || "No extractable text; file was not indexed.";
                            break;
                        }
                    }
                }
            }

            doneBtn.disabled = false;
            doneBtnText.textContent = "Done";
            doneSpinner.classList.add("hidden");
            state.isExtracting = false;
        } else {
            doneBtn.disabled = false;
            doneBtnText.textContent = "Done";
            doneSpinner.classList.add("hidden");
            state.isExtracting = false;
            if (data.error) {
                addFeedItem(data.error, "error", "", "error");
            }
        }
    } catch (error) {
        console.error("Done error:", error);

        const existingError = uploadFeed.querySelector(
            '.feed-item[data-status="error"]'
        );

        if (!existingError) {
            addFeedItem(
                "Extraction failed. Please try again.",
                "system-error",
                "",
                "error"
            );
        }

        doneBtn.disabled = false;
        doneBtnText.textContent = "Done";
        doneSpinner.classList.add("hidden");
        state.isExtracting = false;
    }
});

uploadRows.forEach(row => {
    const input =
        row.querySelector("input");
    const type =
        row.dataset.kind;
    row.addEventListener("click", () => {
        input.click();
    });
    input.addEventListener("change", () => {
        if (!input.files.length) return;
        processUpload(
            input.files[0],
            type
        );
        input.value = "";
    });
    row.addEventListener("dragover", event => {
        event.preventDefault();
        row.classList.add("dragging");
    });
    row.addEventListener("dragleave", () => {
        row.classList.remove("dragging");
    });
    row.addEventListener("drop", event => {
        event.preventDefault();
        row.classList.remove("dragging");
        const files =
            event.dataTransfer.files;
        if (!files.length) return;
        processUpload(
            files[0],
            type
        );
    });
});

const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const sendBtn = document.querySelector(".btn-send");
const analysisModeToggle = document.getElementById("analysisMode");
function autoResizeChatInput() {
    const maxHeight = 180;
    const minHeight = 22;

    // Reset height before calculating the new content height
    chatInput.style.height = "auto";

    const contentHeight = chatInput.scrollHeight;

    const newHeight = Math.max(
        minHeight,
        Math.min(contentHeight, maxHeight)
    );

    chatInput.style.height = newHeight + "px";

    // Change the outer input shape when multiple lines are present
    if (contentHeight > minHeight) {
        chatInput.closest(".chat-input-box").classList.add("multiline");
    } else {
        chatInput.closest(".chat-input-box").classList.remove("multiline");
    }

    // Keep the latest typed line visible after reaching max height
    if (contentHeight > maxHeight) {
        chatInput.scrollTop = chatInput.scrollHeight;
    } else {
        chatInput.scrollTop = 0;
    }
}


function updateSendButtonState() {
    const hasText = chatInput.value.trim() !== "";
    const disabled = state.isProcessing || !hasText;
    sendBtn.disabled = disabled;
    sendBtn.classList.toggle("active", !disabled);
}

chatInput.addEventListener("input", function () {
    updateSendButtonState();
    autoResizeChatInput();
});

updateSendButtonState();

function appendUserMessage(message, options = {}) {
    const bubble = document.createElement("div");
    bubble.className = "message user-message";
    const contentText = message == null ? "" : String(message);

    bubble.innerHTML = `
        <div class="message-wrap">
            <div class="message-content">${escapeHtml(contentText)}</div>
            <div class="message-tools" aria-label="Message actions">
                <button type="button"
                        class="message-tool-btn copy-btn"
                        title="Copy message"
                        aria-label="Copy message">
                    <img src="/static/Images/copy1.webp"
                         alt="Copy"
                         class="copy-icon">
                </button>
            </div>
        </div>
    `;

    const contentEl = bubble.querySelector(".message-content");
    const copyBtn = bubble.querySelector(".copy-btn");
    bindMessageCopyButton(copyBtn, contentEl);

    chatLog.appendChild(bubble);
    chatLog.scrollTop = chatLog.scrollHeight;
    return bubble;
}

function bindMessageCopyButton(button, contentEl) {
    if (!button || !contentEl) return;

    button.addEventListener("click", async function () {
        const textToCopy = (contentEl?.innerText || contentEl?.textContent || "").trim();

        if (!textToCopy) return;

        try {
            if (navigator.clipboard && window.isSecureContext) {
                await navigator.clipboard.writeText(textToCopy);
            } else {
                const temp = document.createElement("textarea");
                temp.value = textToCopy;
                temp.setAttribute("readonly", "");
                temp.style.position = "fixed";
                temp.style.opacity = "0";
                document.body.appendChild(temp);
                temp.select();
                document.execCommand("copy");
                document.body.removeChild(temp);
            }

            this.classList.add("copied");
            setTimeout(() => {
                this.classList.remove("copied");
            }, 1000);
        } catch (error) {
            console.error("Copy failed:", error);
        }
    });
}

function appendBotMessage(text) {
    const bubble = document.createElement("div");
    bubble.className = "message bot-message";

    bubble.innerHTML = `
        <div class="message-wrap">
            <div class="message-content">
                ${text == null ? "" : String(text)}
            </div>
            <div class="message-tools" aria-label="Message actions">
                <button type="button"
                        class="message-tool-btn copy-btn"
                        title="Copy message"
                        aria-label="Copy message">
                    <img src="/static/Images/copy1.webp"
                         alt="Copy"
                         class="copy-icon">
                </button>
            </div>
        </div>
    `;

    const contentEl = bubble.querySelector(".message-content");
    const copyBtn = bubble.querySelector(".copy-btn");
    bindMessageCopyButton(copyBtn, contentEl);

    chatLog.appendChild(bubble);
    chatLog.scrollTop = chatLog.scrollHeight;
    return bubble;
}
// Append a large heading-style bot message (used for welcome greetings)

function renderMarkdown(text) {
    const raw = text == null ? "" : String(text);

    if (!raw) return "";

    if (typeof marked !== "undefined") {
        const html = marked.parse(raw, {
            breaks: true,
            gfm: true,
            headerIds: false,
            mangle: false,
        });
        return typeof DOMPurify !== "undefined" ? DOMPurify.sanitize(html) : html;
    }

    return escapeHtml(raw).replace(/\n/g, "<br>");
}

function appendBotMarkdown(text, options = {}) {
    const bubble = document.createElement("div");
    bubble.className = "message bot-message";

    const cleanText = text == null ? "" : String(text);

    bubble.innerHTML = `
        <div class="message-wrap">
            <div class="message-content markdown-body">
                ${renderMarkdown(cleanText)}
            </div>
            <div class="message-tools" aria-label="Message actions">
                <button type="button"
                        class="message-tool-btn copy-btn"
                        title="Copy message"
                        aria-label="Copy message">
                    <img src="/static/Images/copy1.webp"
                         alt="Copy"
                         class="copy-icon">
                </button>
            </div>
        </div>
    `;

    const contentEl = bubble.querySelector(".message-content");
    const copyBtn = bubble.querySelector(".copy-btn");
    bindMessageCopyButton(copyBtn, contentEl);

    chatLog.appendChild(bubble);
    chatLog.scrollTop = chatLog.scrollHeight;

    return bubble;
}
function showTyping() {
    const typing = document.createElement("div");
    typing.className = "message bot-message";
    typing.id = "typingIndicator";
    typing.innerHTML = `
        <div class="typing">
            <span></span>
            <span></span>
            <span></span>
        </div>
    `;
    chatLog.appendChild(typing);
    chatLog.scrollTop = chatLog.scrollHeight;
}
function removeTyping() {
    const typing = document.getElementById("typingIndicator");
    if (typing) {
        typing.remove();
    }
}
chatInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter") {

        // Shift + Enter → new line
        if (event.shiftKey || state.isProcessing) {
            if (state.isProcessing) {
                event.preventDefault();
            }
            return;
        }

        // Enter → send message
        event.preventDefault();
        chatForm.requestSubmit();
    }
});

function askQuestion(question) {
    if (state.isProcessing) return;
    if (!question.trim()) return;
    state.isProcessing = true;
    updateSendButtonState();
    appendUserMessage(question);
    showTyping();

    const formData = new FormData();
    formData.append("question", question);
    formData.append("top_k", "5");
    formData.append("analysis_mode", analysisModeToggle.checked ? "on" : "off");

    if (state.currentChatId) {
        formData.append("chat_id", state.currentChatId);
    }

    fetch("/workspace/chat/", {
        method: "POST",
        body: formData,
        headers: {
            "X-CSRFToken": csrftoken
        }
    })
        .then(response => response.json())
        .then(data => {
            removeTyping();
            if (!data.success) {
                appendBotMessage(
                    `<h4>Error</h4><p>${escapeHtml(data.error || "Something went wrong.")}</p>`
                );
                return;
            }

            if (data.chat_id) {
                state.currentChatId = data.chat_id;
            }

            const userMessageId = data.user_message_id || null;
            const botMessageId = data.assistant_message_id || null;

            if (botMessageId) {
                const assistantBubble = chatLog.querySelector(".message.bot-message:last-child");
                if (assistantBubble) {
                    assistantBubble.dataset.messageId = String(botMessageId);
                }
            }

            appendBotMarkdown(data.answer || "No answer.");

            // Render the retrieved source documents into the right Sources panel.
            // Prefer the grouped (document-level) payload; fall back to the
            // legacy per-chunk payload for older cached responses.
            const docSources = Array.isArray(data.document_sources) && data.document_sources.length
                ? data.document_sources
                : (data.sources || []);
            renderSources(docSources);
        })
        .catch(error => {
            console.error("Chat error:", error);
            removeTyping();
            appendBotMessage(
                `<h4>Error</h4><p>Could not reach the server. Please try again.</p>`
            );
        })
        .finally(() => {
            state.isProcessing = false;
            updateSendButtonState();
            chatInput.focus();
        });
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
}

window.UniRAGChat = {
    loadChatConversation: async function (chatId) {
        if (!chatId) return;
        try {
            const response = await fetch(`/workspace/api/history/chat/${encodeURIComponent(chatId)}/`, {
                headers: { "X-Requested-With": "XMLHttpRequest" }
            });
            const data = await response.json();
            if (!data.success) {
                console.error("Failed to load chat conversation:", data.error);
                return;
            }

            state.currentChatId = data.chat_id;
            chatLog.innerHTML = "";
            state.sources = [];
            renderSources([]);

            // Restore ONLY this chat's uploaded documents in the data panel.
            renderDocumentsForChat(data.documents);

            data.messages.forEach(function (message) {
                if (message.role === "assistant") {
                    appendBotMarkdown(message.content || "");
                } else {
                    appendUserMessage(message.content || "", { messageId: message.id || null });
                }
            });

            chatInput.focus();
        } catch (error) {
            console.error("Load chat conversation error:", error);
        }
    }
};

// Welcome / onboarding helper: show a ChatGPT-style greeting when the
// conversation is empty (initial/new chat). Keep this isolated so it
// doesn't interfere with normal chat flows.
function removeWelcome() {
    const welcome = document.getElementById("chatWelcome");
    if (!welcome) return;
    // Fully remove the element (not just empty it). It has `flex: 1`, so
    // leaving it in the DOM would push the first messages to the bottom of
    // the chat area instead of letting them start from the top.
    welcome.remove();
}

function displayWelcomeGreeting() {
    const welcome = document.getElementById("chatWelcome");
    if (!welcome) return;

    // If there are any real messages already present, don't show welcome.
    // We treat only the presence of non-welcome message nodes as an active
    // conversation.
    const hasMessages = Array.from(chatLog.children).some(child => {
        return child.id !== "chatWelcome" && child.classList && child.classList.contains("message");
    });
    if (hasMessages) {
        removeWelcome();
        return;
    }

    // Pick a random greeting and render it inside the placeholder so it
    // appears visually at the top (under the panel title) instead of as
    // a chat bubble. Use only a heading (no paragraph) as requested.
    const greeting = welcomeGreetings[Math.floor(Math.random() * welcomeGreetings.length)];

    welcome.setAttribute("aria-hidden", "false");
    welcome.innerHTML = `
        <div class="welcome-inner">
            <h2 class="welcome-heading">${escapeHtml(greeting)}</h2>
        </div>
    `;

    // Ensure the chatLog is scrolled to top so the heading is visible.
    chatLog.scrollTop = 0;
}

// Intercept the New Chat button to perform a client-side reset without
// reloading the page. This preserves other UI state while showing welcome
// text immediately.
const newChatLink = document.querySelector(".newchat");
if (newChatLink) {
    newChatLink.addEventListener("click", function (e) {
        e.preventDefault();
        state.currentChatId = null;
        chatLog.innerHTML = `<div id="chatWelcome" class="chat-welcome" aria-hidden="true"></div>`;
        renderSources([]);
        resetDocumentsForNewChat();
        displayWelcomeGreeting();
    });
}

// Remove the welcome placeholder when the user sends a message.
const originalAppendUserMessage = appendUserMessage;
appendUserMessage = function (message) {
    removeWelcome();
    originalAppendUserMessage(message);
};

// Initialize welcome on page load if there's no conversation content.
document.addEventListener("DOMContentLoaded", function () {
    // Use a short timeout so the DOM & any server-rendered messages settle.
    setTimeout(() => displayWelcomeGreeting(), 120);
});

/* ------------------------------------------------------------------
 * Sources panel rendering
 * Builds beautiful source cards for the retrieved documents that were
 * used to generate the AI answer. Sources are stored in state and
 * filtered by the active tab, then grouped by file type so a single
 * answer built from multiple document types is easy to scan.
 * ------------------------------------------------------------------ */

// Map a source's document_type to a presentable file-type label.
function sourceCategory(source) {
    const raw = String((source && source.document_type) || "").toLowerCase();
    if (raw.includes("pdf")) return "pdf";
    if (raw.includes("doc") || raw.includes("word")) return "document";
    if (raw.includes("image") || raw.includes("png") || raw.includes("jpg")
        || raw.includes("jpeg") || raw.includes("webp")) return "image";
    if (raw.includes("audio") || raw.includes("video") || raw.includes("mp3")
        || raw.includes("wav") || raw.includes("transcript")) return "audio";
    return "document";
}

function sourceTypeLabel(category) {
    switch (category) {
        case "pdf": return "PDF";
        case "image": return "Image";
        case "audio": return "Audio";
        default: return "Document";
    }
}

function sourceContainsTab(source, tab) {
    if (tab === "all") return true;
    return sourceCategory(source) === tab;
}

function renderSources(sources) {
    state.sources = Array.isArray(sources) ? sources.slice() : [];

    const filtered = state.sources.filter(src => sourceContainsTab(src, state.currentTab));

    // Detect the payload shape: document-level (grouped) entries expose
    // evidence_percent/pages/chunks; the legacy per-chunk entries do not.
    const isDocumentLevel = filtered.some(function (src) {
        return src.evidence_percent != null
            || Array.isArray(src.pages)
            || Array.isArray(src.chunks);
    });

    if (!state.sources.length) {
        // No sources available (e.g. the answer was a no-result response or the
        // user asked in a chat with no documents). Render nothing instead of an
        // empty/placeholder Sources panel so no misleading source UI appears.
        sourcesBody.innerHTML = "";
        return;
    }

    if (!filtered.length) {
        sourcesBody.innerHTML = `
            <p class="results-empty">
                No ${state.currentTab === "all" ? "source" : state.currentTab} source for this answer.
            </p>
        `;
        return;
    }

    // Group filtered sources by file type so the user can see which type
    // of document each part of the answer came from.
    const groups = [
        { key: "document", label: "Documents" },
        { key: "pdf", label: "PDF" },
        { key: "image", label: "Images" },
        { key: "audio", label: "Audio" }
    ];

    let html = "";
    let index = 0;

    groups.forEach(function (group) {
        const members = filtered.filter(src => sourceCategory(src) === group.key);
        if (!members.length) return;

        html += `
            <h3 class="result-group-title">
                <span class="icon-${group.key} source-group-icon"></span>
                ${group.label}
            </h3>
        `;

        members.forEach(function (source) {
            html += isDocumentLevel
                ? renderDocumentSource(source, index)
                : renderChunkSource(source, index);
            index += 1;
        });
    });

    sourcesBody.innerHTML = html;
}
/* ------------------------------------------------------------------
 * Document-level source card (grouped by document).
 * One card per source document, with a chunk-count evidence percentage,
 * the deduplicated page range the evidence came from, and an expandable
 * per-page preview section.
 * ------------------------------------------------------------------ */
function renderDocumentSource(source, index) {
    const fileName = escapeHtml(source.file_name || "Unknown file");
    const docType = escapeHtml(sourceTypeLabel(sourceCategory(source)));
    const evidence = source.evidence_percent != null ? Number(source.evidence_percent) : null;
    const evidenceLabel = (evidence !== null && !isNaN(evidence))
        ? `${evidence}% retrieved evidence`
        : "";
    const pagesLabel = formatPagesLabel(source);
    const chunkCount = source.chunk_count != null ? Number(source.chunk_count) : null;
    const chunkLabel = chunkCount !== null && !isNaN(chunkCount)
        ? `${chunkCount} chunk${chunkCount === 1 ? "" : "s"}`
        : "";

    const chunks = Array.isArray(source.chunks) ? source.chunks : [];
    const pageRows = buildSourcePageRows(chunks);

    let detailHtml = "";
    if (pageRows.length) {
        const rowsHtml = pageRows.map(function (row) {
            const previews = row.previews
                .map(p => `<p class="source-preview">${escapeHtml(p)}</p>`)
                .join("");
            return `
                <div class="source-page-row">
                    <span class="source-tag tag-page">${escapeHtml(row.label)}</span>
                    ${previews}
                </div>
            `;
        }).join("");
        detailHtml = `
            <details class="source-detail">
                <summary>View pages</summary>
                <div class="source-detail-body">
                    ${rowsHtml}
                </div>
            </details>
        `;
    }

    return `
        <div class="source-card" style="animation-delay:${index * 60}ms">
            <div class="source-top">
                <span class="source-name" title="${fileName}">${fileName}</span>
                ${evidenceLabel ? `<span class="source-score">${evidenceLabel}</span>` : ""}
            </div>
            <div class="source-tags">
                <span class="source-tag tag-type">${docType}</span>
                <span class="source-tag tag-page">${escapeHtml(pagesLabel)}</span>
                ${chunkLabel ? `<span class="source-tag tag-chunk">${chunkLabel}</span>` : ""}
            </div>
            ${detailHtml}
        </div>
    `;
}

/* ------------------------------------------------------------------
 * Legacy per-chunk source card (fallback for older payloads).
 * ------------------------------------------------------------------ */
function renderChunkSource(source, index) {
    const fileName = escapeHtml(source.file_name || "Unknown file");
    const docType = escapeHtml(sourceTypeLabel(sourceCategory(source)));
    const page = source.page != null && source.page !== "" ? escapeHtml(String(source.page)) : "";
    const chunkIndex = source.chunk_index != null ? escapeHtml(String(source.chunk_index)) : "";
    const similarity = source.similarity != null ? Number(source.similarity) : null;
    const language = escapeHtml(source.language || "");
    const preview = escapeHtml(source.preview || "");

    const scoreDisplay = (similarity !== null && !isNaN(similarity))
        ? `<span class="source-score">${(similarity * 100).toFixed(0)}%</span>`
        : "";

    return `
        <div class="source-card" style="animation-delay:${index * 60}ms">
            <div class="source-top">
                <span class="source-name" title="${fileName}">${fileName}</span>
                ${scoreDisplay}
            </div>
            <div class="source-tags">
                <span class="source-tag tag-type">${docType}</span>
                ${page ? `<span class="source-tag tag-page">Page ${page}</span>` : ""}
                ${chunkIndex ? `<span class="source-tag tag-chunk">Chunk ${chunkIndex}</span>` : ""}
                ${language ? `<span class="source-tag tag-lang">${language}</span>` : ""}
            </div>
            ${preview ? `<p class="source-preview">${preview}</p>` : ""}
        </div>
    `;
}

/* ------------------------------------------------------------------
 * Helpers for document-level source rendering.
 * ------------------------------------------------------------------ */
function formatPagesLabel(source) {
    const pages = Array.isArray(source.pages)
        ? source.pages.map(function (p) { return Number(p); })
            .filter(function (n) { return !isNaN(n); })
            .sort(function (a, b) { return a - b; })
        : [];
    if (!pages.length) {
        return "Page unavailable";
    }
    return `Page${pages.length > 1 ? "s" : ""}: ${formatPageRange(pages)}`;
}

function formatPageRange(pages) {
    const ranges = [];
    let start = pages[0];
    let prev = pages[0];
    for (let i = 1; i < pages.length; i += 1) {
        if (pages[i] === prev + 1) {
            prev = pages[i];
        } else {
            ranges.push(start === prev ? String(start) : `${start}\u2013${prev}`);
            start = pages[i];
            prev = pages[i];
        }
    }
    ranges.push(start === prev ? String(start) : `${start}\u2013${prev}`);
    return ranges.join(", ");
}

function buildSourcePageRows(chunks) {
    const byPage = [];
    const map = {};
    chunks.forEach(function (chunk) {
        const ps = chunk.page_start != null ? Number(chunk.page_start) : null;
        const pe = chunk.page_end != null ? Number(chunk.page_end) : ps;
        const label = ps != null
            ? (ps === pe ? `Page ${ps}` : `Pages ${ps}\u2013${pe}`)
            : "Page unavailable";
        if (Object.prototype.hasOwnProperty.call(map, label)) {
            if (chunk.preview) map[label].previews.push(chunk.preview);
            return;
        }
        map[label] = { label: label, previews: chunk.preview ? [chunk.preview] : [] };
        byPage.push(map[label]);
    });
    return byPage;
}

// Wire up the file-type filter tabs in the Sources panel.
document.querySelectorAll(".tab").forEach(function (tab) {
    tab.addEventListener("click", function () {
        document.querySelectorAll(".tab").forEach(function (btn) {
            btn.classList.remove("active");
        });
        this.classList.add("active");
        state.currentTab = this.dataset.tab;
        renderSources(state.sources);
    });
});
chatForm.addEventListener("submit", function (e) {
    e.preventDefault();

    if (state.isProcessing) return;

    const question = chatInput.value;

    if (!question.trim()) return;
    askQuestion(question);

    chatInput.value = "";

    chatInput.style.height = "22px";
    chatInput.scrollTop = 0;
    chatInput.closest(".chat-input-box").classList.remove("multiline");

    updateSendButtonState();
});

const profileAvatar = document.getElementById("profileAvatar");
const profileDropdown = document.getElementById("profileDropdown");
if (profileAvatar && profileDropdown) {
    document.addEventListener("click", function (event) {
        const clickedAvatar = event.target.closest("#profileAvatar");
        const clickedDropdown = event.target.closest("#profileDropdown");

        if (clickedAvatar) {
            event.stopPropagation();
            profileDropdown.classList.toggle("show");
            return;
        }

        if (!clickedDropdown) {
            profileDropdown.classList.remove("show");
        }
    });

    profileDropdown.addEventListener("click", function (event) {
        event.stopPropagation();
    });
}

/* ------------------------------------------------------------------
 * Shared Profile Popup controller
 * Loads popup fragments dynamically into #profileContent via fetch().
 * Handles open/close, back arrow, overlay click, Escape, focus restore,
 * per-page init/destroy lifecycle, and cleanup (no duplicate listeners).
 * ------------------------------------------------------------------ */
const ProfilePopup = (() => {
    const overlay = document.getElementById("profileOverlay");
    const content = document.getElementById("profileContent");
    const dropdown = document.getElementById("profileDropdown");

    let currentPage = null;
    let lastFocused = null;
    let requestToken = 0;
    let closing = false;

    if (!overlay || !content) {
        return { open: () => { }, close: () => { } };
    }

    function open(pageName) {
        if (!pageName) return;

        if (dropdown) dropdown.classList.remove("show");

        lastFocused = document.activeElement;
        requestToken += 1;
        const token = requestToken;

        overlay.dataset.open = "true";
        overlay.classList.remove("closing");
        overlay.setAttribute("aria-hidden", "false");
        document.body.style.overflow = "hidden";

        content.innerHTML = `
            <div class="settings-modal-content">
                <div class="settings-header">
                    <div class="settings-header-text">
                        <h2>Loading</h2>
                        <p>Please wait…</p>
                    </div>
                </div>
                <div class="settings-body popup-loading">
                    <div class="popup-spinner"></div>
                </div>
            </div>
        `;

        fetch(`/workspace/page/${encodeURIComponent(pageName)}/`, {
            headers: { "X-Requested-With": "XMLHttpRequest" }
        })
            .then(response => {
                if (!response.ok) {
                    throw new Error(`Failed to load ${pageName} (${response.status})`);
                }
                return response.text();
            })
            .then(html => {
                if (token !== requestToken) return;

                content.innerHTML = html;

                // If the loaded fragment contains its own overlay/modal wrapper
                // (e.g. help/about templates include a full overlay), extract
                // the inner modal content and normalize it into the standard
                // `.settings-modal-content` fragment expected by the shared
                // ProfilePopup so it displays correctly inside the outer overlay.
                (function normalizeFragment() {
                    try {
                        const innerOverlay = content.querySelector('.settings-overlay, #helpOverlay, #aboutOverlay');
                        if (!innerOverlay) return;

                        const modal = innerOverlay.querySelector('.settings-modal, .help-modal, .about-modal');
                        if (!modal) return;

                        // Build a normalized settings-modal-content wrapper.
                        const wrapper = document.createElement('div');
                        wrapper.className = 'settings-modal-content';

                        // Create header: prefer existing .settings-header, else try help-topbar/about modal header
                        let header = modal.querySelector('.settings-header') || modal.querySelector('.help-topbar') || modal.querySelector('.settings-header');
                        if (header) {
                            // Clone header to avoid moving nodes from original fragment.
                            const headerClone = header.cloneNode(true);

                            // Replace any close button (identified by known IDs or classes)
                            // with a back button that uses the shared popup's `data-popup-back` behavior.
                            const closeBtn = headerClone.querySelector('#closeHelpBtn, #closeAboutBtn, .help-close-btn, .close-settings-btn');
                            if (closeBtn) {
                                const backBtn = document.createElement('button');
                                backBtn.type = 'button';
                                backBtn.className = 'back-settings-btn';
                                backBtn.setAttribute('data-popup-back', '');
                                backBtn.setAttribute('aria-label', 'Back');
                                backBtn.innerHTML = '<span aria-hidden="true">←</span>';
                                closeBtn.parentNode.replaceChild(backBtn, closeBtn);
                            }

                            // Ensure header has the expected class name
                            headerClone.classList.remove('help-topbar');
                            headerClone.classList.add('settings-header');

                            wrapper.appendChild(headerClone);
                        }

                        // Create body: prefer .settings-body, else map .help-scroll or modal main area
                        let body = modal.querySelector('.settings-body') || modal.querySelector('.help-scroll') || modal.querySelector('.about-body') || modal;
                        const bodyClone = document.createElement('div');
                        bodyClone.className = 'settings-body';

                        // If body contains a direct inner content container (like help sections), use its innerHTML
                        if (body) {
                            // Move the inner HTML into the settings-body so it becomes scrollable like other pages
                            bodyClone.innerHTML = body.innerHTML;
                        }

                        wrapper.appendChild(bodyClone);

                        content.innerHTML = wrapper.outerHTML;
                    } catch (e) {
                        // Fail silently — keep original fragment if something goes wrong.
                        console.error('normalizeFragment error:', e);
                    }
                })();
                currentPage = pageName;

                applyAvatarColors();

                const module = window.UniRAGPopupPages && window.UniRAGPopupPages[pageName];
                if (module && typeof module.init === "function") {
                    module.init(content);
                }

                const body = content.querySelector(".settings-body");
                if (body) body.scrollTop = 0;

                const back = content.querySelector("[data-popup-back]");
                if (back && typeof back.focus === "function") {
                    back.focus();
                }
            })
            .catch(error => {
                if (token !== requestToken) return;

                console.error("Profile popup error:", error);
                content.innerHTML = `
                    <div class="settings-modal-content">
                        <div class="settings-header">
                            <div class="settings-header-text">
                                <h2>Something went wrong</h2>
                                <p>This page could not be loaded.</p>
                            </div>
                            <button type="button" class="back-settings-btn" data-popup-back aria-label="Back">
                                <span aria-hidden="true">←</span>
                            </button>
                        </div>
                        <div class="settings-body">
                            <p class="popup-error-text">Please close and try again.</p>
                        </div>
                        <div class="settings-footer">
                            <button type="button" class="secondary-btn" data-popup-back>Close</button>
                        </div>
                    </div>
                `;
            });
    }

    function finishClose() {
        // Guard so finishClose runs only once even if both the
        // transitionend listener and the setTimeout fire.
        if (!closing) return;
        closing = false;

        overlay.dataset.open = "false";
        overlay.classList.remove("closing");
        overlay.setAttribute("aria-hidden", "true");
        document.body.style.overflow = "";
        content.innerHTML = "";

        if (lastFocused && typeof lastFocused.focus === "function") {
            lastFocused.focus();
        }
    }

    function close() {
        // Prevent double-close when a close is already in progress.
        if (closing) return;
        closing = true;

        if (currentPage) {
            const module = window.UniRAGPopupPages && window.UniRAGPopupPages[currentPage];
            if (module && typeof module.destroy === "function") {
                module.destroy();
            }
            currentPage = null;
        }

        requestToken += 1;
        overlay.classList.add("closing");

        const prefersReduced =
            window.matchMedia("(prefers-reduced-motion: reduce)").matches;

        if (prefersReduced) {
            finishClose();
        } else {
            overlay.addEventListener("transitionend", finishClose, { once: true });
            setTimeout(finishClose, 300);
        }
    }

    // Back button (delegated so it works for any fragment, including errors)
    content.addEventListener("click", function (event) {
        const back = event.target.closest("[data-popup-back]");
        if (back) {
            event.preventDefault();
            close();
        }
    });

    // Click on the dark backdrop closes the popup
    overlay.addEventListener("click", function (event) {
        if (event.target === overlay) {
            close();
        }
    });

    return { open, close };
})();

// Expose so popup page modules can navigate between pages
window.ProfilePopup = ProfilePopup;

// Wire the profile dropdown items to the shared popup
const popupLinks = {
    openMyProfile: "myprofile",
    openSettings: "settings",
    openHistory: "history",
    openDataPrivacy: "dataprivacy",
    openAbout: "about",
    openHelp: "help"
};

Object.keys(popupLinks).forEach(function (id) {
    const link = document.getElementById(id);
    if (link) {
        link.addEventListener("click", function (event) {
            event.preventDefault();
            ProfilePopup.open(popupLinks[id]);
        });
    }
});
