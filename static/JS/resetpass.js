"use strict";

const resetForm = document.getElementById("resetForm");
const resetSubmit = document.getElementById("resetSubmit");
const resetError = document.getElementById("resetError");

function showError(element, message) {
    element.textContent = message;
}

function clearError(element) {
    element.textContent = "";
}

function setLoading(button, text) {
    button.disabled = true;
    button.dataset.original = button.textContent;
    button.textContent = text;
}

function resetButton(button) {
    button.disabled = false;
    if (button.dataset.original) {
        button.textContent = button.dataset.original;
    }
}

function isValidEmail(email) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

resetForm.addEventListener("submit", function (event) {
    event.preventDefault();
    clearError(resetError);

    const email = resetForm.email.value.trim();

    if (!email) {
        showError(resetError, "Please enter your email address.");
        return;
    }

    if (!isValidEmail(email)) {
        showError(resetError, "Enter a valid email address.");
        return;
    }

    setLoading(resetSubmit, "Sending...");

    setTimeout(() => {
        resetButton(resetSubmit);
        resetForm.submit();
    }, 700);
});

resetForm.email.addEventListener("input", () => {
    clearError(resetError);
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
        clearError(resetError);
    }
});

window.addEventListener("load", () => {
    const firstInput = document.querySelector(".reset-card input");
    if (firstInput) {
        firstInput.focus();
    }
});