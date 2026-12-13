# cuentas/admin.py
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .forms import FormularioCambioUsuario, FormularioCreacionUsuario

UsuarioPersonalizado = get_user_model()


@admin.register(UsuarioPersonalizado)
class UsuarioPersonalizadoAdmin(UserAdmin):
    add_form = FormularioCreacionUsuario
    form = FormularioCambioUsuario
    model = UsuarioPersonalizado
    list_display = ["email", "username", "fecha_nacimiento", "is_superuser"]  # reto
    # reto: mostrar el campo en las páginas de editar y de agregar usuario
    fieldsets = UserAdmin.fieldsets + (
        ("Datos adicionales", {"fields": ("fecha_nacimiento",)}),
    )
    # Se definen completos porque los de UserAdmin incluyen "usable_password",
    # que no existe en FormularioCreacionUsuario (hereda de UserCreationForm).
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "username",
                    "email",
                    "fecha_nacimiento",
                    "password1",
                    "password2",
                ),
            },
        ),
    )
