"use strict";
const csrftoken = document.querySelector('meta[name="csrf-token"]')?.content || "";
const state = {
    currentTab: "all",
    results: null,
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

applyAvatarColors();
const resultsBody = document.getElementById("resultsBody");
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
    item.className = status === "error"
        ? "feed-item error"
        : "feed-item ok"; item.dataset.type = type;
    item.dataset.stored = storedAs;
    item.dataset.status = status;

    item.innerHTML = `
    <span class="feed-text">${name}</span>
    <span class="feed-status">${status}</span>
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
        const response = await fetch("/workspace/done/", {
            method: "POST",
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
sendBtn.disabled = true;
chatInput.addEventListener("input", function () {
    if (chatInput.value.trim() === "") {
        sendBtn.disabled = true;
        sendBtn.classList.remove("active");
    }
    else {
        sendBtn.disabled = false;
        sendBtn.classList.add("active");
    }
});
function appendUserMessage(message) {
    const bubble = document.createElement("div");
    bubble.className = "message user-message";
    bubble.innerHTML = `
        <div class="message-content">
            ${message}
        </div>
    `;
    chatLog.appendChild(bubble);
    chatLog.scrollTop = chatLog.scrollHeight;
}
function appendBotMessage(text) {
    const bubble = document.createElement("div");
    bubble.className = "message bot-message";
    bubble.innerHTML = `
        <div class="message-content">
            ${text}
        </div>
    `;
    chatLog.appendChild(bubble);
    chatLog.scrollTop = chatLog.scrollHeight;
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
        event.preventDefault();
        chatForm.requestSubmit();
    }
});
function askQuestion(question) {
    if (state.isProcessing) return;
    if (!question.trim()) return;
    state.isProcessing = true;
    chatInput.disabled = true;
    appendUserMessage(question);
    showTyping();
    setTimeout(() => {
        removeTyping();
        const response = `
            <h4>Answer</h4>
            <p>
                Based on the indexed knowledge base,
                UniRAG retrieved the most relevant
                information for your query.
            </p>
            <ul>
                <li>Semantic search completed successfully.</li>
                <li>Relevant documents were matched.</li>
                <li>Images and audio transcripts were analysed.</li>
                <li>Highest ranked sources are displayed.</li>
            </ul>
        `;
        appendBotMessage(response);
        state.results = {
            documents: [
                {
                    title: "Research_Report.pdf",
                    page: "Page 6",
                    score: "96%"
                },
                {
                    title: "Meeting_Notes.docx",
                    page: "Page 11",
                    score: "91%"
                }
            ],
            images: [
                {
                    title: "architecture.png",
                    score: "93%"
                }
            ],
            audio: [
                {
                    title: "meeting_audio.mp3",
                    time: "01:18:42",
                    score: "90%"
                }
            ]
        };
        renderResults();
        state.isProcessing = false;
        chatInput.disabled = false;
        chatInput.focus();
    }, 1200);
}
function renderResults() {
    if (!state.results) {
        resultsBody.innerHTML = `
            <p class="results-empty">
                No search results available.
            </p>
        `;
        return;
    }
    let html = "";
    if (
        state.currentTab === "all" ||
        state.currentTab === "document"
    ) {
        html += `
            <h3 class="result-group-title">
                Documents
            </h3>
        `;
        state.results.documents.forEach(doc => {
            html += `
                <div class="result-item">
                    <div class="r-top">
                        <span>${doc.title}</span>
                        <span class="r-score">
                            ${doc.score}
                        </span>
                    </div>
                    <div class="r-meta">
                        ${doc.page}
                    </div>
                </div>
            `;
        });
    }
    if (
        state.currentTab === "all" ||
        state.currentTab === "image"
    ) {
        html += `
            <h3 class="result-group-title">
                Images
            </h3>
        `;
        state.results.images.forEach(img => {
            html += `
                <div class="result-item">
                    <div class="r-top">
                        <span>${img.title}</span>
                        <span class="r-score">
                            ${img.score}
                        </span>
                    </div>
                    <img src="https://picsum.photos/300/170?random=1">
                </div>
            `;
        });
    }
    if (
        state.currentTab === "all" ||
        state.currentTab === "audio"
    ) {
        html += `
            <h3 class="result-group-title">
                Audio
            </h3>
        `;
        state.results.audio.forEach(audio => {
            html += `
                <div class="result-item">
                    <div class="r-top">
                        <span>${audio.title}</span>
                        <span class="r-score">
                            ${audio.score}
                        </span>
                    </div>
                    <div class="r-meta">
                        Timestamp :
                        ${audio.time}
                    </div>
                    <audio controls>
                        <source src="">
                    </audio>
                </div>
            `;
        });
    }
    resultsBody.innerHTML = html;
}
document.querySelectorAll(".tab").forEach(tab => {
    tab.addEventListener("click", function () {
        document
            .querySelectorAll(".tab")
            .forEach(btn => btn.classList.remove("active"));
        this.classList.add("active");
        state.currentTab = this.dataset.tab;
        renderResults();
    });
});
chatForm.addEventListener("submit", function (e) {
    e.preventDefault();
    const question = chatInput.value.trim();
    if (!question) return;
    askQuestion(question);
    chatInput.value = "";
    sendBtn.disabled = true;
    sendBtn.classList.remove("active");
});

const profileAvatar = document.getElementById("profileAvatar");
const profileDropdown = document.getElementById("profileDropdown");
if (profileAvatar && profileDropdown) {
    console.log("Profile dropdown loaded");

    profileAvatar.addEventListener("click", function (event) {
        console.log("Avatar clicked");

        event.stopPropagation();

        profileDropdown.classList.toggle("show");
    });

    document.addEventListener("click", function () {
        profileDropdown.classList.remove("show");
    });

    profileDropdown.addEventListener("click", function (event) {
        event.stopPropagation();
    });
}

const openSettingsLink = document.getElementById("openSettings");

if (openSettingsLink && window.openSettingsModal) {
    openSettingsLink.addEventListener("click", function (e) {
        e.preventDefault();
        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }
        window.openSettingsModal();
    });
}

const openMyProfileLink = document.getElementById("openMyProfile");

if (openMyProfileLink && window.openMyProfileModal) {
    openMyProfileLink.addEventListener("click", function (e) {
        e.preventDefault();
        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }
        window.openMyProfileModal();
    });
}

const openHistoryLink = document.getElementById("openHistory");

if (openHistoryLink && window.openHistoryModal) {
    openHistoryLink.addEventListener("click", function (e) {
        e.preventDefault();
        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }
        window.openHistoryModal();
    });
}

const openDataPrivacyLink = document.getElementById("openDataPrivacy");

if (openDataPrivacyLink && window.openDataPrivacyModal) {
    openDataPrivacyLink.addEventListener("click", function (e) {
        e.preventDefault();
        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }
        window.openDataPrivacyModal();
    });
}

const openHelpLink = document.getElementById("openHelp");

if (openHelpLink && window.openHelpModal) {
    openHelpLink.addEventListener("click", function (e) {
        e.preventDefault();
        if (profileDropdown) {
            profileDropdown.classList.remove("show");
        }
        window.openHelpModal();
    });
}
const openAboutBtn = document.getElementById("openAbout");
if (openAboutBtn) {
    openAboutBtn.addEventListener("click", function (e) {
        e.preventDefault();
        window.openAboutModal();
    });
}
