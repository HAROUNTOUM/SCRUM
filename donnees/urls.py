from django.urls import path

from . import timetable_views as tt
from . import views as v

urlpatterns = [
    path("", v.index, name="data_index"),
    path("lecteurs/<int:pk>/jeton/", v.reader_rotate, name="reader_rotate"),
    path("emploi-du-temps/import/", tt.timetable_import, name="timetable_import"),
    path("emploi-du-temps/modele.<str:fmt>", tt.timetable_example, name="timetable_example"),
    path("<slug:slug>/", v.entity_list, name="data_list"),
    path("<slug:slug>/nouveau/", v.entity_create, name="data_create"),
    path("<slug:slug>/<int:pk>/", v.entity_edit, name="data_edit"),
    path("<slug:slug>/<int:pk>/supprimer/", v.entity_delete, name="data_delete"),
]
