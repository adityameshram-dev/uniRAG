"use strict";

console.log("myprofile.js loaded");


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

                    console.log("Edit clicked");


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


                    console.log("Save clicked");



                    const csrf = document.querySelector(
                        'meta[name="csrf-token"]'
                    )?.content;



                    const formData = new FormData();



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



                                alert(data.message);



                            }

                            else {


                                alert(
                                    data.errors.join("\n")
                                );


                            }



                        })


                        .catch(error => {


                            console.error(
                                "Profile update error:",
                                error
                            );


                            alert(
                                "Something went wrong."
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