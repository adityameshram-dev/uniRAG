"use strict";

(function () {
    if (!window.UniRAGPopupPages) window.UniRAGPopupPages = {};

    window.UniRAGPopupPages.editprofile = {
        init: function (container) {
            const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
            const messageEl = container.querySelector("#editProfileMessage");
            const firstNameInput = container.querySelector("#editFirstName");
            const lastNameInput = container.querySelector("#editLastName");
            const usernameInput = container.querySelector("#editUsername");
            const emailInput = container.querySelector("#editEmail");
            const currentPassInput = container.querySelector("#editCurrentPassword");
            const newPassInput = container.querySelector("#editNewPassword");
            const confirmPassInput = container.querySelector("#editConfirmPassword");
            const saveBtn = container.querySelector("#saveEditProfile");
            const cancelBtn = container.querySelector("#cancelEditProfile");

            function showMessage(text, state) {
                if (!messageEl) return;
                messageEl.textContent = text;
                messageEl.dataset.state = state || "error";
                messageEl.hidden = false;
            }

            function clearMessage() {
                if (messageEl) messageEl.hidden = true;
            }

            // Load current profile data
            fetch("/workspace/api/profile/", {
                headers: { "X-Requested-With": "XMLHttpRequest" }
            })
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    if (data.success && data.profile) {
                        if (firstNameInput) firstNameInput.value = data.profile.first_name || "";
                        if (lastNameInput) lastNameInput.value = data.profile.last_name || "";
                        if (usernameInput) usernameInput.value = data.profile.username || "";
                        if (emailInput) emailInput.value = data.profile.email || "";
                    }
                })
                .catch(function (err) {
                    console.error("Load profile error:", err);
                });

            if (cancelBtn) {
                cancelBtn.addEventListener("click", function () {
                    if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                        window.ProfilePopup.close();
                    }
                });
            }

            if (saveBtn) {
                saveBtn.addEventListener("click", function () {
                    clearMessage();

                    const body = new URLSearchParams();
                    body.append("first_name", firstNameInput ? firstNameInput.value : "");
                    body.append("last_name", lastNameInput ? lastNameInput.value : "");
                    body.append("username", usernameInput ? usernameInput.value : "");
                    body.append("email", emailInput ? emailInput.value : "");

                    fetch("/workspace/api/profile/update/", {
                        method: "POST",
                        headers: {
                            "X-CSRFToken": csrf,
                            "Content-Type": "application/x-www-form-urlencoded"
                        },
                        body: body.toString()
                    })
                        .then(function (res) { return res.json(); })
                        .then(function (data) {
                            if (data.success) {
                                // Notify dashboard to refresh avatar/name
                                document.dispatchEvent(new CustomEvent("unirag:profile-updated"));

                                // If password fields filled, change password
                                const currentPass = currentPassInput ? currentPassInput.value : "";
                                const newPass = newPassInput ? newPassInput.value : "";
                                const confirmPass = confirmPassInput ? confirmPassInput.value : "";

                                if (newPass) {
                                    const passBody = new URLSearchParams();
                                    passBody.append("current_password", currentPass);
                                    passBody.append("new_password", newPass);
                                    passBody.append("confirm_password", confirmPass);

                                    return fetch("/workspace/api/profile/password/", {
                                        method: "POST",
                                        headers: {
                                            "X-CSRFToken": csrf,
                                            "Content-Type": "application/x-www-form-urlencoded"
                                        },
                                        body: passBody.toString()
                                    })
                                        .then(function (res) { return res.json(); })
                                        .then(function (pwdData) {
                                            if (pwdData.success) {
                                                showMessage("Profile updated successfully.", "success");
                                                setTimeout(function () {
                                                    if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                                                        window.ProfilePopup.close();
                                                    }
                                                }, 800);
                                            } else {
                                                showMessage(pwdData.error || "Failed to update password.");
                                            }
                                        });
                                }

                                showMessage("Profile updated successfully.", "success");
                                setTimeout(function () {
                                    if (window.ProfilePopup && typeof window.ProfilePopup.close === "function") {
                                        window.ProfilePopup.close();
                                    }
                                }, 800);
                            } else {
                                const errors = data.errors || [];
                                showMessage(errors.join(" ") || "Failed to update profile.");
                            }
                        })
                        .catch(function (err) {
                            console.error("Update profile error:", err);
                            showMessage("An unexpected error occurred.");
                        });
                });
            }
        },

        destroy: function () {
            // No persistent listeners to clean up
        }
    };
})();
