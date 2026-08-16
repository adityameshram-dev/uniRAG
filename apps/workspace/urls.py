from django.urls import path

from .views import (
    home,
    upload,
    remove_file,
    done,
    about,
    myprofile,
    settings,
    chat,
    profile_page,
    profile_data,
    update_profile,
    change_password,
    delete_account,
    get_user_settings,
    save_user_settings,
    get_history,
    get_chat_conversation,
    clear_history,
    rename_chat,
    edit_chat_message,
    delete_chat,
    get_privacy,
    save_privacy,
    download_data,
    delete_user_data,
)

urlpatterns = [
    path("", home, name="workspace"),
    path("upload/", upload, name="workspace_upload"),
    path("remove/", remove_file, name="workspace_remove"),
    path("done/", done, name="workspace_done"),
    path("about/", about, name="about"),
    path("myprofile/", myprofile, name="myprofile"),
    path("settings/", settings, name="settings"),
    path("chat/", chat, name="workspace_chat"),
    # Dynamic profile popup fragments
    path("page/<str:page_name>/", profile_page, name="profile_page"),
    # Profile APIs
    path("api/profile/", profile_data, name="profile_data"),
    path("api/profile/update/", update_profile, name="update_profile"),
    path("api/profile/password/", change_password, name="change_password"),
    path("api/profile/delete/", delete_account, name="delete_account"),
    # Settings APIs
    path("api/settings/get/", get_user_settings, name="get_user_settings"),
    path("api/settings/save/", save_user_settings, name="save_user_settings"),
    # History APIs
    path("api/history/get/", get_history, name="get_history"),
    path("api/history/chat/<int:chat_id>/", get_chat_conversation, name="get_chat_conversation"),
    path("api/history/clear/", clear_history, name="clear_history"),
    path("api/history/chat/<int:chat_id>/rename/", rename_chat, name="rename_chat"),
    path("api/history/chat/<int:chat_id>/message/<int:message_id>/edit/", edit_chat_message, name="edit_chat_message"),
    path("api/history/chat/<int:chat_id>/delete/", delete_chat, name="delete_chat"),
    # Privacy APIs
    path("api/privacy/get/", get_privacy, name="get_privacy"),
    path("api/privacy/save/", save_privacy, name="save_privacy"),
    # Data APIs
    path("api/data/download/", download_data, name="download_data"),
    path("api/data/delete/", delete_user_data, name="delete_user_data"),
]
