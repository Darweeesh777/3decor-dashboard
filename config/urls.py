from django.urls import include, path

from accounts import views as account_views
from projects import views as project_views

urlpatterns = [
    path("", account_views.home, name="home"),
    path("", include("accounts.urls")),
    path("", include("projects.urls")),
    path("", include("finance.urls")),
    path("me/", include("portal.urls")),
    path("files/<path:path>", project_views.protected_file, name="protected_file"),
]

handler403 = "accounts.views.error_403"
handler404 = "accounts.views.error_404"
