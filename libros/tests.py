# libros/tests.py
import io
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission  # nuevo
from django.core.cache import cache  # nuevo
from django.core.management import call_command  # reto 4.6
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from unittest.mock import patch  # reto 4.8

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.http import urlencode
from PIL import Image

from .models import Libro, Resena
from .views import VistaBusqueda  # reto 4.8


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
        self.assertContains(respuesta, "(1 reseña)")  # nuevo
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
        self.assertEqual(Group.objects.count(), 3)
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
        ventas = Group.objects.get(name="Ventas")  # reto 4.7
        self.assertEqual(
            set(ventas.permissions.values_list("codename", flat=True)),
            {"view_orden", "cancelar_orden"},
        )


class PruebasBusqueda(TestCase):
    @classmethod
    def setUpTestData(cls):
        Libro.objects.create(titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00")
        Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.url = reverse("busqueda")

    def buscar(self, consulta, **extra):
        return self.client.get(self.url, {"q": consulta, **extra})

    def test_por_titulo_sin_acentos_ni_mayusculas(self):
        respuesta = self.buscar("PARAMO")
        self.assertContains(respuesta, "Pedro Páramo")
        self.assertNotContains(respuesta, "Aura")

    def test_por_autor(self):
        respuesta = self.buscar("fuentes")
        self.assertContains(respuesta, "Aura")
        self.assertNotContains(respuesta, "Pedro Páramo")

    def test_sin_resultados(self):
        respuesta = self.buscar("Cervantes")
        self.assertContains(respuesta, "No encontramos libros con «Cervantes»")

    def test_consulta_vacia(self):
        respuesta = self.buscar("   ")
        self.assertContains(respuesta, "Escribe parte del título o del autor")
        self.assertEqual(len(respuesta.context["libros"]), 0)

    def test_la_consulta_se_escapa(self):
        respuesta = self.buscar("<b>hola</b>")
        self.assertContains(respuesta, "&lt;b&gt;hola&lt;/b&gt;")
        self.assertNotContains(respuesta, "<b>hola</b>")

    # reto 4.8 (1): paginación que conserva la consulta
    @patch.object(VistaBusqueda, "paginate_by", 1)
    def test_paginacion_conserva_la_consulta(self):
        respuesta = self.buscar("o")  # los dos libros
        self.assertEqual(len(respuesta.context["libros"]), 1)
        self.assertContains(respuesta, "?q=o&amp;page=2")
        respuesta = self.buscar("o", page=2)
        self.assertContains(respuesta, "?q=o&amp;page=1")
        self.assertContains(respuesta, "2 de 2")

    # reto 4.8 (2): precio máximo opcional
    def test_precio_maximo(self):
        respuesta = self.buscar("o", max="170")
        self.assertContains(respuesta, "Aura")
        self.assertNotContains(respuesta, "Pedro Páramo")

    def test_precio_maximo_sin_texto(self):
        respuesta = self.buscar("", max="170")
        self.assertContains(respuesta, "Aura")
        self.assertNotContains(respuesta, "Pedro Páramo")

    def test_precio_maximo_invalido_se_ignora(self):
        for valor in ["abc", "", "-5", "NaN", "Infinity"]:
            respuesta = self.buscar("o", max=valor)
            self.assertContains(respuesta, "Aura")
            self.assertContains(respuesta, "Pedro Páramo")

    # reto 4.8 (3): también en las reseñas, sin repetir libros
    def test_busca_en_resenas_sin_repetir(self):
        libro = Libro.objects.get(titulo="Aura")
        Usuario = get_user_model()
        for nombre in ["uno", "dos"]:
            lector = Usuario.objects.create_user(
                username=nombre, email=f"{nombre}@ejemplo.mx", password="Clave-segura-2026"
            )
            Resena.objects.create(
                libro=libro, autor=lector, calificacion=5, comentario="Una novela mágica."
            )
        respuesta = self.buscar("MAGICA")
        self.assertEqual(list(respuesta.context["libros"]), [libro])
        self.assertNotContains(respuesta, "Pedro Páramo")

    # reto 4.8 (4): texto completo
    def test_texto_completo_en_cualquier_orden(self):
        Libro.objects.create(
            titulo="El laberinto de la soledad", autor="Octavio Paz", precio="249.00"
        )
        respuesta = self.buscar("soledad laberinto")
        self.assertContains(respuesta, "No encontramos libros")
        respuesta = self.buscar("soledad laberinto", modo="palabras")
        self.assertContains(respuesta, "El laberinto de la soledad")
        self.assertNotContains(respuesta, "Pedro Páramo")

    def test_texto_completo_sin_acentos(self):
        respuesta = self.buscar("paramo rulfo", modo="palabras")
        self.assertContains(respuesta, "Pedro Páramo")
        self.assertNotContains(respuesta, "Aura")


class PruebasRendimiento(TestCase):  # nuevo
    @classmethod
    def setUpTestData(cls):
        cls.libro = Libro.objects.create(
            titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00"
        )
        for n in range(5):
            lector = get_user_model().objects.create_user(
                username=f"lector{n}",
                email=f"lector{n}@ejemplo.mx",
                password="Clave-segura-2026",
            )
            Resena.objects.create(
                libro=cls.libro, autor=lector, calificacion=4, comentario="Muy bueno."
            )

    def setUp(self):
        cache.clear()

    def test_detalle_con_consultas_fijas(self):
        with self.assertNumQueries(3):
            respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, "lector4")

    def test_lista_con_promedio_en_una_consulta(self):
        with self.assertNumQueries(1):
            respuesta = self.client.get(reverse("lista_libros"))
        self.assertContains(respuesta, "★ 4.0")

    def test_la_lista_sale_de_la_cache(self):
        self.client.get(reverse("lista_libros"))
        Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        with self.assertNumQueries(0):
            respuesta = self.client.get(reverse("lista_libros"))
        self.assertNotContains(respuesta, "Aura")
        cache.clear()
        self.assertContains(self.client.get(reverse("lista_libros")), "Aura")

    # reto 4.9 (1): las estrellas en los resultados de la búsqueda
    def test_busqueda_con_estrellas_sin_consultas_de_mas(self):
        # 2 consultas: el conteo del paginador y los libros con su promedio.
        with self.assertNumQueries(2):
            respuesta = self.client.get(reverse("busqueda"), {"q": "paramo"})
        self.assertContains(respuesta, "★ 4.0")

    def test_busqueda_por_palabras_con_estrellas(self):
        with self.assertNumQueries(2):
            respuesta = self.client.get(
                reverse("busqueda"), {"q": "rulfo", "modo": "palabras"}
            )
        self.assertContains(respuesta, "★ 4.0")

    def test_buscar_por_resena_no_cambia_el_promedio(self):
        # Si el promedio usara el mismo JOIN que el filtro, saldría 1.0.
        lectora = get_user_model().objects.create_user(
            username="lectora", email="lectora@ejemplo.mx", password="Clave-segura-2026"
        )
        Resena.objects.create(
            libro=self.libro, autor=lectora, calificacion=1, comentario="Aburrido."
        )
        respuesta = self.client.get(reverse("busqueda"), {"q": "aburrido"})
        self.assertContains(respuesta, "★ 3.5")


class PruebasCacheDeLaLista(TestCase):  # reto 4.9 (2)
    """Lo que cambia la lista borra el fragmento: no hay que esperar una hora."""

    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.editora = Usuario.objects.create_user(
            username="editora", email="editora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.editora.user_permissions.add(
            *Permission.objects.filter(
                codename__in=["add_libro", "change_libro", "delete_libro"]
            )
        )
        cls.lector = Usuario.objects.create_user(
            username="lector", email="lector@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.libro = Libro.objects.create(
            titulo="Aura", autor="Carlos Fuentes", precio="159.00"
        )

    def setUp(self):
        cache.clear()
        self.client.get(reverse("lista_libros"))  # queda guardada en la caché

    def lista(self):
        return self.client.get(reverse("lista_libros"))

    def test_libro_nuevo_aparece_sin_esperar(self):
        self.client.force_login(self.editora)
        self.client.post(
            reverse("nuevo_libro"),
            {"titulo": "Balún Canán", "autor": "Rosario Castellanos", "precio": "199.00"},
        )
        self.assertContains(self.lista(), "Balún Canán")

    def test_libro_editado_se_actualiza(self):
        self.client.force_login(self.editora)
        self.client.post(
            reverse("editar_libro", args=[self.libro.pk]),
            {"titulo": "Aura", "autor": "Carlos Fuentes", "precio": "175.00"},
        )
        self.assertContains(self.lista(), "$175.00")

    def test_libro_eliminado_desaparece(self):
        self.client.force_login(self.editora)
        self.client.post(reverse("eliminar_libro", args=[self.libro.pk]))
        self.assertNotContains(self.lista(), "Carlos Fuentes")

    def test_resena_nueva_actualiza_las_estrellas(self):
        self.client.force_login(self.lector)
        self.client.post(
            reverse("nueva_resena", args=[self.libro.pk]),
            {"calificacion": "5", "comentario": "Breve y extraña."},
        )
        self.assertContains(self.lista(), "★ 5.0")
