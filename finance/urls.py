from django.urls import path

from . import views, views_quick

urlpatterns = [
    path("transactions/", views.transactions, name="transactions"),
    path("transactions/activity/", views.activity_log, name="activity_log"),
    path("transactions/quick/", views_quick.quick_entry, name="quick_entry"),
    path("transactions/quick/confirm/", views_quick.quick_confirm, name="quick_confirm"),
    path("transactions/receipt/", views_quick.receipt_entry, name="receipt_entry"),
    path("transactions/receipt/read/", views_quick.receipt_read, name="receipt_read"),
    path("transactions/keywords/", views_quick.keywords, name="keywords"),
    path("transactions/keywords/<int:pk>/delete/", views_quick.keyword_delete, name="keyword_delete"),
    path("transactions/items/new/", views_quick.item_add, name="item_add"),
    path("transactions/items/<int:pk>/rename/", views_quick.item_rename, name="item_rename"),
    path("transactions/items/<int:pk>/delete/", views_quick.item_delete, name="item_delete"),
    path("transactions/phrases/new/", views_quick.phrase_add, name="phrase_add"),
    path("transactions/phrases/<int:pk>/delete/", views_quick.phrase_delete, name="phrase_delete"),
    path("transactions/no-receipt/", views.no_receipt, name="no_receipt"),
    path("transactions/similar/", views.similar, name="similar"),
    path("transactions/settings/", views.finance_settings, name="finance_settings"),
    path("transactions/<str:kind>/new/", views.txn_new, name="txn_new"),
    path("transactions/<str:kind>/<int:pk>/", views.txn_detail, name="txn_detail"),
    path("transactions/<str:kind>/<int:pk>/edit/", views.txn_edit, name="txn_edit"),
    path("transactions/<str:kind>/<int:pk>/receipt/", views.txn_receipt, name="txn_receipt"),
    path("transactions/<str:kind>/<int:pk>/delete/", views.txn_delete, name="txn_delete"),
]
