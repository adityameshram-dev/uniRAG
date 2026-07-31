from django.urls import path

<<<<<<< HEAD
from .views import home, upload, remove_file, done, about
=======
from .views import (
    home,
    upload,
    remove_file,
    done,
    myprofile,
)
>>>>>>> main

urlpatterns = [
    path("", home, name="workspace"),
    path("upload/", upload, name="workspace_upload"),
    path("remove/", remove_file, name="workspace_remove"),
    path("done/", done, name="workspace_done"),
<<<<<<< HEAD
    path("about/", about, name="about"),
=======
    path("myprofile/", myprofile, name="myprofile"),
>>>>>>> main
]