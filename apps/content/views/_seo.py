import json
import re

from django.urls import reverse
from django.utils.html import strip_tags
from django.utils.text import Truncator

from apps.core.context_processors import canonical_settings


def canonical_url(request, path=None):
    return canonical_settings(request)["CANONICAL_BASE_URL"].rstrip("/") + (path or request.path)


def schema_json(data):
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def seo_description(text, fallback):
    plain = " ".join(strip_tags(text or fallback).split())
    return Truncator(plain).chars(160)


def resource_seo_title(title):
    clean = re.sub(r"^\d+(?:\.\d+)*[a-z]?\s*[-·–:]\s*", "", title).strip()
    return f"{Truncator(clean or title).chars(55)} | ProfeOnline"


def publisher_schema(base_url):
    return {"@type": "EducationalOrganization", "@id": f"{base_url}/#organizacion", "name": "ProfeOnline", "url": f"{base_url}/"}


def breadcrumb_schema(items):
    return schema_json(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": index + 1,
                    "name": item["label"],
                    "item": item["url"],
                }
                for index, item in enumerate(items)
                if item.get("url")
            ],
        },
    )


def article_schema(resource, canonical_url, subject_name=None, base_url=None):
    data = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": resource.title,
        "description": seo_description(resource.description, resource.title),
        "inLanguage": "es-CL",
        "dateCreated": resource.created_at.isoformat(),
        "mainEntityOfPage": canonical_url,
        "isAccessibleForFree": True,
    }
    if base_url:
        data["author"] = publisher_schema(base_url)
        data["publisher"] = publisher_schema(base_url)
    if resource.content_updated_at:
        data["dateModified"] = resource.content_updated_at.isoformat()

    if subject_name:
        data["articleSection"] = subject_name

    keywords = []
    if resource.topic:
        keywords.append(resource.topic.name)
    keywords.extend(level.name for level in resource.levels.all())
    if keywords:
        data["keywords"] = keywords

    return schema_json(data)


def video_schema(resource, youtube_id, page_url):
    return schema_json({
        "@context": "https://schema.org",
        "@type": "VideoObject",
        "name": resource.title,
        "description": seo_description(resource.description, resource.title),
        "thumbnailUrl": f"https://i.ytimg.com/vi/{youtube_id}/hqdefault.jpg",
        "embedUrl": f"https://www.youtube-nocookie.com/embed/{youtube_id}",
        "url": page_url,
        "inLanguage": "es-CL",
        "isAccessibleForFree": True,
    })


def node_article_schema(node, content, request):
    base_url = canonical_url(request, "/").rstrip("/")
    data = {
        "@context": "https://schema.org",
        "@type": ["Article", "LearningResource"],
        "headline": node.name,
        "description": seo_description(content.objetivo or content.resumen_inicial or content.introduccion, f"Aprende {node.name} con teoría y ejercicios de ProfeOnline."),
        "inLanguage": "es-CL",
        "mainEntityOfPage": canonical_url(request, node.get_absolute_url()),
        "author": publisher_schema(base_url),
        "publisher": publisher_schema(base_url),
        "learningResourceType": "Guía de estudio",
        "isAccessibleForFree": True,
    }
    if content.published_at:
        data["datePublished"] = content.published_at.isoformat()
    if content.updated_at:
        data["dateModified"] = content.updated_at.isoformat()
    if node.competencia:
        data["educationalLevel"] = node.get_competencia_display()
    return schema_json(data)


def build_breadcrumbs(request, *pairs):
    breadcrumbs = [
        {"label": "Inicio", "url": canonical_url(request, reverse("core:home"))},
    ]

    for label, url_name, kwargs in pairs:
        breadcrumbs.append(
            {
                "label": label,
                "url": canonical_url(request, reverse(url_name, kwargs=kwargs)) if url_name else None,
            }
        )

    return breadcrumbs
