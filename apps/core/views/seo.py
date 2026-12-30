from django.http import HttpResponse
from django.urls import reverse

from apps.content.views._seo import canonical_url
from apps.core.views.tutoring import TUTORING_SERVICES


def robots_txt(request):
    sitemap_url = canonical_url(request, reverse("core:sitemap"))
    lines = [
        "User-agent: *",
        "Disallow: /admin/",
        "Disallow: /cuentas/",
        "Disallow: */crear/",
        "Disallow: */editar/",
        "Disallow: */eliminar/",
        "Disallow: */opciones/",
        "Allow: /",
        f"Sitemap: {sitemap_url}",
        "",
    ]

    return HttpResponse("\n".join(lines), content_type="text/plain")


def llms_txt(request):
    links = [
        ("Inicio y datos del profesor", "core:home"),
        ("Biblioteca interactiva de conocimiento", "learn:home"),
        ("Videos y guías educativas", "content:resource_list"),
        ("Asignaturas", "content:subject_list"),
        ("Temas", "content:topic_list"),
        ("Niveles académicos", "content:level_list"),
        ("Contacto", "core:contacto"),
        ("Sitemap", "core:sitemap"),
    ]
    lines = [
        "# ProfeOnline",
        "",
        "> Plataforma educativa chilena de Matemática, Física y Química. Ofrece guías y videos gratuitos y clases particulares online con Octavio Chamblas Navarrete.",
        "",
        "## Recursos educativos",
        "",
        *[f"- [{label}]({canonical_url(request, reverse(name))})" for label, name in links],
        "",
        "## Clases particulares",
        "",
        *[f"- [{service['title']}]({canonical_url(request, reverse('core:tutoring', args=[slug]))})" for slug, service in TUTORING_SERVICES.items()],
        "",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")
