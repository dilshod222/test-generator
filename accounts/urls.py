from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.login_view),
    path("register/", views.register_view),
    path("logout/", views.logout_view),
    path("me/", views.me),
    path("profile/", views.profile),
    path("users/", views.users),
    path("users/<int:user_id>/delete/", views.delete_user),
]
