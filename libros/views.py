# libros/views.py
import unicodedata  # reto 4.8
from decimal import Decimal, InvalidOperation  # reto 4.8

from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,  # nuevo
    UserPassesTestMixin,
)
from django.contrib.messages.views import SuccessMessageMixin  # nuevo
from django.contrib.postgres.search import (  # reto 4.8
    SearchQuery,
    SearchRank,
    SearchVector,
)
from django.core.cache import cache  # reto 4.9
from django.core.cache.utils import make_template_fragment_key  # reto 4.9
from django.db.models import Avg, Count, F, Func, OuterRef, Q, Subquery  # cambia
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.views.generic import (  # cambia
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from ordenes.models import Orden  # reto 4.7

from .forms import FormularioResena
from .models import Libro, Resena


def datos_de_resenas(libro):  # nuevo
    return {
        "resenas": libro.resenas.select_related("autor"),
        "estadisticas": libro.resenas.aggregate(
            promedio=Avg("calificacion"), total=Count("id")
        ),
    }


def borrar_cache_lista():  # reto 4.9: la lista se actualiza sin esperar
    cache.delete(make_template_fragment_key("lista_libros"))


def con_promedio(libros):  # reto 4.9: las estrellas en la búsqueda
    """Agrega el promedio de cada libro en la misma consulta.

    Con una subconsulta y no con Avg("resenas__calificacion"): la búsqueda ya
    filtra por las reseñas, y ese JOIN cambiaría el promedio.
    """
    promedio = (
        Resena.objects.filter(libro=OuterRef("pk"))
        .order_by()
        .values("libro")
        .annotate(promedio=Avg("calificacion"))
        .values("promedio")
    )
    return libros.annotate(promedio=Subquery(promedio))


class VistaListaLibros(ListView):
    model = Libro
    context_object_name = "libros"
    template_name = "libros/lista_libros.html"

    def get_queryset(self):  # reto 4.4: promedio en una sola consulta
        # order_by es necesario: Meta.ordering no se aplica a consultas agrupadas.
        return Libro.objects.annotate(promedio=Avg("resenas__calificacion")).order_by(
            "titulo"
        )


class VistaDetalleLibro(DetailView):
    model = Libro
    context_object_name = "libro"
    template_name = "libros/detalle_libro.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["ya_reseno"] = (
            self.request.user.is_authenticated
            and self.object.resenas.filter(autor=self.request.user).exists()
        )
        context["form"] = FormularioResena()
        context.update(datos_de_resenas(self.object))  # nuevo
        context["ya_compro"] = (  # reto 4.7
            self.request.user.is_authenticated
            and self.object.ordenes.filter(
                comprador=self.request.user, estado=Orden.Estado.PAGADA
            ).exists()
        )
        return context


class VistaNuevaResena(LoginRequiredMixin, CreateView):
    model = Resena
    form_class = FormularioResena
    template_name = "libros/detalle_libro.html"
    http_method_names = ["post"]

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.libro = get_object_or_404(Libro, pk=kwargs["pk"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["libro"] = self.libro
        context.update(datos_de_resenas(self.libro))  # nuevo
        return context

    def form_valid(self, form):
        if self.libro.resenas.filter(autor=self.request.user).exists():
            form.add_error(None, "Ya escribiste una reseña de este libro.")
            return self.form_invalid(form)
        form.instance.libro = self.libro
        form.instance.autor = self.request.user
        respuesta = super().form_valid(form)
        borrar_cache_lista()  # reto 4.9: el promedio cambió
        return respuesta


class VistaEditarResena(LoginRequiredMixin, UserPassesTestMixin, UpdateView):  # reto 4.4
    model = Resena
    form_class = FormularioResena
    template_name = "libros/editar_resena.html"

    def test_func(self):
        # Solo el autor edita. El moderador puede eliminarla, pero no editarla (reto 4.6).
        return self.get_object().autor == self.request.user

    def form_valid(self, form):  # reto 4.9: la calificación cambia el promedio
        respuesta = super().form_valid(form)
        borrar_cache_lista()
        return respuesta


class VistaNuevoLibro(PermissionRequiredMixin, CreateView):  # cambia
    model = Libro
    fields = ["titulo", "autor", "precio", "portada", "muestra"]
    template_name = "libros/nuevo_libro.html"
    permission_required = "libros.add_libro"  # nuevo

    def form_valid(self, form):  # reto 4.9: el libro nuevo aparece sin esperar
        respuesta = super().form_valid(form)
        borrar_cache_lista()
        return respuesta


class VistaEditarLibro(PermissionRequiredMixin, UpdateView):  # reto 4.6
    model = Libro
    fields = ["titulo", "autor", "precio", "portada", "muestra"]
    template_name = "libros/editar_libro.html"
    permission_required = "libros.change_libro"

    def form_valid(self, form):  # reto 4.9
        respuesta = super().form_valid(form)
        borrar_cache_lista()
        return respuesta


class VistaEliminarLibro(  # reto 4.6
    PermissionRequiredMixin, SuccessMessageMixin, DeleteView
):
    model = Libro
    template_name = "libros/eliminar_libro.html"
    permission_required = "libros.delete_libro"
    success_url = reverse_lazy("lista_libros")
    success_message = "Se eliminó el libro."

    def form_valid(self, form):  # reto 4.9
        respuesta = super().form_valid(form)
        borrar_cache_lista()
        return respuesta


class VistaEliminarResena(  # nuevo
    LoginRequiredMixin, UserPassesTestMixin, SuccessMessageMixin, DeleteView
):
    model = Resena
    template_name = "libros/eliminar_resena.html"
    success_message = "Se eliminó la reseña."

    def test_func(self):
        usuario = self.request.user
        return self.get_object().autor == usuario or usuario.has_perm(
            "libros.moderar_resenas"
        )

    def get_success_url(self):
        return self.object.libro.get_absolute_url()

    def form_valid(self, form):  # reto 4.9
        respuesta = super().form_valid(form)
        borrar_cache_lista()
        return respuesta


def leer_precio(texto):  # reto 4.8
    """Convierte ?max= en Decimal; si no es un número válido, devuelve None."""
    try:
        precio = Decimal(texto)
    except InvalidOperation:
        return None
    if not precio.is_finite() or precio < 0:
        return None
    return precio


def sin_acentos(texto):  # reto 4.8
    descompuesto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def busqueda_texto_completo(consulta):  # reto 4.8
    vector = SearchVector(
        Func(F("titulo"), function="unaccent"), weight="A", config="spanish"
    ) + SearchVector(Func(F("autor"), function="unaccent"), weight="B", config="spanish")
    busqueda = SearchQuery(sin_acentos(consulta), config="spanish")
    return (
        Libro.objects.annotate(documento=vector)
        .filter(documento=busqueda)
        .annotate(rango=SearchRank(F("documento"), busqueda))
        .order_by("-rango", "titulo")
    )


class VistaBusqueda(ListView):  # nuevo
    context_object_name = "libros"
    template_name = "libros/busqueda.html"
    paginate_by = 10  # reto 4.8

    def get_queryset(self):
        self.consulta = self.request.GET.get("q", "").strip()
        self.precio_maximo = leer_precio(self.request.GET.get("max", ""))  # reto
        self.por_palabras = self.request.GET.get("modo") == "palabras"  # reto
        if not self.consulta and self.precio_maximo is None:
            return Libro.objects.none()
        if not self.consulta:
            libros = Libro.objects.all()
        elif self.por_palabras:
            libros = busqueda_texto_completo(self.consulta)
        else:
            libros = Libro.objects.filter(
                Q(titulo__unaccent__icontains=self.consulta)  # cambia
                | Q(autor__unaccent__icontains=self.consulta)  # cambia
                | Q(resenas__comentario__unaccent__icontains=self.consulta)  # reto
            ).distinct()  # reto: un libro con varias reseñas saldría repetido
        if self.precio_maximo is not None:
            libros = libros.filter(precio__lte=self.precio_maximo)
        return con_promedio(libros)  # reto 4.9

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["consulta"] = self.consulta
        context["precio_maximo"] = self.precio_maximo
        context["por_palabras"] = self.por_palabras
        return context
