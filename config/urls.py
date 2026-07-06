from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("scheduling.urls")),
]

admin.site.site_header = "Production Scheduling – Administration"
admin.site.site_title = "Production Scheduling"
admin.site.index_title = "System administration"
