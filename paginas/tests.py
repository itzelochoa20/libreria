# paginas/tests.py
from unittest.mock import patch  # nuevo

from django.core import mail  # nuevo
from django.test import SimpleTestCase, TestCase, override_settings  # cambia
from django.urls import resolve, reverse  # nuevo

from .views import VistaAcercaDe, VistaInicio  # nuevo


class PruebasPaginaInicio(SimpleTestCase):
    def setUp(self):  # nuevo
        url = reverse("inicio")
        self.respuesta = self.client.get(url)

    def test_url_existe_en_ubicacion_correcta(self):
        respuesta = self.client.get("/")
        self.assertEqual(respuesta.status_code, 200)

    def test_nombre_url_pagina_inicio(self):
        self.assertEqual(self.respuesta.status_code, 200)

    def test_plantilla_pagina_inicio(self):
        self.assertTemplateUsed(self.respuesta, "inicio.html")
        self.assertTemplateUsed(self.respuesta, "_base.html")

    def test_contenido_pagina_inicio(self):
        self.assertContains(self.respuesta, "Página de inicio")

    def test_html_pagina_inicio(self):
        self.assertContains(self.respuesta, "<h1>Página de inicio</h1>", html=True, count=1)
        self.assertContains(self.respuesta, "<title>Inicio</title>", html=True)

    def test_contenido_incorrecto_pagina_inicio(self):
        self.assertNotContains(self.respuesta, "Hola, ¿estás perdido?")

    def test_url_resuelve_vista_inicio(self):  # nuevo
        vista = resolve("/")
        self.assertEqual(vista.func.view_class, VistaInicio)
        self.assertEqual(vista.url_name, "inicio")


class PruebasPaginaAcercaDe(SimpleTestCase):  # nuevo
    def setUp(self):
        url = reverse("acerca_de")
        self.respuesta = self.client.get(url)

    def test_url_existe_en_ubicacion_correcta(self):
        respuesta = self.client.get("/acerca-de/")
        self.assertEqual(respuesta.status_code, 200)

    def test_plantilla_acerca_de(self):
        self.assertTemplateUsed(self.respuesta, "acerca_de.html")
        self.assertContains(self.respuesta, "<h1>Acerca de</h1>", html=True)

    def test_url_resuelve_vista_acerca_de(self):
        vista = resolve("/acerca-de/")
        self.assertEqual(vista.func.view_class, VistaAcercaDe)

    def test_archivos_estaticos(self):
        self.assertContains(self.respuesta, "bootstrap.min.css")
        self.assertContains(self.respuesta, "/static/css/base.css")
        self.assertContains(self.respuesta, "/static/js/base.js")
        self.assertContains(self.respuesta, "/static/img/logo.svg", count=2)

    def test_pie_de_pagina_tiene_anio(self):  # reto
        self.assertContains(self.respuesta, '<span id="anio"></span>', html=True)


@override_settings(ADMINS=[("Administración", "admin@ejemplo.mx")])  # nuevo
class PruebasErrores(TestCase):
    def test_pagina_404_propia(self):
        respuesta = self.client.get("/no-existe/")
        self.assertEqual(respuesta.status_code, 404)
        self.assertTemplateUsed(respuesta, "404.html")
        self.assertContains(respuesta, "No encontramos esa página", status_code=404)

    def test_error_500_muestra_pagina_y_avisa(self):
        self.client.raise_request_exception = False
        with patch.object(
            VistaInicio, "get_context_data", side_effect=RuntimeError("falla de prueba")
        ):
            respuesta = self.client.get(reverse("inicio"))
        self.assertContains(respuesta, "Algo salió mal", status_code=500)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("falla de prueba", mail.outbox[0].body)
        self.assertTrue(mail.outbox[0].subject.startswith("[Librería] ERROR"))
