from django.http import Http404
from django.shortcuts import render

from apps.content.models import Area, Level, Subject
from apps.content.views._seo import canonical_url, publisher_schema, schema_json


TUTORING_SERVICES = {
    "matematica": {
        "title": "Clases particulares de Matemática online",
        "summary": "Apoyo personalizado para comprender conceptos, resolver ejercicios y preparar evaluaciones de Matemática en básica, media y universidad.",
        "topics": ("Aritmética, álgebra y funciones", "Geometría, probabilidad y estadística", "Cálculo y resolución de problemas universitarios"),
        "approach": "Trabajamos desde tus conocimientos previos, revisando el significado de cada operación y practicando problemas semejantes a los de tus evaluaciones.",
        "area": "matematicas",
    },
    "fisica": {
        "title": "Clases particulares de Física online",
        "summary": "Refuerza Física escolar y universitaria con explicaciones de fenómenos, interpretación de gráficos y ejercicios resueltos paso a paso.",
        "topics": ("Movimiento, fuerzas y dinámica", "Trabajo, energía y ondas", "Electromagnetismo y mecánica para universidad"),
        "approach": "Identificamos primero el fenómeno, las magnitudes y las unidades. Luego elegimos el modelo físico y comprobamos el significado del resultado.",
        "area": "fisica",
    },
    "quimica": {
        "title": "Clases particulares de Química online",
        "summary": "Comprende Química escolar y universitaria con apoyo individual, desde estructura de la materia hasta reacciones y cálculos químicos.",
        "topics": ("Estequiometría, reacciones y concentraciones", "Disoluciones y propiedades de la materia", "Química orgánica y temas universitarios"),
        "approach": "Relacionamos las representaciones de la materia con las ecuaciones químicas y practicamos cálculos cuidando las unidades, proporciones y condiciones del problema.",
        "area": "quimica",
    },
    "paes": {
        "title": "Preparación PAES de Matemática online",
        "summary": "Prepara la PAES de Competencia Matemática con clases particulares, revisión de conceptos y práctica de problemas según tu nivel de preparación.",
        "topics": ("Competencia Matemática M1", "Competencia Matemática M2", "Interpretación de enunciados y estrategias de resolución"),
        "approach": "Revisa qué conocimientos necesitas reforzar, practica los procedimientos y analiza tus errores para mejorar el desempeño ante distintos tipos de preguntas.",
        "level": "mediopreuniversitario",
        "learn": True,
    },
    "universitaria": {
        "title": "Clases particulares universitarias online",
        "summary": "Apoyo individual en Matemática, Física y Química universitarias para comprender teoría, preparar controles y resolver problemas de ingeniería y ciencias.",
        "topics": ("Cálculo y funciones de varias variables", "Mecánica, electromagnetismo, termodinámica y fluidos", "Química universitaria y química orgánica"),
        "approach": "Partimos de la materia de tu curso y de los problemas que necesitas resolver. Construimos el procedimiento, analizamos sus condiciones y revisamos cómo justificar los resultados.",
        "level": "universitario",
    },
}


def tutoring_detail(request, slug):
    service = TUTORING_SERVICES.get(slug)
    if not service:
        raise Http404
    subjects = Subject.objects.filter(is_active=True)
    if "area" in service:
        subjects = subjects.filter(area__slug=service["area"], area__is_active=True)
    else:
        subjects = subjects.filter(levels__slug=service["level"], levels__is_active=True)
    subjects = subjects.distinct().order_by("name")
    base_url = canonical_url(request, "/").rstrip("/")
    schema = schema_json({
        "@context": "https://schema.org", "@type": "Service",
        "name": service["title"], "description": service["summary"],
        "url": canonical_url(request), "serviceType": service["title"],
        "areaServed": {"@type": "Country", "name": "Chile"},
        "provider": publisher_schema(base_url),
    })
    return render(request, "pages/tutoring_detail.html", {
        "service": service, "subjects": subjects,
        "structured_data_json_list": [schema],
    })
