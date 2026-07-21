from django.urls import path

from .views import home, upload

urlpatterns = [
    path("", home, name="workspace"),
    path("upload/", upload, name="workspace_upload"),
]
