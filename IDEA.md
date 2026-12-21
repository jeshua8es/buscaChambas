# job-latam-finder — Visión global

## REQUERIMIENTOS CLAVE (sesión 2026-09-16) — no perder

0. **MÉTRICA DE ÉXITO DEL SOFTWARE (lo más importante).** El software se mide por:
   - **Postulaciones RÁPIDAS**: las recién publicadas deben ir arriba y estar a la vista.
   - **DIVERSIDAD DE FUENTES**: el reporte NO puede depender de una sola fuente. El top debe
     mezclar varias fuentes (round-robin por fuente en `run_daily.py`), y se muestra cuántas
     fuentes aportaron a las muy frescas.
   Es decir: vale más mostrar rápido 20 frescas desde 6 fuentes distintas que 200 del ATS solo.

1. **Excepción Torre / fuentes similares LatAm.** A Torre se le dio una ventana amplia (30 d)
   por su alta contratación LatAm. Hay que buscar plataformas SIMILARES (redes profesionales /
   bolsas tech con fuerza LatAm) y añadirlas como fuentes. No puede ser que solo Torre tenga esa
   característica. Evitar LinkedIn/Upwork (ToS/login). Candidatas validadas: ATS públicos
   Greenhouse / Lever / Ashby de empresas remote-first (ver PROGRESO.md).

1b. **Renovación periódica de fuentes (importador).** El usuario pegará periódicamente listados
   de fuentes (muchas repetidas, algunas nuevas) en `sources_to_import.txt`. El software debe
   AÑADIR SOLO LAS NUEVAS e ignorar las repetidas, para renovar continuamente el catálogo.
   Implementado en `import_sources.py` + `platform_discovery.import_platforms()`; se ejecuta al
   iniciar el servidor. Ver GUIA_DE_USO.md.

2. **Frescura de postulaciones (prioridad de postulación).**
   - Las postulaciones MÁS importantes son las recién lanzadas (ej. publicadas hace 1 hora).
   - El reporte debe poder refrescar dinámicamente: al pulsar F5 en el navegador, si entró una
     postulación nueva reciente, debe aparecer incluida.
   - Marcar en VIOLETA las postulaciones "más que frescas": publicadas hace <= 8 horas.
   - Las de 8 a 24 horas también se marcan como frescas (con popup), sin cambiar el color base.
   - Popup/tooltip en la fila: "esta candidatura se lanzó hace X horas".
   - Autorizado el modo asíncrono por el usuario para lograr el refresco en vivo.
   - Configurable por env var `MINILOAN_FRESH_HOURS` (default 8).

## Objetivo
Sistema con tres canales para desarrollo web/full-stack y marketing digital: vacantes de empleo
remoto con postulación asistida, proyectos freelance, y un canal Marketing (e-commerce +
marketing digital) con ventana ampliada. Todos priorizan oportunidades de calidad y afinidad con
contratación de talento LatAm/Colombia.

## Fase 1: Agregador + Índice de Afinidad LatAm (implementada)
1. Los conectores (`connectors/`) traen ofertas normalizadas (`Job`) desde cada fuente.
2. `scoring.py` filtra primero por relevancia de rol (`is_relevant_role`: web developer, frontend,
   backend, fullstack, software engineer, React/Vue/Angular/Node/PHP/WordPress, etc.) antes de
   calcular el score, para descartar ofertas ajenas (legal, salud, ventas...) que también devuelven
   las APIs generalistas.
3. Luego calcula un score 0-100 combinando 4 señales, sin depender de ninguna métrica
   oficial de "% contratados colombianos" (ninguna plataforma la publica):
   - Ubicación elegible LatAm/Colombia (40%)
   - Historial de la empresa publicando ofertas LatAm, acumulado en `company_history.db` (25%)
   - Catálogo curado de empresas remote-first conocidas por contratar LatAm, `curated_companies.yaml` (20%)
   - Mención bilingüe/inglés explícita (15%)
4. `report.py` verifica cada `apply_url` (HTTP 200) antes de incluirlo y genera un reporte HTML
   standalone (`reports/report_YYYY-MM-DD.html`) que se abre solo en el navegador.
5. Este frente incluye únicamente **empleo remoto**; genera `reports/report_YYYY-MM-DD.html` y
   conserva el flujo de postulación asistida con la extensión Chrome de Fase 2.
6. Ejecución manual on-demand (`python run_daily.py`); la arquitectura no bloquea agregar un
   scheduler (Task Scheduler / GitHub Actions) más adelante.

### Fuentes incluidas
| Fuente | Tipo de acceso | Notas |
|---|---|---|
| RemoteOK | API pública JSON | Requiere User-Agent tipo navegador |
| Himalayas | API pública JSON | `locationRestrictions` vacío = worldwide |
| Jobicy | API pública JSON | Incluye salario cuando está disponible |
| Arbeitnow | API pública JSON | Ofertas remotas generales |
| We Work Remotely | Feeds RSS concurrentes | Full-Stack (+170), Front-End, Back-End, DevOps |
| GitHub Jobs | GitHub Issues API | 8 repos de la comunidad LatAm (frontend, backend, react, etc.) |
| LinkedIn (Guest API) | API pública sin login | Remoto estricto (`f_WT=2`) para LATAM y Colombia |
| ATS Públicos | APIs REST (Greenhouse/Lever/Ashby) | Más de 100 empresas remote-first globales |
| Torre.ai | API autenticada / JSON-LD | Sugerencias directas y soporte con `TORRE_AUTH_TOKEN` |

## Frente 2: Proyectos freelance semaforizados
`python run_freelance.py` consulta proyectos públicos de Freelancer.com, Workana, Truelancer, PeoplePerHour
y Freelancermap, además de vacantes PJ/freelance detectadas en GitHub. Genera
`reports/freelance_YYYY-MM-DD.html`; cada fila completa queda en verde, amarillo o rojo según
afinidad técnica, competencia y presupuesto. Este frente no se mezcla con las vacantes de empleo
ni ejecuta propuestas automáticas.

## Frente 3: Canal Marketing (e-commerce + marketing digital)
Canal propio en el reporte unificado (color cian) que mezcla empleo formal y freelance de marketing
digital y e-commerce (Shopify/WordPress/WooCommerce + SEO, SEM, PPC, Google/Facebook Ads, content,
social media, email, growth, branding...). Se alimenta con una segunda pasada de ventana ampliada
(`MARKETING_WINDOW_HOURS`, 72h por defecto) para que aparezcan muchas más vacantes que las de un
día exacto. Ver `run_daily.py` (`fetch_marketing_jobs`) y `scoring.py` (`is_marketing_niche`).

### Fuentes de postulación manual recomendada
- **Agencias de Staffing LATAM**: BairesDev, Turing, Nearsure, Jobsity, Revelo, BEON.tech, Talently, LatamCent, Tecla.io, Encora, Softtek, FullStack Labs, Simera, HireLatam, Framework Science, Webcreek, Rootstrap, Gorilla Logic, Avenue Code, Clevertech, X-Team, Strider, Terminal.io, Uplers, Near.io, Remote Leverage, Parser.
- **Upwork**: requiere sesión/créditos de plataforma; consulta manual enlazada en el directorio.

### Hallazgo relevante
Varias ofertas incluyen una "palabra secreta" oculta en el texto para detectar bots que se postulan
sin leer la oferta. Esto confirma que la Fase 2 no debe auto-enviar postulaciones.

## Fase 2: Autofill asistido (implementada, prototipo)
`fase2_autofill/autofill.py` usa Playwright para precargar campos repetitivos de un formulario de
postulación (nombre, email, teléfono, portfolio, GitHub, LinkedIn, resumen) desde
`profile_data.json`. **Nunca envía el formulario automáticamente**: siempre pausa para que el
usuario revise y haga click en enviar manualmente.

## Decisiones clave
- Calidad sobre cantidad: se aplica un score mínimo (`--min-score`, default 30) antes de listar
  una oferta en el reporte.
- El factor de historial de empresa arranca sin datos y mejora con cada ejecución acumulada.
- Python fue elegido por madurez de librerías (httpx, Playwright, Jinja2) y porque el usuario ya
  usa Python/Django.
