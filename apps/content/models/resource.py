import mimetypes
from copy import deepcopy

from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


def validate_file_mime(value):
    mime_type, _ = mimetypes.guess_type(value.name)
    allowed_mimes = [
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-powerpoint",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "image/png",
        "image/jpeg",
        "application/zip",
        "application/x-zip-compressed",
    ]
    if not mime_type or mime_type not in allowed_mimes:
        raise ValidationError("El tipo de archivo (MIME) no está permitido o no es válido.")


def validate_file_size(value):
    # Límite de 10MB
    limit_mb = 10
    if value.size > limit_mb * 1024 * 1024:
        raise ValidationError(f"El archivo no puede pesar más de {limit_mb}MB.")


class Resource(models.Model):
    title = models.CharField(max_length=200)
    subject = models.ForeignKey(
        "content.Subject",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resources",
        verbose_name="asignatura",
    )

    topic = models.ForeignKey(
        "content.Topic",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resources",
        verbose_name="tema",
    )

    levels = models.ManyToManyField(
        "content.Level",
        blank=True,
        related_name="resources",
        verbose_name="niveles",
    )

    related_node = models.ForeignKey(
        "content.KnowledgeNode",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="linked_resources",
        verbose_name="nodo de conocimiento vinculado directamente",
        help_text=(
            "Vínculo puntual a un nodo específico, cuando el Tema completo no es "
            "suficientemente preciso para este video. Tiene prioridad sobre el "
            "vínculo del Tema."
        ),
    )

    slug = models.SlugField(max_length=220, unique=True, blank=True, null=True)
    description = models.TextField("Descripción breve", blank=True)
    content = models.TextField("Contenido", blank=True)
    transcript = models.TextField(
        "Transcripción del video",
        blank=True,
        default="",
        help_text="Texto hablado del video (se baja aparte y se guarda aquí). "
                  "Lo usa la generación de preguntas; no se muestra al público.",
    )
    editorial_audit = models.JSONField(
        "Auditoría editorial",
        blank=True,
        default=dict,
        help_text=(
            "Estado verificable de transcripción, títulos y descripciones "
            "de la web y YouTube."
        ),
    )
    infographic_key = models.CharField(
        "clave de infografía editorial",
        max_length=320,
        blank=True,
        default="",
        help_text="Objeto privado en Railway Storage Bucket, servido por ProfeOnline.",
    )
    infographic_alt_text = models.CharField(
        "texto alternativo de infografía",
        max_length=240,
        blank=True,
        default="",
    )
    concept_image_key = models.CharField(
        "clave de imagen conceptual",
        max_length=320,
        blank=True,
        default="",
        help_text="Ilustración conceptual generada con IA y almacenada en Railway Storage Bucket.",
    )
    concept_image_alt_text = models.CharField(
        "texto alternativo de imagen conceptual",
        max_length=240,
        blank=True,
        default="",
    )
    reading_checkpoints = models.JSONField(
        "comprobaciones durante la lectura",
        blank=True,
        default=list,
        help_text=(
            "Tres preguntas formativas no calificadas, insertadas dentro de la guía "
            "sin formar parte del banco de práctica y evaluación."
        ),
    )
    file = models.FileField(
        upload_to="resources/files/",
        blank=True,
        null=True,
        verbose_name="archivo descargable",
        validators=[
            FileExtensionValidator(allowed_extensions=["pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "png", "jpg", "jpeg", "zip"]),
            validate_file_size,
            validate_file_mime,
        ]
    )
    video_url = models.URLField(
        "URL del video de YouTube",
        blank=True,
        null=True,
    )

    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    content_updated_at = models.DateTimeField(null=True, blank=True, editable=False)
    order = models.IntegerField(default=0, blank=True, verbose_name="orden manual")

    class Meta:
        ordering = ["title"]
        verbose_name = "recurso"
        verbose_name_plural = "recursos"

    def __str__(self) -> str:
        return self.title

    def get_education_level(self):
        """Nivel educativo efectivo: del tema; si no, de la asignatura; si no, ''.

        Permite asociar el nivel a una asignatura completa y que sus temas/recursos
        sin nivel propio lo hereden.
        """
        topic = self.topic
        if topic and topic.education_level:
            return topic.education_level
        subject = self.subject or getattr(topic, "subject", None)
        if subject and getattr(subject, "education_level", ""):
            return subject.education_level
        return ""

    def save(self, *args, **kwargs):
        preserve_editorial_audit = kwargs.pop("_preserve_editorial_audit", False)
        update_fields = kwargs.get("update_fields")
        public_fields = {"title", "description", "content", "video_url", "is_published", "concept_image_key", "infographic_key"}
        previous = None
        tracks_public_change = update_fields is None or bool(public_fields.intersection(update_fields))
        if self.pk and (not preserve_editorial_audit or tracks_public_change):
            previous = (
                Resource.objects.filter(pk=self.pk)
                .values("transcript", *public_fields)
                .first()
            )

        relevant_fields = public_fields if update_fields is None else public_fields.intersection(update_fields)
        public_content_changed = previous is not None and any(
            previous[field] != getattr(self, field) for field in relevant_fields
        )
        if self._state.adding or public_content_changed:
            self.content_updated_at = timezone.now()
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"content_updated_at"}

        if previous and not preserve_editorial_audit:
            audit = deepcopy(self.editorial_audit or {})
            transcript_changed = previous["transcript"] != self.transcript
            title_changed = previous["title"] != self.title
            description_changed = previous["description"] != self.description
            video_changed = previous["video_url"] != self.video_url

            if transcript_changed:
                audit.setdefault("transcript", {}).update(
                    {
                        "available": len((self.transcript or "").split()) >= 50,
                        "audited": False,
                    }
                )
                audit.setdefault("web", {}).update(
                    {"title_audited": False, "description_audited": False}
                )
                audit.setdefault("youtube", {}).update(
                    {"title_audited": False, "description_audited": False}
                )
            if title_changed:
                audit.setdefault("web", {})["title_audited"] = False
                audit.setdefault("youtube", {})["title_audited"] = False
            if description_changed:
                audit.setdefault("web", {})["description_audited"] = False
            if video_changed:
                audit.setdefault("youtube", {}).update(
                    {"title_audited": False, "description_audited": False}
                )

            if any(
                (transcript_changed, title_changed, description_changed, video_changed)
            ):
                audit["requires_reaudit"] = True
                self.editorial_audit = audit
                if update_fields is not None:
                    kwargs["update_fields"] = set(kwargs["update_fields"]) | {"editorial_audit"}

        if not self.slug:
            base_slug = slugify(self.title)
            slug = base_slug
            counter = 1

            while Resource.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1

            self.slug = slug

        super().save(*args, **kwargs)
