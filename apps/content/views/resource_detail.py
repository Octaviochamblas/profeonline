import logging
import re

from django.http import FileResponse, Http404, StreamingHttpResponse
from django.views.decorators.http import require_GET
from django.views.generic import DetailView

from apps.content.models import Question, Resource, ResourceView
from apps.content.services.editorial_asset_service import (
    get_concept_image_object,
    get_infographic_object,
)
from apps.content.services.evaluation_service import get_resource_mastery
from apps.content.services.progress_service import get_resource_progress
from apps.content.views._seo import (
    article_schema,
    breadcrumb_schema,
    build_breadcrumbs,
    canonical_url,
    resource_seo_title,
    seo_description,
    video_schema,
)

logger = logging.getLogger(__name__)


def _asset_cache_control(request):
    if request.GET.get("v"):
        return "public, max-age=31536000, immutable"
    return "no-cache, must-revalidate"


def infographic_response(resource, request):
    try:
        asset = get_infographic_object(resource)
    except Exception:
        logger.exception("No se pudo recuperar la infografia del recurso %s", resource.id)
        return StreamingHttpResponse(
            status=503,
            headers={"X-ProfeOnline-Infographic": "storage-error"},
        )
    if asset is None:
        raise Http404("Infografia no disponible")
    response = StreamingHttpResponse(
        asset["Body"].iter_chunks(),
        content_type=asset.get("ContentType", "image/png"),
    )
    response["Cache-Control"] = _asset_cache_control(request)
    if asset.get("ContentLength") is not None:
        response["Content-Length"] = str(asset["ContentLength"])
    return response


def concept_image_response(resource, request):
    try:
        asset = get_concept_image_object(resource)
    except Exception:
        logger.exception("No se pudo recuperar la imagen conceptual del recurso %s", resource.id)
        return StreamingHttpResponse(
            status=503,
            headers={"X-ProfeOnline-Concept-Image": "storage-error"},
        )
    if asset is None:
        raise Http404("Imagen conceptual no disponible")
    response = StreamingHttpResponse(
        asset["Body"].iter_chunks(),
        content_type=asset.get("ContentType", "image/png"),
    )
    response["Cache-Control"] = _asset_cache_control(request)
    if asset.get("ContentLength") is not None:
        response["Content-Length"] = str(asset["ContentLength"])
    return response


def get_youtube_id(url):
    if not url:
        return None
    regex = r'(?:youtube\.com\/(?:[^\/]+\/.+\/|(?:v|e(?:mbed)?)\/|.*[?&]v=)|youtu\.be\/)([^"&?\/\s]{11})'
    match = re.search(regex, url)
    return match.group(1) if match else None


class ResourceDetailView(DetailView):
    model = Resource
    template_name = "pages/resource_detail.html"
    context_object_name = "resource"

    def get(self, request, *args, **kwargs):
        if request.GET.get("asset") == "file":
            self.object = self.get_object()
            if not self.object.file:
                raise Http404("Archivo no disponible")
            try:
                source = self.object.file.open("rb")
            except FileNotFoundError as exc:
                raise Http404("Archivo no disponible") from exc
            response = FileResponse(source, as_attachment=True)
            if not self.object.is_published:
                response["Cache-Control"] = "private, no-store"
            return response
        if request.GET.get("asset") == "infographic":
            self.object = self.get_object()
            return infographic_response(self.object, request)
        if request.GET.get("asset") == "concept":
            self.object = self.get_object()
            return concept_image_response(self.object, request)
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            "subject",
            "topic",
            "topic__subject",
        ).prefetch_related(
            "levels",
        )

        if self.request.user.is_authenticated and self.request.user.is_superuser:
            return queryset

        return queryset.filter(is_published=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        resource = self.object
        context["youtube_id"] = get_youtube_id(resource.video_url)
        context["seo_title"] = resource_seo_title(resource.title)
        context["seo_description"] = seo_description(resource.description, f"Estudia {resource.title} en ProfeOnline con recursos educativos gratuitos.")
        breadcrumb_items = []
        subject = resource.subject
        topic = resource.topic
        if subject and (subject.is_active or self.request.user.is_superuser):
            breadcrumb_items.append(
                (subject.name, "content:subject_detail", {"slug": subject.slug})
            )
        if topic and (topic.is_active or self.request.user.is_superuser):
            breadcrumb_items.append(
                (topic.name, "content:topic_detail", {"slug": topic.slug})
            )
        breadcrumb_items.append((resource.title, None, None))
        breadcrumbs = build_breadcrumbs(self.request, *breadcrumb_items)

        context["breadcrumbs"] = breadcrumbs

        # Determine previous and next resources correlative to the topic's ordering
        previous_resource = None
        next_resource = None
        topic = resource.topic
        if topic:
            ordered_resources = list(topic.get_ordered_resources())
            try:
                current_index = ordered_resources.index(resource)
                if current_index > 0:
                    previous_resource = ordered_resources[current_index - 1]
                if current_index < len(ordered_resources) - 1:
                    next_resource = ordered_resources[current_index + 1]
            except ValueError:
                # If current resource is draft and not in public ordered list
                pass

        context["previous_resource"] = previous_resource
        context["next_resource"] = next_resource

        # Estado de "completado" para el usuario autenticado y registro de la
        # visita (para "continuar donde quedaste").
        if self.request.user.is_authenticated:
            context["completed"] = resource.completions.filter(
                user=self.request.user
            ).exists()
            ResourceView.objects.update_or_create(
                user=self.request.user, resource=resource
            )

            # --- Evaluación gamificada ---
            context["mastery"] = get_resource_mastery(self.request.user, resource)

            # Progreso académico calculado desde los intentos reales.
            # Hint para staff: borradores sin publicar por nivel.
            if self.request.user.is_staff:
                draft_questions = {}
                for lvl in (1, 2, 3):
                    draft_questions[lvl] = Question.objects.filter(
                        resource=resource,
                        level=lvl,
                        status="borrador",
                        scope="",
                    ).count()
                context["draft_questions"] = draft_questions
        else:
            context["completed"] = False

        progress = get_resource_progress(self.request.user, resource)
        context["progress"] = progress
        context["quiz_available"] = progress["has_questions"]

        # Guía ProfeOnline pública (Fase 3)
        if topic and topic.structured_bank_enabled:
            from apps.content.models.learning_guide import LearningGuide
            context["learning_guide"] = LearningGuide.objects.filter(
                topic=topic, status="publicada", visibility="publica", resources=resource
            ).first()

        if resource.is_published:
            page_url = canonical_url(self.request)
            context["structured_data_json_list"] = [breadcrumb_schema([
                *breadcrumbs[:-1], {"label": resource.title, "url": page_url},
            ])]
            if resource.content:
                context["structured_data_json_list"].append(article_schema(
                    resource, page_url,
                    resource.subject.name if resource.subject else None,
                    canonical_url(self.request, "/").rstrip("/"),
                ))
            if context["youtube_id"]:
                context["structured_data_json_list"].append(video_schema(resource, context["youtube_id"], page_url))

        # Enlace cruzado a Sistema B (KnowledgeNode): el vínculo directo del
        # recurso tiene prioridad; si no existe, se hereda el del Tema.
        context["related_node"] = resource.related_node or (
            topic.related_node if topic else None
        )

        return context


@require_GET
def resource_infographic(request, slug):
    resource = Resource.objects.filter(slug=slug).first()
    if resource is None or (not resource.is_published and not request.user.is_superuser):
        raise Http404("Recurso no encontrado")
    try:
        asset = get_infographic_object(resource)
    except Exception as exc:  # Bucket errors must not expose storage internals.
        logger.exception("No se pudo recuperar la infografia del recurso %s", resource.id)
        return StreamingHttpResponse(status=503, headers={"X-ProfeOnline-Infographic": "storage-error"})
        raise Http404("Infografía no disponible") from exc
    if asset is None:
        raise Http404("Infografía no disponible")
    response = StreamingHttpResponse(asset["Body"].iter_chunks(), content_type=asset.get("ContentType", "image/png"))
    response["Cache-Control"] = _asset_cache_control(request)
    if asset.get("ContentLength") is not None:
        response["Content-Length"] = str(asset["ContentLength"])
    return response
