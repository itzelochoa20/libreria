# ordenes/views.py
import logging

import stripe
from django.conf import settings
from django.contrib import messages  # reto 4.10
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.mail import send_mail
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.views.generic import ListView, TemplateView

from libros.models import Libro

from .models import Orden

logger = logging.getLogger(__name__)

# reto 4.7: con OXXO, el dinero llega días después en async_payment_succeeded
EVENTOS_DE_PAGO = {
    "checkout.session.completed",
    "checkout.session.async_payment_succeeded",
}


def cliente_stripe():
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY)


class VistaComprarLibro(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        libro = get_object_or_404(Libro, pk=pk)
        # reto 4.10: la página esconde el botón, pero la vista también lo revisa
        if libro.ordenes.filter(
            comprador=request.user, estado=Orden.Estado.PAGADA
        ).exists():
            messages.info(request, f"Ya compraste «{libro.titulo}».")
            return redirect("mis_ordenes")
        orden = Orden.objects.create(
            comprador=request.user, libro=libro, precio=libro.precio
        )
        url_exito = request.build_absolute_uri(reverse("orden_exito"))
        sesion = cliente_stripe().v1.checkout.sessions.create(
            params={
                "mode": "payment",
                "line_items": [
                    {
                        "price_data": {
                            "currency": "mxn",
                            "unit_amount": int(orden.precio * 100),
                            "product_data": {"name": libro.titulo},
                        },
                        "quantity": 1,
                    }
                ],
                "customer_email": request.user.email,
                "client_reference_id": str(orden.id),
                "success_url": url_exito + "?session_id={CHECKOUT_SESSION_ID}",
                "cancel_url": request.build_absolute_uri(libro.get_absolute_url()),
            }
        )
        orden.sesion_stripe = sesion.id
        orden.save()
        return redirect(sesion.url)


def marcar_pagada(id_sesion):
    actualizadas = Orden.objects.filter(
        sesion_stripe=id_sesion, estado=Orden.Estado.PENDIENTE
    ).update(estado=Orden.Estado.PAGADA, fecha_pago=timezone.now())
    # reto 4.7: si Stripe repite el evento, update() devuelve 0 y no se envía
    # un segundo correo.
    if actualizadas:
        orden = Orden.objects.select_related("libro", "comprador").get(
            sesion_stripe=id_sesion
        )
        enviar_confirmacion(orden)


def enviar_confirmacion(orden):  # reto 4.7
    try:
        send_mail(
            f"Confirmación de tu compra: {orden.libro.titulo}",
            f"Hola, {orden.comprador.username}:\n\n"
            f"Recibimos tu pago de ${orden.precio} por «{orden.libro.titulo}» "
            f"de {orden.libro.autor}.\n\n"
            "Gracias por comprar en la Librería.",
            None,  # usa DEFAULT_FROM_EMAIL
            [orden.comprador.email],
        )
    except Exception:
        # Si el correo falla, la orden ya está pagada: respondemos 200 a Stripe
        # de todos modos y dejamos el error en el registro.
        logger.exception("No se pudo enviar la confirmación de la orden %s", orden.id)


@csrf_exempt
@require_POST
def webhook_stripe(request):
    try:
        evento = cliente_stripe().construct_event(
            request.body,
            request.headers.get("Stripe-Signature"),
            settings.STRIPE_WEBHOOK_SECRET,
        )
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponseBadRequest()

    if evento.type in EVENTOS_DE_PAGO:  # cambia (reto 4.7)
        sesion = evento.data.object
        if sesion.payment_status == "paid":
            marcar_pagada(sesion.id)
    return HttpResponse()


class VistaOrdenExito(LoginRequiredMixin, TemplateView):
    template_name = "ordenes/exito.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["orden"] = Orden.objects.filter(
            comprador=self.request.user,
            sesion_stripe=self.request.GET.get("session_id", ""),
        ).first()
        return context


class VistaMisOrdenes(LoginRequiredMixin, ListView):
    template_name = "ordenes/mis_ordenes.html"
    context_object_name = "ordenes"

    def get_queryset(self):
        return Orden.objects.filter(comprador=self.request.user).select_related("libro")
