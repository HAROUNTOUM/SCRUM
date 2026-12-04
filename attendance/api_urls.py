from django.urls import path

from . import api

urlpatterns = [
    path("scan/", api.scan, name="api_scan"),
]
