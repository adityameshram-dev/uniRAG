"use strict";

console.log("forgot.js loaded");

document.addEventListener("DOMContentLoaded", function () {
    const forgotForm = document.getElementById("forgotForm");
    const forgotSubmit = document.getElementById("forgotSubmit");

    if (!forgotForm || !forgotSubmit) {
        console.error("Forgot form or button not found!");
        return;
    }

    forgotForm.addEventListener("submit", function (event) {

        event.preventDefault();

        forgotSubmit.disabled = true;
        forgotSubmit.textContent = "Sending...";

        setTimeout(function () {
            forgotForm.submit();
        }, 500);

    });

});
