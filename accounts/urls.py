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
    path("server-users/", views.server_users),
    path("server-users/<int:user_id>/delete/", views.server_users),
    path("server-sync/", views.server_sync),
    path("api/tests/", views.remote_api_tests),
    path("api/tests/<int:test_id>/", views.remote_api_tests),
    path("api/users/", views.remote_api_users),
    path("api/users/<int:user_id>/delete/", views.remote_api_users),
]
