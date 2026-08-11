"use strict";

const resetForm = document.getElementById("resetForm");
const resetSubmit = document.getElementById("resetSubmit");

if (resetForm && resetSubmit) {

    resetForm.addEventListener("submit", function (event) {

        event.preventDefault();

        resetSubmit.disabled = true;
        resetSubmit.textContent = "Resetting...";

        setTimeout(() => {
            resetForm.submit();
        }, 500);

    });
}

window.addEventListener("load", () => {

    const firstInput = document.querySelector(".reset-card input");

    if (firstInput) {
        firstInput.focus();
    }

});
