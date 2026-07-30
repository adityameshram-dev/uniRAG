"use strict";

const container = document.getElementById("container");
const registerBtn = document.getElementById("register");
const loginBtn = document.getElementById("login");
const loginForm = document.getElementById("loginForm");
const signupForm = document.getElementById("signupForm");
const loginError = document.getElementById("loginError");
const signupError = document.getElementById("signupError");
const loginSubmit = document.getElementById("loginSubmit");
const signupSubmit = document.getElementById("signupSubmit");

let isAnimating = false;

function togglePanel(openSignup) {
    if (isAnimating) return;

    isAnimating = true;

    if (openSignup) {
        container.classList.add("active");
    } else {
        container.classList.remove("active");
    }

    setTimeout(() => {
        isAnimating = false;
    }, 650);   // 650 = CSS transition (.6s) se thoda zyada
}

registerBtn.addEventListener("click", () => {
    togglePanel(true);
});

loginBtn.addEventListener("click", () => {
    togglePanel(false);
});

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

function isValidUsername(username) {
    return /^[a-zA-Z0-9_]{4,20}$/.test(username);
}

function isValidEmail(email) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

function isStrongPassword(password) {
    return password.length >= 8;
}

loginForm.addEventListener("submit", function (event) {
    event.preventDefault();
    clearError(loginError);

    const email = loginForm.email.value.trim();
    const password = loginForm.password.value.trim();

    if (!email || !password) {
        showError(loginError, "Please fill in all fields.");
        return;
    }

    setLoading(loginSubmit, "Signing In...");

    setTimeout(() => {
        loginForm.submit(); 
    }, 700);
});

signupForm.addEventListener("submit", function (event) {
    event.preventDefault();
    clearError(signupError);

    const fullName = signupForm.fullname.value.trim();
    const email = signupForm.email.value.trim();
    const username = signupForm.username.value.trim();
    const password = signupForm.password.value;
    const confirmPassword = signupForm.confirmPassword.value;

    if (
        !fullName ||
        !email ||
        !username ||
        !password ||
        !confirmPassword
    ) {
        showError(signupError, "Please fill in all fields.");
        return;
    }

    if (fullName.length < 3) {
        showError(signupError, "Enter your full name.");
        return;
    }

    if (!isValidEmail(email)) {
        showError(signupError, "Enter a valid email address.");
        return;
    }

    if (!isValidUsername(username)) {
        showError(
            signupError,
            "Username must contain 4-20 letters, numbers or underscores."
        );
        return;
    }

    if (!isStrongPassword(password)) {
        showError(
            signupError,
            "Password must be at least 8 characters long."
        );
        return;
    }

    if (password !== confirmPassword) {
        showError(signupError, "Passwords do not match.");
        return;
    }

    setLoading(signupSubmit, "Creating...");

    setTimeout(() => {
        resetButton(signupSubmit);
        signupForm.submit();
    }, 800);
});

const formInputs = document.querySelectorAll("input");

formInputs.forEach((input) => {
    input.addEventListener("input", () => {
        clearError(loginError);
        clearError(signupError);
    });
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
        clearError(loginError);
        clearError(signupError);
    }
});

window.addEventListener("load", () => {
    const firstInput = document.querySelector(".sign-in input");

    if (firstInput) {
        firstInput.focus();
    }
});