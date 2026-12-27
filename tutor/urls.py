from django.urls import path

from . import actions, admin_api, chats, generate, memory

urlpatterns = [
    path("options", chats.options),
    path("search", chats.search),
    path("threads", chats.create_thread),
    path("threads/<int:pk>", chats.read_thread),
    path("threads/<int:pk>/edit", chats.edit_thread),
    path("turns/<int:pk>", actions.act),
    path("preview", generate.preview),
    path("send", generate.send),
    path("stop", generate.stop),
    path("memory", memory.memories),
    path("admin", admin_api.overview),
    path("admin/model", admin_api.save_model),
    path("admin/grant", admin_api.save_grant),
    path("admin/site", admin_api.save_limits),
    path("admin/probe", admin_api.probe),
]
