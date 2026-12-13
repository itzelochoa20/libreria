# paginas/views.py
from django.views.generic import TemplateView


class VistaInicio(TemplateView):
    template_name = "inicio.html"


class VistaAcercaDe(TemplateView):  # nuevo
    template_name = "acerca_de.html"
