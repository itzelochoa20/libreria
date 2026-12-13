# libros/admin.py
from django.contrib import admin
from django.utils.html import format_html

from .models import Libro, Resena


class ResenaInline(admin.TabularInline):
    model = Resena
    extra = 0
    readonly_fields = ["fecha"]  # reto 4.4


@admin.register(Libro)
class LibroAdmin(admin.ModelAdmin):
    list_display = ["miniatura", "titulo", "autor", "precio"]  # reto 4.5
    list_display_links = ["miniatura", "titulo"]
    search_fields = ["titulo", "autor"]  # reto 4.4
    inlines = [ResenaInline]

    @admin.display(description="Portada")
    def miniatura(self, obj):  # reto 4.5
        if obj.portada:
            return format_html('<img src="{}" width="30">', obj.portada.url)
        return "—"
