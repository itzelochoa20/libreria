# config/urls.py
from django.conf import settings  # nuevo
from django.conf.urls.static import static  # nuevo
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("cuentas/", include("allauth.urls")),
    path("libros/", include("libros.urls")),
    path("ordenes/", include("ordenes.urls")),  # nuevo
    path("", include("paginas.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)  # nuevo
