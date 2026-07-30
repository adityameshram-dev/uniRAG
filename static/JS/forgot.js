"use strict";

const forgotForm = document.getElementById("forgotForm");
const forgotSubmit = document.getElementById("forgotSubmit");
const forgotError = document.getElementById("forgotError");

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

forgotForm.addEventListener("submit", function (event) {
    event.preventDefault();
    clearError(forgotError);

    const email = forgotForm.email.value.trim();

    if (!email) {
        showError(forgotError, "Please enter your email address.");
        return;
    }

    if (!isValidEmail(email)) {
        showError(forgotError, "Enter a valid email address.");
        return;
    }

    setLoading(forgotSubmit, "Sending...");

    setTimeout(() => {
        resetButton(forgotSubmit);
        forgotForm.submit();
    }, 700);
});

forgotForm.email.addEventListener("input", () => {
    clearError(forgotError);
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
        clearError(forgotError);
    }
});

window.addEventListener("load", () => {
    const firstInput = document.querySelector(".forgot-card input");
    if (firstInput) {
        firstInput.focus();
    }
});