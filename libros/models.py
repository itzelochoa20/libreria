# libros/models.py
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError  # nuevo
from django.core.validators import FileExtensionValidator  # reto 4.5
from django.db import models
from django.db.models import Avg
from django.urls import reverse


TAMANO_MAXIMO_PORTADA = 2 * 1024 * 1024  # 2 MB


def validar_tamano_portada(archivo):  # nuevo
    if archivo.size > TAMANO_MAXIMO_PORTADA:
        raise ValidationError("La portada no puede pesar más de 2 MB.")


def validar_es_pdf(archivo):  # reto 4.5: revisa el contenido, no solo el nombre
    inicio = archivo.read(5)
    archivo.seek(0)
    if inicio != b"%PDF-":
        raise ValidationError("El archivo no es un PDF válido.")


class Libro(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    titulo = models.CharField("título", max_length=200)
    autor = models.CharField(max_length=200)
    precio = models.DecimalField(max_digits=6, decimal_places=2)
    portada = models.ImageField(  # nuevo
        upload_to="portadas/", blank=True, validators=[validar_tamano_portada]
    )
    muestra = models.FileField(  # reto 4.5
        "muestra (PDF)",
        upload_to="muestras/",
        blank=True,
        validators=[FileExtensionValidator(["pdf"]), validar_es_pdf],
        help_text="El primer capítulo, en PDF.",
    )

    class Meta:
        ordering = ["titulo"]

    def __str__(self):
        return self.titulo

    def get_absolute_url(self):
        return reverse("detalle_libro", args=[str(self.id)])

    def calificacion_promedio(self):
        return self.resenas.aggregate(Avg("calificacion"))["calificacion__avg"]


class Resena(models.Model):
    CALIFICACIONES = [(n, "★" * n) for n in range(1, 6)]

    libro = models.ForeignKey(Libro, on_delete=models.CASCADE, related_name="resenas")
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    calificacion = models.PositiveSmallIntegerField(
        "calificación", choices=CALIFICACIONES
    )
    comentario = models.CharField(max_length=1000)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "reseña"
        verbose_name_plural = "reseñas"
        permissions = [("moderar_resenas", "Puede moderar reseñas")]  # nuevo
        constraints = [
            models.UniqueConstraint(
                fields=["libro", "autor"], name="una_resena_por_lector"
            )
        ]

    def __str__(self):
        return self.comentario

    def get_absolute_url(self):
        return self.libro.get_absolute_url()
