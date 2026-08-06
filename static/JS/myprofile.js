"use strict";

function showProfileToast(message, type = "success") {

    let toast = document.getElementById("profileToast");

    if (!toast) {

        toast = document.createElement("div");

        toast.id = "profileToast";

        toast.className = "profile-toast";

        document.body.appendChild(toast);

    }


    toast.textContent = message;

    toast.classList.remove("success", "error");

    toast.classList.add(type);


    setTimeout(() => {
        toast.classList.add("show");
    }, 10);


    setTimeout(() => {

        toast.classList.remove("show");

        // Fully remove the toast from the DOM once hidden so it can
        // never block the profile avatar/dropdown underneath it.
        setTimeout(() => {
            if (toast && toast.parentNode) {
                toast.parentNode.removeChild(toast);
            }
            const el = document.getElementById("profileToast");
            if (el && el.parentNode) {
                el.parentNode.removeChild(el);
            }
        }, 350);

    }, 3000);

}

(function () {

    if (!window.UniRAGPopupPages) {
        window.UniRAGPopupPages = {};
    }


    // Build the initials avatar fallback markup
    function initialsAvatar(fullName) {

        const name = (fullName || "").trim();

        let initials = "?";

        if (name) {

            const parts = name.split(/\s+/);

            if (parts.length >= 2) {

                initials = (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();

            } else {

                initials = name.slice(0, 2).toUpperCase();

            }

        }

        return `<span class="avatar-text">${initials}</span>`;

    }


    // Update the avatar preview inside a given container (avatar element)
    function setAvatar(avatarEl, isPresent, imageUrl, fullName) {

        if (!avatarEl) return;

        if (isPresent && imageUrl) {

            const cacheBusted = imageUrl + (imageUrl.indexOf("?") >= 0 ? "&" : "?") + "t=" + Date.now();

            avatarEl.innerHTML = `<img src="${cacheBusted}" class="avatar-image" onerror="this.style.display='none';">`;

        } else {

            avatarEl.innerHTML = initialsAvatar(fullName);

        }

    }


// Centralized avatar refresh after save/remove
    function refreshAvatars(container, profile) {

        // Fall back to username when full name is empty so initials still display
        const displayName = (profile.full_name || "").trim() || profile.username || "";

        const fullName = displayName;

        const hasImage = !!profile.profile_image;

        // view mode preview
        setAvatar(container.querySelector("#profileAvatarPreview"), hasImage, profile.profile_image, fullName);

        // edit mode preview
        setAvatar(container.querySelector("#editAvatarPreview"), hasImage, profile.profile_image, fullName);

        // top navbar avatar
        setAvatar(document.querySelector("#profileAvatar"), hasImage, profile.profile_image, fullName);

        // dropdown avatar (if present)
        setAvatar(document.querySelector("#profileDropdown .dropdown-avatar"), hasImage, profile.profile_image, fullName);

    }


    window.UniRAGPopupPages.myprofile = {


        init: function (container) {

            const changePhotoBtn = container.querySelector("#changePhotoBtn");
            const photoInput = container.querySelector("#profilePhotoInput");
            const editAvatar = container.querySelector("#editAvatarPreview");
            const removePhotoBtn = container.querySelector("#removePhotoBtn");
            const removeModal = container.querySelector("#removePhotoModal");
            const confirmRemoveBtn = container.querySelector("#confirmRemovePhotoBtn");

            let pendingRemove = false;


            if (changePhotoBtn && photoInput) {

                changePhotoBtn.addEventListener("click", function () {

                    photoInput.click();

                });


                photoInput.addEventListener("change", function () {

                    const file = this.files[0];

                    if (file) {

                        const reader = new FileReader();


                        reader.onload = function (e) {

                            if (editAvatar) {

                                editAvatar.innerHTML = `
            <img src="${e.target.result}" class="avatar-image">
        `;

                            }

                            // A new photo is pending, so cancel any pending remove flag
                            pendingRemove = false;

                            if (removePhotoBtn) removePhotoBtn.style.display = "inline-flex";

                        };


                        reader.readAsDataURL(file);

                    }

                });

            }


            // ---- Remove Photo confirmation modal ----
            function openRemoveModal() {

                if (removeModal) removeModal.classList.add("open");

            }

            function closeRemoveModal() {

                if (removeModal) removeModal.classList.remove("open");

            }

            if (removePhotoBtn) {

                removePhotoBtn.addEventListener("click", function () {

                    openRemoveModal();

                });

            }

            // Close buttons / backdrop
            if (removeModal) {

                removeModal.querySelectorAll("[data-close-remove-modal]").forEach(function (el) {

                    el.addEventListener("click", closeRemoveModal);

                });

            }

            if (confirmRemoveBtn) {

                confirmRemoveBtn.addEventListener("click", function () {

                    closeRemoveModal();

                    pendingRemove = true;

                    // Clear the selected file (if any) since we are removing the photo
                    if (photoInput) photoInput.value = "";

                    // Immediately show initials in the edit preview
                    const fullName = container.querySelector("#firstName")?.value || "";

                    const profileObj = {
                        full_name: fullName.trim(),
                        profile_image: ""
                    };

                    setAvatar(editAvatar, false, null, profileObj.full_name);

                    showProfileToast("Photo will be removed when you save changes.", "success");

                });

            }

            const viewMode = container.querySelector("#viewMode");
            const editMode = container.querySelector("#editMode");


            const editBtn = container.querySelector("#editProfileBtn");
            const cancelBtn = container.querySelector("#cancelEditBtn");
            const saveBtn = container.querySelector("#saveProfileBtn");



            // -------------------------
            // Edit Mode Open
            // -------------------------

            if (editBtn) {

                editBtn.addEventListener("click", function () {


                    viewMode.style.display = "none";

                    editMode.style.display = "block";


                    editBtn.style.display = "none";

                    saveBtn.style.display = "inline-flex";

                    cancelBtn.style.display = "inline-flex";


                });

            }



            // -------------------------
            // Cancel Edit
            // -------------------------

            if (cancelBtn) {


                cancelBtn.addEventListener("click", function () {


                    editMode.style.display = "none";

                    viewMode.style.display = "block";


                    saveBtn.style.display = "none";

                    cancelBtn.style.display = "none";

                    editBtn.style.display = "inline-flex";


                });


            }




            // -------------------------
            // Save Profile
            // -------------------------

            if (saveBtn) {


                saveBtn.addEventListener("click", function () {





                    const csrf = document.querySelector(
                        'meta[name="csrf-token"]'
                    )?.content;



                    const formData = new FormData();


const photoFile = container.querySelector("#profilePhotoInput").files[0];

                    if (photoFile) {
                        formData.append("profile_image", photoFile);
                    }


                    // If the user confirmed removal, send the remove_photo flag
                    if (pendingRemove) {
                        formData.append("remove_photo", "1");
                    }


                    formData.append(
                        "first_name",
                        container.querySelector("#firstName").value
                    );


                    formData.append(
                        "last_name",
                        container.querySelector("#lastName").value
                    );


                    formData.append(
                        "username",
                        container.querySelector("#username").value
                    );


                    // email readonly hai
                    formData.append(
                        "email",
                        container.querySelector("#viewEmail").textContent.trim()
                    );




                    fetch("/workspace/api/profile/update/", {


                        method: "POST",


                        headers: {

                            "X-CSRFToken": csrf

                        },


                        body: formData


                    })


                        .then(response => response.json())


                        .then(data => {


                            if (data.success) {

                                console.log("IMAGE URL FROM BACKEND:", data.profile.profile_image);

                                console.log(
                                    "Profile updated",
                                    data.profile
                                );

const profile = data.profile;


                                // Refresh ALL avatars (view, edit, top navbar, dropdown)
                                refreshAvatars(container, profile);


                                // Update the remove-photo button visibility
                                if (removePhotoBtn) {
                                    removePhotoBtn.style.display = profile.profile_image ? "inline-flex" : "none";
                                }


// Reset pending state after a successful save
                                pendingRemove = false;
                                if (photoInput) photoInput.value = "";


                                // Update View Mode


                                container.querySelector(
                                    "#profileFullName"
                                ).textContent = profile.full_name;



                                container.querySelector(
                                    "#profileUsername"
                                ).textContent =
                                    "@" + profile.username;



                                container.querySelector(
                                    "#viewFirstName"
                                ).textContent =
                                    profile.first_name;



                                container.querySelector(
                                    "#viewLastName"
                                ).textContent =
                                    profile.last_name;



                                container.querySelector(
                                    "#viewUsername"
                                ).textContent =
                                    profile.username;



                                container.querySelector(
                                    "#viewEmail"
                                ).textContent =
                                    profile.email;





                                // Switch back View Mode


                                editMode.style.display = "none";

                                viewMode.style.display = "block";



                                saveBtn.style.display = "none";

                                cancelBtn.style.display = "none";

                                editBtn.style.display = "inline-flex";



                                showProfileToast(data.message, "success");


                            }

                            else {


                                showProfileToast(data.errors.join("\n"), "error");


                            }



                        })


                        .catch(error => {


                            console.error(
                                "Profile update error:",
                                error
                            );


                            showProfileToast(
                                "Something went wrong.",
                                "error"
                            );

                        });



                });


            }



        },



        destroy: function () {


            // No cleanup required


        }



    };


})();