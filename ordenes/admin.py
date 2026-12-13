# ordenes/admin.py
from django.contrib import admin, messages

from .models import Orden


@admin.register(Orden)
class OrdenAdmin(admin.ModelAdmin):
    list_display = ["libro", "comprador", "precio", "estado", "creada"]
    list_filter = ["estado"]
    readonly_fields = ["sesion_stripe", "fecha_pago"]
    actions = ["cancelar"]  # reto 4.7

    @admin.action(
        description="Cancelar las órdenes pendientes seleccionadas",
        permissions=["cancelar"],
    )
    def cancelar(self, request, queryset):  # reto 4.7
        # Solo las pendientes: una orden pagada necesita un reembolso en Stripe.
        canceladas = queryset.filter(estado=Orden.Estado.PENDIENTE).update(
            estado=Orden.Estado.CANCELADA
        )
        omitidas = queryset.count() - canceladas
        self.message_user(request, f"Se cancelaron {canceladas} órdenes.")
        if omitidas:
            self.message_user(
                request,
                f"{omitidas} no estaban pendientes y no se cancelaron.",
                messages.WARNING,
            )

    def has_cancelar_permission(self, request):  # reto 4.7
        return request.user.has_perm("ordenes.cancelar_orden")
