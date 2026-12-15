# ordenes/tests.py
import hashlib
import hmac
import json
import time
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.db.models.deletion import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.http import urlencode

from libros.models import Libro, Resena  # cambia

from .models import Orden

SECRETO_DE_PRUEBA = "whsec_prueba"


def firmar(cuerpo, secreto=SECRETO_DE_PRUEBA):
    marca = int(time.time())
    firma = hmac.new(
        secreto.encode(), f"{marca}.{cuerpo}".encode(), hashlib.sha256
    ).hexdigest()
    return f"t={marca},v1={firma}"


@override_settings(STRIPE_SECRET_KEY="sk_test_prueba", STRIPE_WEBHOOK_SECRET=SECRETO_DE_PRUEBA)
class PruebasOrdenes(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lectora = get_user_model().objects.create_user(
            username="lectora", email="lectora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.libro = Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.url = reverse("comprar_libro", args=[cls.libro.pk])

    def test_comprar_requiere_sesion(self):
        respuesta = self.client.post(self.url)
        url_login = f"{reverse('account_login')}?{urlencode({'next': self.url})}"
        self.assertRedirects(respuesta, url_login)
        self.assertFalse(Orden.objects.exists())

    @patch("ordenes.views.cliente_stripe")
    def test_comprar_crea_orden_y_redirige_a_stripe(self, cliente_stripe):
        crear = cliente_stripe.return_value.v1.checkout.sessions.create
        crear.return_value = SimpleNamespace(
            id="cs_test_123", url="https://checkout.stripe.com/c/pay/cs_test_123"
        )
        self.client.force_login(self.lectora)
        respuesta = self.client.post(self.url)
        self.assertRedirects(
            respuesta, "https://checkout.stripe.com/c/pay/cs_test_123",
            fetch_redirect_response=False,
        )
        orden = Orden.objects.get()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)
        self.assertEqual(orden.sesion_stripe, "cs_test_123")
        parametros = crear.call_args.kwargs["params"]
        self.assertEqual(parametros["line_items"][0]["price_data"]["unit_amount"], 15900)
        self.assertEqual(parametros["client_reference_id"], str(orden.id))

    def crear_orden(self):
        return Orden.objects.create(
            comprador=self.lectora, libro=self.libro, precio="159.00",
            sesion_stripe="cs_test_123",
        )

    def enviar_evento(self, cuerpo, firma):
        return self.client.post(
            reverse("webhook_stripe"), cuerpo,
            content_type="application/json", headers={"Stripe-Signature": firma},
        )

    def evento_pagado(self, tipo="checkout.session.completed", estado_pago="paid"):
        return json.dumps({
            "id": "evt_prueba",
            "object": "event",
            "type": tipo,
            "data": {"object": {
                "object": "checkout.session",
                "id": "cs_test_123",
                "payment_status": estado_pago,
            }},
        })

    def test_webhook_marca_la_orden_como_pagada(self):
        orden = self.crear_orden()
        cuerpo = self.evento_pagado()
        respuesta = self.enviar_evento(cuerpo, firmar(cuerpo))
        self.assertEqual(respuesta.status_code, 200)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PAGADA)
        self.assertIsNotNone(orden.fecha_pago)

    def test_webhook_rechaza_firma_falsa(self):
        orden = self.crear_orden()
        cuerpo = self.evento_pagado()
        respuesta = self.enviar_evento(cuerpo, firmar(cuerpo, "whsec_otro"))
        self.assertEqual(respuesta.status_code, 400)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)

    def test_webhook_repetido_no_cambia_la_fecha(self):
        orden = self.crear_orden()
        cuerpo = self.evento_pagado()
        self.enviar_evento(cuerpo, firmar(cuerpo))
        orden.refresh_from_db()
        primera_fecha = orden.fecha_pago
        self.enviar_evento(cuerpo, firmar(cuerpo))
        orden.refresh_from_db()
        self.assertEqual(orden.fecha_pago, primera_fecha)

    def test_mis_compras_solo_muestra_las_propias(self):
        self.crear_orden()
        otro = get_user_model().objects.create_user(
            username="otro", email="otro@ejemplo.mx", password="Clave-segura-2026"
        )
        self.client.force_login(otro)
        respuesta = self.client.get(reverse("mis_ordenes"))
        self.assertContains(respuesta, "Todavía no has comprado ningún libro.")
        self.client.force_login(self.lectora)
        respuesta = self.client.get(reverse("mis_ordenes"))
        self.assertContains(respuesta, "Aura")

    # Pruebas extra de la lección
    def test_comprar_por_get_no_se_permite(self):
        self.client.force_login(self.lectora)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_no_se_borra_un_libro_vendido(self):
        self.crear_orden()
        with self.assertRaises(ProtectedError):
            self.libro.delete()

    def test_exito_no_marca_la_orden(self):
        orden = self.crear_orden()
        self.client.force_login(self.lectora)
        respuesta = self.client.get(reverse("orden_exito"), {"session_id": "cs_test_123"})
        self.assertContains(respuesta, "Estamos confirmando tu pago")
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)

    # reto 4.7 (1)
    def test_ya_lo_compraste(self):
        self.client.force_login(self.lectora)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, ">Comprar</button>")
        orden = self.crear_orden()
        orden.estado = Orden.Estado.PAGADA
        orden.save()
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, "Ya lo compraste")
        self.assertNotContains(respuesta, ">Comprar</button>")

    # reto 4.7 (2)
    def test_webhook_envia_un_solo_correo(self):
        self.crear_orden()
        cuerpo = self.evento_pagado()
        self.enviar_evento(cuerpo, firmar(cuerpo))
        self.enviar_evento(cuerpo, firmar(cuerpo))  # Stripe repite el evento
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["lectora@ejemplo.mx"])
        self.assertIn("Aura", mail.outbox[0].subject)
        self.assertIn("$159.00", mail.outbox[0].body)

    # reto 4.7 (3): OXXO
    def test_oxxo_pendiente_y_despues_pagada(self):
        orden = self.crear_orden()
        cuerpo = self.evento_pagado(estado_pago="unpaid")  # el lector recibe su ficha
        self.enviar_evento(cuerpo, firmar(cuerpo))
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)
        cuerpo = self.evento_pagado(tipo="checkout.session.async_payment_succeeded")
        self.assertEqual(self.enviar_evento(cuerpo, firmar(cuerpo)).status_code, 200)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PAGADA)

    def test_evento_que_no_interesa_responde_200(self):
        orden = self.crear_orden()
        cuerpo = self.evento_pagado(tipo="checkout.session.expired")
        self.assertEqual(self.enviar_evento(cuerpo, firmar(cuerpo)).status_code, 200)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)


class PruebasCancelarOrdenes(TestCase):  # reto 4.7 (4)
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.lectora = Usuario.objects.create_user(
            username="lectora", email="lectora@ejemplo.mx", password="Clave-segura-2026"
        )
        libro = Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.pendiente = Orden.objects.create(comprador=cls.lectora, libro=libro, precio="159.00")
        cls.pagada = Orden.objects.create(
            comprador=cls.lectora, libro=libro, precio="159.00", estado=Orden.Estado.PAGADA
        )
        cls.vendedora = Usuario.objects.create_user(
            username="vendedora", email="vendedora@ejemplo.mx",
            password="Clave-segura-2026", is_staff=True,
        )
        cls.vendedora.user_permissions.add(
            *Permission.objects.filter(codename__in=["view_orden", "cancelar_orden"])
        )
        cls.solo_ve = Usuario.objects.create_user(
            username="solove", email="solove@ejemplo.mx",
            password="Clave-segura-2026", is_staff=True,
        )
        cls.solo_ve.user_permissions.add(Permission.objects.get(codename="view_orden"))
        cls.url = reverse("admin:ordenes_orden_changelist")

    def cancelar(self):
        return self.client.post(
            self.url,
            {"action": "cancelar", "_selected_action": [self.pendiente.pk, self.pagada.pk]},
            follow=True,
        )

    def test_con_permiso_cancela_solo_las_pendientes(self):
        self.client.force_login(self.vendedora)
        respuesta = self.cancelar()
        self.assertContains(respuesta, "Se cancelaron 1 órdenes.")
        self.pendiente.refresh_from_db()
        self.pagada.refresh_from_db()
        self.assertEqual(self.pendiente.estado, Orden.Estado.CANCELADA)
        self.assertEqual(self.pagada.estado, Orden.Estado.PAGADA)

    def test_sin_permiso_no_ve_la_accion(self):
        self.client.force_login(self.solo_ve)
        respuesta = self.client.get(self.url)
        self.assertNotContains(respuesta, "Cancelar las órdenes pendientes")
        self.cancelar()
        self.pendiente.refresh_from_db()
        self.assertEqual(self.pendiente.estado, Orden.Estado.PENDIENTE)

    def test_mis_compras_muestra_cancelada(self):
        self.pendiente.estado = Orden.Estado.CANCELADA
        self.pendiente.save()
        self.client.force_login(self.lectora)
        respuesta = self.client.get(reverse("mis_ordenes"))
        self.assertContains(respuesta, "text-bg-danger\">Cancelada")


class PruebasRevisionDeVistas(TestCase):  # reto 4.10 (1)
    """Revisión de todas las vistas: sesión, objetos de otros y lo que solo esconde la página."""

    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.lectora = Usuario.objects.create_user(
            username="lectora", email="lectora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.otra = Usuario.objects.create_user(
            username="otra", email="otra@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.libro = Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.resena = Resena.objects.create(
            libro=cls.libro, autor=cls.lectora, calificacion=4, comentario="Breve y extraña."
        )
        cls.orden = Orden.objects.create(
            comprador=cls.lectora, libro=cls.libro, precio="159.00",
            sesion_stripe="cs_test_de_la_lectora", estado=Orden.Estado.PAGADA,
        )

    def test_las_vistas_privadas_piden_sesion(self):
        pk = self.libro.pk
        privadas = [
            ("get", reverse("mis_ordenes")),
            ("get", reverse("orden_exito")),
            ("post", reverse("comprar_libro", args=[pk])),
            ("post", reverse("nueva_resena", args=[pk])),
            ("get", reverse("nuevo_libro")),
            ("get", reverse("editar_libro", args=[pk])),
            ("get", reverse("eliminar_libro", args=[pk])),
            ("get", reverse("editar_resena", args=[self.resena.pk])),
            ("get", reverse("eliminar_resena", args=[self.resena.pk])),
        ]
        for metodo, url in privadas:
            with self.subTest(url=url):
                respuesta = getattr(self.client, metodo)(url)
                self.assertEqual(respuesta.status_code, 302)
                self.assertTrue(respuesta.url.startswith(reverse("account_login")))
        self.assertEqual(Orden.objects.count(), 1)

    def test_exito_no_muestra_la_orden_de_otra_persona(self):
        self.client.force_login(self.otra)
        respuesta = self.client.get(
            reverse("orden_exito"), {"session_id": "cs_test_de_la_lectora"}
        )
        self.assertIsNone(respuesta.context["orden"])
        self.assertNotContains(respuesta, "$159.00")

    def test_no_edita_ni_borra_la_resena_de_otra_persona(self):
        self.client.force_login(self.otra)
        datos = {"calificacion": "1", "comentario": "Cambiada."}
        url_editar = reverse("editar_resena", args=[self.resena.pk])
        self.assertEqual(self.client.post(url_editar, datos).status_code, 403)
        url_borrar = reverse("eliminar_resena", args=[self.resena.pk])
        self.assertEqual(self.client.post(url_borrar).status_code, 403)
        self.resena.refresh_from_db()
        self.assertEqual(self.resena.comentario, "Breve y extraña.")

    # El hueco que encontramos: el botón se escondía, pero la vista dejaba comprar.
    @patch("ordenes.views.cliente_stripe")
    def test_no_se_compra_dos_veces_un_libro_pagado(self, cliente_stripe):
        self.client.force_login(self.lectora)
        respuesta = self.client.post(reverse("comprar_libro", args=[self.libro.pk]))
        self.assertRedirects(respuesta, reverse("mis_ordenes"))
        self.assertEqual(Orden.objects.count(), 1)
        cliente_stripe.assert_not_called()

