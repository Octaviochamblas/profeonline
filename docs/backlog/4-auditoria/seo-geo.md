# Optimización SEO y GEO de ProfeOnline

- **Estado:** En auditoría
- **Creado:** 2026-12-30
- **Prioridad:** P1 · conversión / educativa
- **Rama:** `codex/seo-geo`

## Objetivo

Hacer descubribles las guías educativas públicas y facilitar el acceso a las clases particulares desde búsquedas tradicionales y generativas.

## Criterios de aceptación

- [x] Las fichas publicadas muestran teoría, descripción, videos y enlaces de navegación al visitante anónimo.
- [x] Los intentos evaluados, el seguimiento, las comprobaciones privadas y las descargas conservan su autenticación. Los borradores siguen fuera del acceso público.
- [x] El sitemap incorpora los nodos publicados con sus URL jerárquicas y fechas comprobables; excluye contenido borrador.
- [x] Los metadatos, la autoría visible y los datos estructurados identifican el contenido y al proveedor educativo.
- [x] Las páginas de clases particulares por materia y nivel aparecen en el sitemap y están enlazadas desde la portada.
- [x] `llms.txt` proporciona un índice complementario de páginas públicas.
- [ ] CI y revisión final en la rama de integración.

## Fuentes y decisiones

- `apps/core/sitemaps.py`, `apps/learn/views.py`, `apps/content/views/_seo.py`, `apps/content/views/resource_detail.py`.
- Las fechas históricas solo se incluyen cuando hay correspondencia con una guía canónica o una fecha registrada. La migración deja vacío el nuevo campo para los recursos antiguos.
- La información de video se marca con `VideoObject`. Se requiere obtener la fecha real de publicación de YouTube para completar la elegibilidad de ese marcado en Google.
- El autor editorial es ProfeOnline; la página acredita al profesor mediante su perfil visible y la entidad `Person`.

## Plan de pruebas y rollback

Pruebas de vistas SEO, acceso anónimo, nodos, sitemap, fechas, publicación y suite Django. La migración aditiva permite revertir el código sin modificar las guías ni su historial de evaluación.
