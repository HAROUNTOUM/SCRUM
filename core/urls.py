from django.urls import path

from . import views

urlpatterns = [
    path("", views.notifications, name="notifications"),
    path("tout-lu/", views.notifications_read_all, name="notifications_read_all"),
    path("<int:pk>/lu/", views.notification_read, name="notification_read"),
]
