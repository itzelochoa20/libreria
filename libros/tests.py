# libros/tests.py
import io
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission  # nuevo
from django.core.management import call_command  # reto 4.6
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.http import urlencode
from PIL import Image

from .models import Libro, Resena


class PruebasLibros(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lectora = get_user_model().objects.create_user(
            username="lectora", email="lectora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.libro = Libro.objects.create(
            titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00"
        )
        cls.resena = Resena.objects.create(
            libro=cls.libro,
            autor=cls.lectora,
            calificacion=5,
            comentario="Una obra maestra.",
        )

    def test_libro(self):
        self.assertEqual(str(self.libro), "Pedro Páramo")
        self.assertEqual(self.libro.autor, "Juan Rulfo")
        self.assertEqual(str(self.libro.precio), "189.00")
        self.assertEqual(self.libro.calificacion_promedio(), 5)

    def test_lista_libros(self):
        respuesta = self.client.get(reverse("lista_libros"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Pedro Páramo")
        self.assertTemplateUsed(respuesta, "libros/lista_libros.html")

    def test_lista_muestra_promedio(self):  # reto 4.4
        respuesta = self.client.get(reverse("lista_libros"))
        self.assertContains(respuesta, "★ 5.0")
        self.assertEqual(respuesta.context["libros"][0].promedio, 5)

    def test_lista_en_orden_alfabetico(self):  # reto 4.4: annotate no debe romper el orden
        Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        respuesta = self.client.get(reverse("lista_libros"))
        titulos = [libro.titulo for libro in respuesta.context["libros"]]
        self.assertEqual(titulos, ["Aura", "Pedro Páramo"])

    def test_detalle_libro(self):
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Juan Rulfo")
        self.assertContains(respuesta, "Una obra maestra.")
        self.assertContains(respuesta, "Inicia sesión")
        self.assertTemplateUsed(respuesta, "libros/detalle_libro.html")

    def test_libro_inexistente(self):
        respuesta = self.client.get("/libros/12345678-1234-1234-1234-123456789012/")
        self.assertEqual(respuesta.status_code, 404)

    def test_restriccion_en_la_base_de_datos(self):  # reto 4.4
        with self.assertRaises(IntegrityError):
            Resena.objects.create(
                libro=self.libro,
                autor=self.lectora,
                calificacion=1,
                comentario="Segunda reseña del mismo lector.",
            )


class PruebasResenas(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lector = get_user_model().objects.create_user(
            username="lector", email="lector@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.libro = Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.url = reverse("nueva_resena", args=[cls.libro.pk])
        cls.datos = {"calificacion": "4", "comentario": "Breve y extraña."}

    def test_sin_sesion_redirige_al_login(self):
        respuesta = self.client.post(self.url, self.datos)
        url_login = f"{reverse('account_login')}?{urlencode({'next': self.url})}"
        self.assertRedirects(respuesta, url_login)
        self.assertEqual(Resena.objects.count(), 0)

    def test_publicar_resena(self):
        self.client.force_login(self.lector)
        respuesta = self.client.post(self.url, self.datos)
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        resena = Resena.objects.get()
        self.assertEqual(resena.autor, self.lector)
        self.assertEqual(resena.libro, self.libro)
        self.assertEqual(resena.calificacion, 4)

    def test_solo_una_resena_por_lector(self):
        self.client.force_login(self.lector)
        self.client.post(self.url, self.datos)
        respuesta = self.client.post(self.url, self.datos)
        self.assertContains(respuesta, "Ya escribiste una reseña de este libro.")
        self.assertEqual(Resena.objects.count(), 1)

    def test_get_no_permitido(self):
        self.client.force_login(self.lector)
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 405)


class PruebasEditarResena(TestCase):  # reto 4.4
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.autora = Usuario.objects.create_user(
            username="autora", email="autora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.otro = Usuario.objects.create_user(
            username="otro", email="otro@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.libro = Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.resena = Resena.objects.create(
            libro=cls.libro, autor=cls.autora, calificacion=3, comentario="Regular."
        )
        cls.url = reverse("editar_resena", args=[cls.resena.pk])

    def test_la_autora_edita_su_resena(self):
        self.client.force_login(self.autora)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, self.url)
        respuesta = self.client.post(
            self.url, {"calificacion": "5", "comentario": "Mejor de lo que pensé."}
        )
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.resena.refresh_from_db()
        self.assertEqual(self.resena.calificacion, 5)
        self.assertEqual(self.resena.comentario, "Mejor de lo que pensé.")

    def test_otro_lector_no_edita(self):
        self.client.force_login(self.otro)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta, self.url)
        respuesta = self.client.post(self.url, {"calificacion": "1", "comentario": "Hackeo."})
        self.assertEqual(respuesta.status_code, 403)
        self.resena.refresh_from_db()
        self.assertEqual(self.resena.comentario, "Regular.")


MEDIA_DE_PRUEBA = tempfile.mkdtemp()


def imagen_de_prueba(nombre="portada.jpg"):
    archivo = io.BytesIO()
    Image.new("RGB", (40, 60), "brown").save(archivo, "JPEG")
    return SimpleUploadedFile(nombre, archivo.getvalue(), content_type="image/jpeg")


@override_settings(MEDIA_ROOT=MEDIA_DE_PRUEBA)
class PruebasPortadas(TestCase):
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.empleada = Usuario.objects.create_user(  # cambia
            username="empleada", email="empleada@ejemplo.mx", password="Clave-segura-2026"
        )
        catalogo = Group.objects.create(name="Catálogo")  # nuevo
        catalogo.permissions.add(  # nuevo (change_libro, para el reto de editar)
            *Permission.objects.filter(codename__in=["add_libro", "change_libro"])
        )
        cls.empleada.groups.add(catalogo)  # nuevo
        cls.lector = Usuario.objects.create_user(
            username="lector", email="lector@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.url = reverse("nuevo_libro")
        cls.datos = {"titulo": "Balún Canán", "autor": "Rosario Castellanos", "precio": "199.00"}

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_DE_PRUEBA, ignore_errors=True)

    def test_sin_permiso_no_agrega_libros(self):  # cambia el nombre
        self.client.force_login(self.lector)
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 403)

    def test_agregar_libro_con_portada(self):
        self.client.force_login(self.empleada)
        respuesta = self.client.post(self.url, {**self.datos, "portada": imagen_de_prueba()})
        libro = Libro.objects.get(titulo="Balún Canán")
        self.assertRedirects(respuesta, libro.get_absolute_url())
        self.assertTrue(libro.portada.name.startswith("portadas/"))
        respuesta = self.client.get(libro.get_absolute_url())
        self.assertContains(respuesta, libro.portada.url)

    def test_rechaza_archivo_que_no_es_imagen(self):
        self.client.force_login(self.empleada)
        falsa = SimpleUploadedFile("falsa.jpg", b"esto no es una imagen", content_type="image/jpeg")
        respuesta = self.client.post(self.url, {**self.datos, "portada": falsa})
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Libro.objects.exists())

    def test_rechaza_portada_muy_grande(self):
        self.client.force_login(self.empleada)
        archivo = io.BytesIO()
        ruido = Image.frombytes("RGB", (1000, 1000), os.urandom(1000 * 1000 * 3))
        ruido.save(archivo, "PNG")
        grande = SimpleUploadedFile("grande.png", archivo.getvalue(), content_type="image/png")
        respuesta = self.client.post(self.url, {**self.datos, "portada": grande})
        self.assertContains(respuesta, "La portada no puede pesar más de 2 MB.")

    def test_libro_sin_portada_usa_imagen_generica(self):  # reto 4.5
        libro = Libro.objects.create(**self.datos)
        respuesta = self.client.get(libro.get_absolute_url())
        self.assertContains(respuesta, "/static/img/sin-portada.svg")
        respuesta = self.client.get(reverse("lista_libros"))
        self.assertContains(respuesta, "/static/img/sin-portada.svg")

    def test_muestra_acepta_pdf(self):  # reto 4.5
        self.client.force_login(self.empleada)
        pdf = SimpleUploadedFile("capitulo.pdf", b"%PDF-1.4 contenido", content_type="application/pdf")
        self.client.post(self.url, {**self.datos, "muestra": pdf})
        libro = Libro.objects.get()
        self.assertTrue(libro.muestra.name.startswith("muestras/"))
        respuesta = self.client.get(libro.get_absolute_url())
        self.assertContains(respuesta, "Leer el primer capítulo (PDF)")

    def test_muestra_rechaza_otra_extension(self):  # reto 4.5
        self.client.force_login(self.empleada)
        doc = SimpleUploadedFile("capitulo.docx", b"%PDF-1.4", content_type="application/pdf")
        respuesta = self.client.post(self.url, {**self.datos, "muestra": doc})
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Libro.objects.exists())

    def test_muestra_rechaza_pdf_falso(self):  # reto 4.5: la extensión no basta
        self.client.force_login(self.empleada)
        falso = SimpleUploadedFile("capitulo.pdf", b"no soy un pdf", content_type="application/pdf")
        respuesta = self.client.post(self.url, {**self.datos, "muestra": falso})
        self.assertContains(respuesta, "El archivo no es un PDF válido.")
        self.assertFalse(Libro.objects.exists())

    def test_editar_libro_conserva_archivo_anterior(self):  # reto 4.5
        self.client.force_login(self.empleada)
        self.client.post(self.url, {**self.datos, "portada": imagen_de_prueba("vieja.jpg")})
        libro = Libro.objects.get()
        ruta_vieja = libro.portada.path
        respuesta = self.client.post(
            reverse("editar_libro", args=[libro.pk]),
            {**self.datos, "precio": "209.00", "portada": imagen_de_prueba("nueva.jpg")},
        )
        self.assertRedirects(respuesta, libro.get_absolute_url())
        libro.refresh_from_db()
        self.assertEqual(str(libro.precio), "209.00")
        self.assertIn("nueva", libro.portada.name)
        self.assertTrue(os.path.exists(ruta_vieja))  # Django no borra la portada anterior


class PruebasPermisos(TestCase):
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.autora = Usuario.objects.create_user(
            username="autora", email="autora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.otro = Usuario.objects.create_user(
            username="otro", email="otro@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.moderadora = Usuario.objects.create_user(
            username="moderadora", email="moderadora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.moderadora.user_permissions.add(
            Permission.objects.get(codename="moderar_resenas")
        )
        cls.libro = Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.resena = Resena.objects.create(
            libro=cls.libro, autor=cls.autora, calificacion=4, comentario="Breve y extraña."
        )
        cls.url = reverse("eliminar_resena", args=[cls.resena.pk])

    def test_anonimo_va_al_login(self):
        respuesta = self.client.get(reverse("nuevo_libro"))
        url_login = f"{reverse('account_login')}?{urlencode({'next': reverse('nuevo_libro')})}"
        self.assertRedirects(respuesta, url_login)

    def test_permiso_propio(self):
        self.assertTrue(self.moderadora.has_perm("libros.moderar_resenas"))
        self.assertFalse(self.otro.has_perm("libros.moderar_resenas"))

    def test_otro_lector_no_ve_ni_puede_eliminar(self):
        self.client.force_login(self.otro)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta, self.url)
        respuesta = self.client.post(self.url)
        self.assertEqual(respuesta.status_code, 403)
        self.assertTemplateUsed(respuesta, "403.html")
        self.assertTrue(Resena.objects.exists())

    def test_la_autora_elimina_su_resena(self):
        self.client.force_login(self.autora)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, self.url)
        respuesta = self.client.post(self.url, follow=True)
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.assertContains(respuesta, "Se eliminó la reseña.")
        self.assertFalse(Resena.objects.exists())

    def test_la_moderadora_elimina_cualquier_resena(self):
        self.client.force_login(self.moderadora)
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "Breve y extraña.")
        self.client.post(self.url)
        self.assertFalse(Resena.objects.exists())

    # reto 4.6 (3): el autor edita; el moderador solo elimina; otro lector, nada
    def test_editar_resena_autora_si(self):
        self.client.force_login(self.autora)
        url = reverse("editar_resena", args=[self.resena.pk])
        respuesta = self.client.post(url, {"calificacion": "5", "comentario": "Cambié de opinión."})
        self.assertRedirects(respuesta, self.libro.get_absolute_url())

    def test_editar_resena_moderadora_no(self):
        self.client.force_login(self.moderadora)
        url = reverse("editar_resena", args=[self.resena.pk])
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta, url)
        self.assertContains(respuesta, self.url)
        respuesta = self.client.post(url, {"calificacion": "1", "comentario": "Editada."})
        self.assertEqual(respuesta.status_code, 403)

    def test_editar_resena_otro_no(self):
        self.client.force_login(self.otro)
        url = reverse("editar_resena", args=[self.resena.pk])
        respuesta = self.client.post(url, {"calificacion": "1", "comentario": "Editada."})
        self.assertEqual(respuesta.status_code, 403)
        self.resena.refresh_from_db()
        self.assertEqual(self.resena.comentario, "Breve y extraña.")


class PruebasAdministrarLibros(TestCase):  # reto 4.6 (1) y (2)
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.lector = Usuario.objects.create_user(
            username="lector", email="lector@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.editora = Usuario.objects.create_user(
            username="editora", email="editora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.editora.user_permissions.add(
            *Permission.objects.filter(codename__in=["change_libro", "delete_libro"])
        )
        cls.libro = Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        Resena.objects.create(
            libro=cls.libro, autor=cls.lector, calificacion=4, comentario="Breve y extraña."
        )
        cls.datos = {"titulo": "Aura", "autor": "Carlos Fuentes", "precio": "169.00"}

    def test_botones_solo_con_permiso(self):
        self.client.force_login(self.lector)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta, reverse("editar_libro", args=[self.libro.pk]))
        self.assertNotContains(respuesta, reverse("eliminar_libro", args=[self.libro.pk]))
        self.client.force_login(self.editora)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, reverse("editar_libro", args=[self.libro.pk]))
        self.assertContains(respuesta, reverse("eliminar_libro", args=[self.libro.pk]))

    def test_editar_libro_con_permiso(self):
        self.client.force_login(self.editora)
        self.client.post(reverse("editar_libro", args=[self.libro.pk]), self.datos)
        self.libro.refresh_from_db()
        self.assertEqual(str(self.libro.precio), "169.00")

    def test_editar_libro_sin_permiso(self):
        self.client.force_login(self.lector)
        respuesta = self.client.post(reverse("editar_libro", args=[self.libro.pk]), self.datos)
        self.assertEqual(respuesta.status_code, 403)

    def test_eliminar_libro_borra_sus_resenas(self):
        self.client.force_login(self.editora)
        respuesta = self.client.get(reverse("eliminar_libro", args=[self.libro.pk]))
        self.assertContains(respuesta, "También se eliminarán sus 1 reseña.")
        respuesta = self.client.post(reverse("eliminar_libro", args=[self.libro.pk]), follow=True)
        self.assertRedirects(respuesta, reverse("lista_libros"))
        self.assertContains(respuesta, "Se eliminó el libro.")
        self.assertFalse(Libro.objects.exists())
        self.assertFalse(Resena.objects.exists())  # on_delete=CASCADE

    def test_eliminar_libro_sin_permiso(self):
        self.client.force_login(self.lector)
        respuesta = self.client.post(reverse("eliminar_libro", args=[self.libro.pk]))
        self.assertEqual(respuesta.status_code, 403)
        self.assertTrue(Libro.objects.exists())


class PruebasComandoCrearGrupos(TestCase):  # reto 4.6 (4)
    def test_crea_grupos_y_se_puede_repetir(self):
        call_command("crear_grupos", stdout=io.StringIO())
        call_command("crear_grupos", stdout=io.StringIO())
        self.assertEqual(Group.objects.count(), 2)
        catalogo = Group.objects.get(name="Catálogo")
        self.assertEqual(
            set(catalogo.permissions.values_list("codename", flat=True)),
            {"add_libro", "change_libro", "delete_libro", "view_libro"},
        )
        moderacion = Group.objects.get(name="Moderación")
        self.assertEqual(
            list(moderacion.permissions.values_list("codename", flat=True)),
            ["moderar_resenas"],
        )
