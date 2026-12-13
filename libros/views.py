# libros/views.py
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,  # nuevo
    UserPassesTestMixin,
)
from django.contrib.messages.views import SuccessMessageMixin  # nuevo
from django.db.models import Avg
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.views.generic import (  # cambia
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from .forms import FormularioResena
from .models import Libro, Resena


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
        return context

    def form_valid(self, form):
        if self.libro.resenas.filter(autor=self.request.user).exists():
            form.add_error(None, "Ya escribiste una reseña de este libro.")
            return self.form_invalid(form)
        form.instance.libro = self.libro
        form.instance.autor = self.request.user
        return super().form_valid(form)


class VistaEditarResena(LoginRequiredMixin, UserPassesTestMixin, UpdateView):  # reto 4.4
    model = Resena
    form_class = FormularioResena
    template_name = "libros/editar_resena.html"

    def test_func(self):
        # Solo el autor edita. El moderador puede eliminarla, pero no editarla (reto 4.6).
        return self.get_object().autor == self.request.user


class VistaNuevoLibro(PermissionRequiredMixin, CreateView):  # cambia
    model = Libro
    fields = ["titulo", "autor", "precio", "portada", "muestra"]
    template_name = "libros/nuevo_libro.html"
    permission_required = "libros.add_libro"  # nuevo


class VistaEditarLibro(PermissionRequiredMixin, UpdateView):  # reto 4.6
    model = Libro
    fields = ["titulo", "autor", "precio", "portada", "muestra"]
    template_name = "libros/editar_libro.html"
    permission_required = "libros.change_libro"


class VistaEliminarLibro(  # reto 4.6
    PermissionRequiredMixin, SuccessMessageMixin, DeleteView
):
    model = Libro
    template_name = "libros/eliminar_libro.html"
    permission_required = "libros.delete_libro"
    success_url = reverse_lazy("lista_libros")
    success_message = "Se eliminó el libro."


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
