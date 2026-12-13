# libros/urls.py
from django.urls import path

from .views import (
    VistaBusqueda,  # nuevo
    VistaDetalleLibro,
    VistaEditarLibro,
    VistaEditarResena,
    VistaEliminarLibro,
    VistaEliminarResena,  # nuevo
    VistaListaLibros,
    VistaNuevaResena,
    VistaNuevoLibro,
)

urlpatterns = [
    path("", VistaListaLibros.as_view(), name="lista_libros"),
    path("nuevo/", VistaNuevoLibro.as_view(), name="nuevo_libro"),
    path("buscar/", VistaBusqueda.as_view(), name="busqueda"),  # nuevo
    path("<uuid:pk>/", VistaDetalleLibro.as_view(), name="detalle_libro"),
    path("<uuid:pk>/editar/", VistaEditarLibro.as_view(), name="editar_libro"),  # reto
    path("<uuid:pk>/eliminar/", VistaEliminarLibro.as_view(), name="eliminar_libro"),  # reto
    path("<uuid:pk>/resena/", VistaNuevaResena.as_view(), name="nueva_resena"),
    path(  # reto 4.4
        "resenas/<int:pk>/editar/", VistaEditarResena.as_view(), name="editar_resena"
    ),
    path(  # nuevo
        "resenas/<int:pk>/eliminar/",
        VistaEliminarResena.as_view(),
        name="eliminar_resena",
    ),
]
