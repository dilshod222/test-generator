from django.urls import path
from . import miniapp, views

urlpatterns = [
    path("app/", miniapp.app),
    path("bridge.js", miniapp.bridge),
    path("session/", miniapp.session),
    path("send/", miniapp.send),
    path("webhook/", views.webhook),
    path("preview/", views.preview),
    path("generate/", views.generate),
    path("check/", views.check),
    path("tests/", views.tests),
]
