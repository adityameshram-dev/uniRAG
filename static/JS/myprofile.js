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

    }, 3000);

}

(function () {

    if (!window.UniRAGPopupPages) {
        window.UniRAGPopupPages = {};
    }


    window.UniRAGPopupPages.myprofile = {


        init: function (container) {

            const changePhotoBtn = container.querySelector("#changePhotoBtn");
            const photoInput = container.querySelector("#profilePhotoInput");
            const editAvatar = container.querySelector("#editAvatarPreview");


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


                        };


                        reader.readAsDataURL(file);

                    }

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


                                console.log(
                                    "Profile updated",
                                    data.profile
                                );

                                const profile = data.profile;


                                const avatarPreview = container.querySelector("#profileAvatarPreview");


                                if (profile.profile_image && avatarPreview) {

                                    const imageURL = profile.profile_image + "?t=" + new Date().getTime();


                                    avatarPreview.innerHTML = `
        <img src="${imageURL}" class="avatar-image">
    `;

                                }


                                // top navbar avatar update

                                const topAvatar = document.querySelector("#profileAvatar");


                                if (profile.profile_image && topAvatar) {

                                    const imageURL = profile.profile_image + "?t=" + new Date().getTime();


                                    topAvatar.innerHTML = `
        <img src="${imageURL}" class="avatar-image">
    `;

                                }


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