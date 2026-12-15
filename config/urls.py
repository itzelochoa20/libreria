# config/urls.py
from django.conf import settings  # nuevo
from django.conf.urls.static import static  # nuevo
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),  # cambia
    path("cuentas/", include("allauth.urls")),
    path("libros/", include("libros.urls")),
    path("ordenes/", include("ordenes.urls")),  # nuevo
    path("", include("paginas.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)  # nuevo

if "debug_toolbar" in settings.INSTALLED_APPS:  # nuevo
    from debug_toolbar.toolbar import debug_toolbar_urls  # nuevo

    urlpatterns += debug_toolbar_urls()  # nuevo
