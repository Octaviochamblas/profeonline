from django.contrib.sitemaps.views import sitemap
from django.templatetags.static import static
from django.urls import path
from django.views.generic import RedirectView, TemplateView

from apps.core.sitemaps import (
    AreaSitemap,
    KnowledgeNodeSitemap,
    LearningGuideSitemap,
    LevelSitemap,
    ResourceSitemap,
    StaticViewSitemap,
    SubjectSitemap,
    TopicSitemap,
    TutoringSitemap,
)
from apps.core.views import HomeView, robots_txt
from apps.core.views.seo import llms_txt
from apps.core.views.tutoring import tutoring_detail

sitemaps = {
    "static": StaticViewSitemap,
    "areas": AreaSitemap,
    "subjects": SubjectSitemap,
    "topics": TopicSitemap,
    "levels": LevelSitemap,
    "resources": ResourceSitemap,
    "knowledge": KnowledgeNodeSitemap,
    "guides": LearningGuideSitemap,
    "tutoring": TutoringSitemap,
}


class FaviconRedirectView(RedirectView):
    def get_redirect_url(self, *args, **kwargs):
        return static("img/favicon.svg")


urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("favicon.ico", FaviconRedirectView.as_view(), name="favicon"),
    path("robots.txt", robots_txt, name="robots"),
    path("llms.txt", llms_txt, name="llms"),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("terminos/", TemplateView.as_view(template_name="pages/terminos.html"), name="terminos"),
    path("privacidad/", TemplateView.as_view(template_name="pages/privacidad.html"), name="privacidad"),
    path("contacto/", TemplateView.as_view(template_name="pages/contacto.html"), name="contacto"),
    path("clases-particulares/<slug:slug>/", tutoring_detail, name="tutoring"),
]
