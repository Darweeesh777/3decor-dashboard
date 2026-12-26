from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="portal_home"),
    path("payments/", views.payments, name="portal_payments"),
    path("spending/", views.spending, name="portal_spending"),
]
