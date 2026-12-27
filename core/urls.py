from django.urls import path

from . import auth

urlpatterns = [
    path("session", auth.session),
    path("auth/login", auth.sign_in),
    path("auth/logout", auth.sign_out),
    path("auth/redeem", auth.redeem),
    path("auth/password", auth.change_password),
    path("auth/devices", auth.devices),
    path("admin/accounts", auth.overview),
    path("admin/manage", auth.manage),
]
