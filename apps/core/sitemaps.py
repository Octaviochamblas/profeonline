from django.contrib.sitemaps import Sitemap
from django.db.models import Case, DateTimeField, F, Q, When
from django.urls import reverse

from apps.content.models import Area, KnowledgeNode, Level, NodeContent, Resource, Subject, Topic
from apps.content.models.learning_guide import LearningGuide


class AreaSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return Area.objects.filter(is_active=True).exclude(slug__isnull=True).exclude(slug="")

    def location(self, item):
        return reverse("content:area_detail", kwargs={"slug": item.slug})


class SubjectSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return Subject.objects.filter(is_active=True).exclude(slug__isnull=True).exclude(slug="")

    def location(self, item):
        return reverse("content:subject_detail", kwargs={"slug": item.slug})


class LevelSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return Level.objects.filter(is_active=True).exclude(slug__isnull=True).exclude(slug="")

    def location(self, item):
        return reverse("content:level_detail", kwargs={"slug": item.slug})


class ResourceSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.7

    def items(self):
        return Resource.objects.filter(is_published=True).exclude(slug__isnull=True).exclude(slug="").only("slug", "content_updated_at").annotate(
            guide_modified_at=Case(
                When(canonical_quiz_guide__content_text=F("content"), then=F("canonical_quiz_guide__updated_at")),
                default=None, output_field=DateTimeField(),
            )
        )

    def location(self, item):
        return reverse("content:resource_detail", kwargs={"slug": item.slug})

    def lastmod(self, item):
        return item.content_updated_at or item.guide_modified_at


class TopicSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return Topic.objects.filter(is_active=True).exclude(slug__isnull=True).exclude(slug="")

    def location(self, item):
        return reverse("content:topic_detail", kwargs={"slug": item.slug})


class LearningGuideSitemap(Sitemap):
    def items(self):
        return LearningGuide.objects.filter(
            status="publicada", visibility="publica", topic__is_active=True,
            topic__structured_bank_enabled=True,
        ).exclude(slug__isnull=True).exclude(slug="").only("slug", "updated_at")

    def location(self, item):
        return reverse("content:learning_guide_detail", kwargs={"slug": item.slug})

    def lastmod(self, item):
        return item.updated_at


class KnowledgeNodeSitemap(Sitemap):
    def items(self):
        nodes = KnowledgeNode.objects.filter(is_published=True).filter(
            ~Q(node_type=KnowledgeNode.NODE_RECURSO) | Q(content__estado=NodeContent.ESTADO_PUBLICADO)
        ).select_related("content", "parent__parent__parent__parent").only(
            "slug", "node_type", "is_published", "parent",
            "content__updated_at", "content__published_at",
            "parent__slug", "parent__is_published", "parent__parent",
            "parent__parent__slug", "parent__parent__is_published", "parent__parent__parent",
            "parent__parent__parent__slug", "parent__parent__parent__is_published", "parent__parent__parent__parent",
            "parent__parent__parent__parent__slug", "parent__parent__parent__parent__is_published", "parent__parent__parent__parent__parent",
        )
        return [node for node in nodes if all(ancestor.is_published for ancestor in node.ancestors_chain)]

    def location(self, item):
        return item.get_absolute_url()

    def lastmod(self, item):
        if item.is_leaf:
            return item.content.updated_at or item.content.published_at
        return None


class StaticViewSitemap(Sitemap):
    priority = 0.7
    changefreq = "weekly"

    def items(self):
        return [
            "core:home",
            "content:resource_list",
            "content:area_list",
            "content:subject_list",
            "content:topic_list",
            "content:level_list",
            "content:module_list",
            "core:terminos",
            "core:privacidad",
            "core:contacto",
            "learn:home",
        ]

    def location(self, item):
        return reverse(item)


class TutoringSitemap(Sitemap):
    def items(self):
        from apps.core.views.tutoring import TUTORING_SERVICES
        return list(TUTORING_SERVICES)

    def location(self, item):
        return reverse("core:tutoring", kwargs={"slug": item})
