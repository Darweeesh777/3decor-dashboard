from django.urls import path

from . import views, views_rooms

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("projects/", views.project_list, name="project_list"),
    path("projects/new/", views.project_new, name="project_new"),
    path("projects/<int:pk>/", views.project_detail, name="project_detail"),
    path("projects/<int:pk>/edit/", views.project_edit, name="project_edit"),
    path("projects/<int:pk>/progress/", views.project_progress, name="project_progress"),
    path("projects/<int:pk>/images/", views_rooms.image_upload, name="image_upload"),
    path("projects/<int:pk>/installments/", views.installment_add, name="installment_add"),
    path("images/<int:pk>/edit/", views_rooms.image_edit, name="image_edit"),
    path("images/<int:pk>/delete/", views_rooms.image_delete, name="image_delete"),
    path("stages/<int:pk>/status/", views.stage_status, name="stage_status"),
    path("stages/<int:pk>/dates/", views.stage_dates, name="stage_dates"),
    path("images/<int:pk>/move/", views_rooms.image_move, name="image_move"),
    path("projects/<int:pk>/rooms/", views_rooms.project_rooms, name="project_rooms"),
    path("projects/<int:pk>/rooms/new/", views_rooms.room_add, name="room_add"),
    path("rooms/<int:pk>/edit/", views_rooms.room_edit, name="room_edit"),
    path("rooms/<int:pk>/delete/", views_rooms.room_delete, name="room_delete"),
    path("installments/<int:pk>/edit/", views.installment_edit, name="installment_edit"),
    path("installments/<int:pk>/delete/", views.installment_delete, name="installment_delete"),
]
