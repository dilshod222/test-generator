from django.urls import path
from . import views

urlpatterns = [
    path("app/", views.app),
    path("webhook/", views.webhook),
    path("preview/", views.preview),
    path("generate/", views.generate),
    path("check/", views.check),
    path("tests/", views.tests),
]
