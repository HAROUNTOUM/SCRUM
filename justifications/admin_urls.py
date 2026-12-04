from django.urls import path

from . import admin_views as v

urlpatterns = [
    path("", v.queue, name="justif_queue"),
    path("<int:pk>/", v.detail, name="justif_detail"),
    path("<int:pk>/document/", v.document, name="justif_document"),
]
