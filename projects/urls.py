from django.urls import path

from . import views

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("projects/", views.project_list, name="project_list"),
    path("projects/new/", views.project_new, name="project_new"),
    path("projects/<int:pk>/", views.project_detail, name="project_detail"),
    path("projects/<int:pk>/edit/", views.project_edit, name="project_edit"),
    path("projects/<int:pk>/progress/", views.project_progress, name="project_progress"),
    path("projects/<int:pk>/images/", views.image_upload, name="image_upload"),
    path("projects/<int:pk>/installments/", views.installment_add, name="installment_add"),
    path("images/<int:pk>/edit/", views.image_edit, name="image_edit"),
    path("images/<int:pk>/delete/", views.image_delete, name="image_delete"),
    path("installments/<int:pk>/edit/", views.installment_edit, name="installment_edit"),
    path("installments/<int:pk>/delete/", views.installment_delete, name="installment_delete"),
]
