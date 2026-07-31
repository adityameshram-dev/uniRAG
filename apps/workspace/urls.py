from django.urls import path

from .views import (
    home,
    upload,
    remove_file,
    done,
    myprofile,
)

urlpatterns = [
    path("", home, name="workspace"),
    path("upload/", upload, name="workspace_upload"),
    path("remove/", remove_file, name="workspace_remove"),
    path("done/", done, name="workspace_done"),
    path("myprofile/", myprofile, name="myprofile"),
]