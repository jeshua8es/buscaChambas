# Bitácora de avances

## 2026-11-26 (sesión 13: expansión masiva mercado USA -> LATAM, 5 ATS concurrentes, LinkedIn USA-LATAM, motor AI Match estilo LinkedIn Premium y fixes de Autofill) — CERRADA

**Requerimiento:**
1. Corregir el bucle de verificación Cloudflare al abrir ofertas de We Work Remotely y el bloqueo en `about:blank` al abrir múltiples ofertas en Autofill.
2. Añadir **Jobright**, **ZipRecruiter**, **Haystack Jobs** y expandir al máximo el ecosistema del mercado de EE. UU. que contrata talento remoto en LATAM/Colombia.
3. Potenciar LinkedIn e implementar un motor de coincidencia inteligente similar o superior a LinkedIn Premium IA para priorizar las vacantes de mayor probabilidad real.
4. Ejecutar el pipeline completo para validar la implementación y guardar avances.

**Implementado:**
- **Fixes de estabilidad de Autofill (`report.py`, `fase2_autofill/autofill.py`):**
  - Añadido `weworkremotely.com` (y dominios anti-bot/login de EE. UU.: `ziprecruiter.com`, `jobright.ai`, `haystackapp.io`, `wellfound.com`, `indeed.com`, `glassdoor.com`, `hiring.cafe`, `builtin.com`, `dice.com`) a `_ANTIBOT_DOMAINS` para abrir en el navegador normal (`Autofill ↗`).
  - `fase2_autofill/autofill.py`: detección real de `lockfile` en uso (`_is_profile_in_use`), puente HTTP local entre instancias (`_start_bridge_server` / `_try_open_in_existing_window`) para abrir nuevas ofertas como pestañas en la ventana activa de Autofill sin inyectar `about:blank`, y respaldo con perfil temporal aislado.
- **Nuevos conectores públicos USA/Global (`connectors/remotefirstjobs.py`, `connectors/rwfa.py`, `connectors/fourdayweek.py`, `connectors/wwr.py`, `connectors/__init__.py`):**
  - `RemoteFirstJobsConnector`: API JSON pública de `remotefirstjobs.com` (empresas remote-first EE. UU. con salarios en USD).
  - `RealWorkFromAnywhereConnector`: feed RSS de `realworkfromanywhere.com` (100% Work From Anywhere).
  - `FourDayWeekConnector`: feed RSS de `4dayweek.io`.
  - `WWRConnector`: ampliado con el feed RSS de Sales & Marketing (`remote-sales-and-marketing-jobs.rss`).
- **Expansión masiva de ATS directos (`connectors/ats.py`, `ats_companies.yaml`):**
  - Soporte añadido para **Workable** (`apply.workable.com`) y **SmartRecruiters** (`api.smartrecruiters.com`) junto a Greenhouse, Ashby y Lever (**5 plataformas ATS** en total).
  - Ejecución concurrente con `ThreadPoolExecutor(max_workers=16)` (de ~95 empresas secuenciales a **177 empresas verificadas** en segundos).
  - Añadidas **82 empresas verificadas** de EE. UU. y nearshore LATAM (ClickHouse, Anthropic, Plaid, Snowflake, Airbnb, DoorDash, MongoDB, Grafana Labs, Klaviyo, Intercom, Webflow, Sentry, n8n, Oyster, Praxent, Sezzle, OfferUp, Addi, Reacher, Canals, Devsu, Pavago, Zipdev, TuxCare, Wise, ServiceNow, etc.).
- **LinkedIn optimizado para EE. UU. -> LATAM (`connectors/linkedin.py`):**
  - Nuevas consultas en `location="United States"` orientadas a `LATAM` / `Latin America` + consultas por stack real del perfil (`Laravel`, `Django`, `Python`, `React/TypeScript`, `Software Architect`, `Tech Lead`, `Shopify`), ordenadas por más recientes (`sortBy=DD`), con pausa adaptativa contra 429 y separación de pasada Marketing.
- **Motor semántico AI Match estilo LinkedIn Premium IA (`candidate_profile.yaml`, `ai_matcher.py`, `scoring.py`, `run_daily.py`, `report_template.html`):**
  - `candidate_profile.yaml`: perfil editable preconfigurado con el stack real (PHP/Laravel, Python/Django, TypeScript/React/Vue, SQL, Arquitectura/Tech Lead, Data Pipelines, Shopify/WordPress), señales USA/USD y trampas `US-only`.
  - `ai_matcher.py`: evalúa cada vacante (0–100%) combinando clusters de stack + similitud coseno con el resumen profesional, alineación de rol/seniority, señales de mercado USA/USD, confianza LATAM y filtro automático de trampas `US-only` (p.ej. `US citizens only`, `W-2 only`, `must reside in the US`).
  - `scoring.py`: ampliado `ROLE_KEYWORDS` (Laravel, Django, TypeScript, Software Architect, Tech Lead, Staff/Principal, AI/Data Engineer, etc.) e integrado el AI Match (50% del score final).
  - `report_template.html`: nueva columna **AI Match (IA)** con badges (`🔥 Top Match`, `⭐ Buen Match`, `🇺🇸 USA`) y motivos explicables, filtros combinables (`🇺🇸 Mercado USA`, `🔥 Top Match IA`), botón de ordenamiento **`🤖 Mejor Match IA`** vs **`⏱ Más recientes`** y buscador instantáneo por stack/empresa/rol.
- **Directorio USA -> LATAM y catálogo curado (`platform_directory.py`, `curated_companies.yaml`):**
  - Incorporados **Jobright**, **ZipRecruiter**, **Haystack Jobs**, Built In, Hiring.cafe, Remote Rocketship, Welcome to the Jungle (Otta), Levels.fyi, Dice, Glassdoor, Jobgether, NomadAZ, Landed, EchoJobs, TrueUp, Work at a Startup (YC), Deel Jobs, Remote.com Jobs + 20 agencias nearshore USA-LATAM (CloudDevs, Interfell, Awana, LatHire, Lumenalta, DaCodes, Devsu, Zipdev, Praxent, Distillery, Jalasoft, Zemoga, Wizeline, Perficient, HatchWorks, AgileEngine, etc.). Total: **185 plataformas** (`29` integradas).
- **Optimización de velocidad (`run_daily.py`, `report.py`):**
  - Recolección paralela de conectores (`ThreadPoolExecutor(max_workers=8)`) y verificación de links a 24 hilos (`timeout=5.0`).

**Validado (ejecución real `run_daily.py`):**
- `py_compile` OK en todos los módulos nuevos y modificados; `validate_platform_catalog()` OK (`185` plataformas, `29` integradas).
- Ejecución completa exitosa: **1,326 ofertas crudas en 24h** (`777` desde ATS directos, `49` en pasada dev / `74` totales de LinkedIn, `94` WWR, `40` Jobicy, `28` RemoteOK + resultados de los 3 nuevos conectores `rwfa`, `4dayweek`, `remotefirstjobs`).
- Reporte generado [report_2026-11-26.html](reports/report_2026-11-26.html): **675 oportunidades verificadas** desde **18 fuentes** (`510` mercado USA/Global, `14` Top Match IA >=72%, `118` Buen Match IA 54–71%, `187` recién publicadas <=8h). Top matches reales: Wrapbook `85%` ($206k–$283k USD), ClickHouse `80%` (ATS Ashby), Customer.io `80%`, Truelogic `79%`, Zip `74%` ($126k–$170k USD).

---

## 2026-11-23 (sesión 12: expansión masiva de fuentes, conector GitHub, LinkedIn LatAm remoto, solución Torre y agencias de staffing) — CERRADA

**Requerimiento:**
1. Añadir más fuentes de trabajo (repositorios abiertos de GitHub, ampliación de bolsas web).
2. Potenciar LinkedIn priorizando alta contratación remota en LATAM.
3. Diagnosticar y solucionar el problema con Torre.ai.
4. Mantener modalidad formal y freelance, capturando ofertas muy recientes para mayor probabilidad de respuesta.
5. Añadir y priorizar agencias de contratación (staffing) que buscan talento en LATAM para empresas de EE. UU. y el mundo.

**Implementado:**
- **Diagnóstico y solución de Torre.ai (`connectors/torre.py`):**
  - Causa raíz identificada: el endpoint anónimo legacy `search.torre.co/opportunities/_search` fue deprecado por Torre (retorna HTTP 400).
  - Solución: se integró soporte para autenticación con token (`TORRE_AUTH_TOKEN`), salvaguarda limpia para evitar errores no controlados, y lectura automática de URLs directas desde `torre_sugerencias.txt` mediante extracción de JSON-LD público.
- **Potenciación de LinkedIn (`connectors/linkedin.py`):**
  - Se añadió el parámetro estricto `f_WT=2` (Teletrabajo / Remoto obligatorio), eliminando ofertas presenciales.
  - Se añadieron consultas específicas de alta demanda para América Latina (`"software engineer remote latam"`, `"full stack developer remote latam"`, `"frontend remote latam"`, etc.) bajo ubicaciones `"Latin America"` y `"Colombia"`.
  - Manejo optimizado de rate-limiting (429) con corte limpio preservando las ofertas cosechadas.
- **Nuevo conector GitHub Jobs (`connectors/github_jobs.py`):**
  - Monitorea los 8 mayores repositorios de empleo tech en LatAm: `frontendbr/vagas`, `backend-br/vagas`, `react-brasil/vagas`, `vuejs-br/vagas`, `phpdevbr/vagas`, `qa-brasil/vagas`, `androiddevbr/vagas`, `flutterbr/vagas`.
  - Extrae títulos, empresas, etiquetas (PJ, Remoto, tecnologías), enlaces de postulación y timestamp de creación.
  - Registrado en `connectors/__init__.py`.
- **Expansión masiva de We Work Remotely (`connectors/wwr.py`):**
  - Se ampliaron los canales RSS: Full-Stack (170+ ofertas), Front-End, Back-End y DevOps/SysAdmin, multiplicando las vacantes disponibles.
- **Ampliación de empresas ATS (`ats_companies.yaml`):**
  - Se verificaron y añadieron nuevas empresas tech con ATS públicos activos: `Algolia` (Greenhouse), `Resend` (Ashby), `Modal Labs` (Ashby), `Baseten` (Ashby).
- **Agencias de Staffing LATAM y Scoring (`curated_companies.yaml`, `scoring.py`, `platform_directory.py`, `run_daily.py`):**
  - Añadidas más de 15 agencias nearshore a `curated_companies.yaml` (FullStack Labs, Simera, HireLatam, Framework Science, Webcreek, Rootstrap, Gorilla Logic, Avenue Code, Clevertech, X-Team, Strider, Terminal, Uplers, Remote Leverage, Parser) con multiplicadores de 0.80 a 0.90.
  - Directorio `platform_directory.py` actualizado con sus portales de postulación directa.
  - `scoring.py` ampliado para reconocer palabras clave de países LATAM y etiquetas `remote latam`.
  - `run_daily.py`: los contratos PJ/freelance recogidos desde GitHub y conectores se canalizan fluidamente al frente freelance.
- **Validado:** compilación con `compileall` exitosa sin errores y pruebas funcionales de conectores verificadas.

---

## 2026-11-12 (sesión 11: orden del reporte por recencia) — CERRADA

**Requerimiento:** en el reporte unificado, las primeras ofertas listadas salían con rangos altos de
horas (p.ej. "Publicada hace 446.4 h") porque el orden interno priorizaba el score por fuente. Se
pidió que las primeras ofertas listadas sean las de MENOR rango de horas (las más recientes).

**Implementado:**
- `run_daily.py`: `_order_by_freshness_and_source_diversity()` reemplazada por `_order_by_recency()`.
  Ahora ordena por antigüedad ascendente (menos horas publicadas primero): bloque 1 = muy frescas
  (violeta, <= FRESH_HOURS) de más nueva a más antigua; bloque 2 = el resto, también de más nueva a
  más antigua. A igual antigüedad gana el score más alto; filas sin fecha parseable van al final.
  Actualizado el comentario del orden en `main()`.
- `dev_render.py`: importa y usa `_order_by_recency()` (el re-render desde cache mantiene el orden).
- `freelance_report.py`: mismo criterio de recencia: ordena por `posted_at` ascendente y desempata
  por `priority_score` descendente (antes ordenaba solo por score).
- Validado: `py_compile` OK en los 3 archivos y re-render con `dev_render.py`; el reporte
  `report_2026-11-12.html` quedó con la secuencia de horas ascendente verificada (primera fila
  ~0.3 h, últimas ~69.5 h).

---

## 2026-11-06 (sesión 10: agencias de staffing LATAM + ecommerce) — CERRADA

**Requerimiento:** incluir en el directorio las agencias de staffing para LATAM (BairesDev, Revelo,
BEON.tech, Toptal, Andela, Talently, LatamCent, Tecla.io) y todas las posibles agencias de staffing
para ecommerce, para mostrar más posibilidades con alta contratación LatAm.

**Implementado:**
- `platform_directory.py`: dos categorías nuevas, `STAFFING_PLATFORMS` ("Agencias de staffing LATAM",
  13 agencias: BairesDev, Revelo, BEON.tech, Toptal, Andela, Talently, LatamCent, TECLA, Nearsure,
  Turing, Jobsity, Encora, Softtek) y `ECOMMERCE_STAFFING_PLATFORMS` ("Staffing ecommerce y
  marketing", 19: Storetasker, HeyCarson, MarketerHire, Mayple, GrowthAssistant, Somewhere,
  TalentPop, CrewBloom, PartnerHero, SupportNinja, ModSquad, Peak Support, Wing Assistant,
  Virtual Latinos, Remotely Talents, Activate Talent, Micro1, Pavago, Upstack). Toptal, Andela y
  TECLA se movieron desde empleo remoto a staffing (eran agencias, no bolsas).
- `report_platforms()` ahora devuelve una tripla (empleo, freelance, staffing); `report.py` y
  `freelance_report.py` pasan `staffing_platforms` a las plantillas; ambas plantillas muestran las
  dos secciones nuevas de staffing (búsqueda manual LATAM, azul).
- `curated_companies.yaml`: añadidas las agencias de staffing (BEON.tech 0.85, Talently 0.8,
  LatamCent 0.8, Tecla.io 0.8, ecommerce/marketing 0.65-0.75) para que el scoring las impulse
  cuando aparezcan como empresa en una oferta.
- `ats_companies.yaml`: sondeo real de 31 slugs Greenhouse/Lever/Ashby de agencias de staffing;
  solo **Turing** (greenhouse/turing) responde 200 y se añadió (BairesDev, Revelo, BEON.tech,
  Talently, LatamCent, etc. usan ATS propietarios; quedan como búsqueda manual).
- Validado: `validate_platform_catalog()` sin duplicados y re-render del reporte OK.

---

## 2026-09-29 (sesión 9: canal Marketing multi-fuente + autofill robusto) — CERRADA

**Requerimiento 1:** el canal Marketing solo mostraba la fuente Freelancer; se pidió ampliar las
fuentes, sumar empleo formal de marketing y flexibilizar la ventana de 24h.

**Implementado (marketing):**
- `scoring.py`: `MARKETING_NICHE_KEYWORDS` + `is_marketing_niche()` (e-commerce Shopify/WordPress/
  WooCommerce + marketing digital: SEO, SEM, PPC, Google/Facebook Ads, content, social media, email,
  growth, branding, copywriting, CRM...). `is_ecommerce_niche()` se conserva para el pipeline web dev.
- `run_daily.py`: `MARKETING_WINDOW_HOURS` (default 72h, configurable con
  `MINILOAN_MARKETING_WINDOW_HOURS`) + `fetch_marketing_jobs()`: segunda pasada con ventana amplia
  que capta empleo formal + freelance de marketing sin duplicar las vacantes web dev ya recogidas.
  Filas "Marketing (empleo formal)" / "Marketing (freelance)".
- Conectores con keywords/categorías de marketing: `freelancer.py`, `linkedin.py`, `torre.py`,
  `remotive.py` (categoría `marketing`) y `getonbrd.py` (categoría `marketing`).
- Verificado: de unas pocas filas de Freelancer a **277 filas de Marketing** en el reporte.

**Requerimiento 2:** el botón "Autorrellenar" se quedaba en `about:blank` (Freelancer.com) y luego
abría DOS ventanas de Chromium (ATS Ashby) y se detenía.

**Causa raíz (autofill):**
- Freelancer.com usa Cloudflare: Playwright entraba en bucle infinito en `about:blank` y dejaba el
  perfil de navegador bloqueado (`SingletonLock`).
- Con el perfil bloqueado, el lanzamiento principal (`chrome_profile_pw`) abría una ventana y
  fallaba; el fallback (Chrome del sistema, `chrome_profile`) abría una SEGUNDA ventana.

**Correcciones (autofill):**
- `report.py`: añadidos `freelancer.com`, `freelancermap.com`, `peopleperhour.com` y `truelancer.com`
  a `_ANTIBOT_DOMAINS` -> esas fuentes abren en el navegador normal del usuario.
- `fase2_autofill/autofill.py`: salvaguarda `about:blank` (cierra con aviso si no navega) y
  `_clear_stale_locks()` (borra `Singleton*` antes de cada lanzamiento).
- Limpieza operativa: procesos colgados terminados y perfiles `chrome_profile` / `chrome_profile_pw`
  borrados (se recrean limpios).

**Verificado:** `py_compile` OK; Playwright navega (`200 Example Domain`); reporte con 277 filas de
Marketing; filas de Freelancer muestran "Autofill ↗" (abren en navegador).

---

## 2026-09-19 (sesión 8: sugerencias personalizadas de Torre.ai) — CERRADA

**Requerimiento:** Torre.ai envía sugerencias personalizadas para postularse a buenos cargos;
el usuario quiere que esas mismas oportunidades aparezcan en el reporte.

**Hallazgos (sondeo real de APIs):**
- Las sugerencias personalizadas de Torre **NO tienen API pública sin login**: `torre.ai/api/opportunities`
  responde 401 "authentication required". No se pueden leer automáticamente sin sesión.
- Lo que SÍ es público es la página de cada oportunidad: `https://torre.ai/jobs/{id}` redirige a
  `/post/{id}-{slug}` (200) y trae un `JSON-LD` tipo `schema.org/JobPosting` con título, empresa,
  `datePosted`, `baseSalary`, `applicantLocationRequirements` (países elegibles) y descripción.
- **Bug corregido en `connectors/torre.py`**: generaba `torre.ai/oportunidad/{slug}` que devuelve
  **404**. Ahora usa `torre.ai/jobs/{id}` (la URL pública correcta).

**Implementado: importador de sugerencias `torre_suggestions.py`:**
- Lee `torre_sugerencias.txt` (una URL por línea; se ignoran comentarios `#` y vacías).
- Para cada URL resuelve la página pública y extrae el `JSON-LD` (sin login, sin envío de postulaciones).
- Genera filas unificadas con `source="Torre (sugerida)"`, `score=90`, y filtra:
  - Solo remotas (`jobLocationType == TELECOMMUTE` o texto "remote").
  - Elegible para Colombia (país en `applicantLocationRequirements` o LatAm/global).
- Se integra en `run_daily.py` tras las vacantes y el freelance, y se incluye en el reporte y la caché.

**Verificado:**
- `fetch_opportunity()` contra una URL real devolvió la fila completa (título, empresa, fecha, URL final `/post/...`).
- `load_suggestions()` end-to-end: 1 fila resuelta, duplicadas ignoradas.
- `py_compile` OK en `run_daily.py`, `torre_suggestions.py`, `report.py`, `connectors/torre.py`.

**Uso:** pegar las URLs de las sugerencias de Torre en `torre_sugerencias.txt` y correr
`run_daily.py` (o pulsar "Buscar nuevas ahora"). `torre.ai` quedó marcado como dominio anti-bot,
así que su botón "Autorrellenar ↗" abre la oferta en el navegador normal (postular en Torre
requiere login).

---

## 2026-09-18 (sesión 7: autofill en blanco corregido + validación integral) — CERRADA

**Requerimiento:** el botón "Autorrellenar" abría Chromium pero se quedaba en `about:blank`.

**Causa raíz (diagnosticada con reproducción real):**
- `fase2_autofill/autofill.py`, en `_fill_frame_fields()`, leía `field.get_attribute(...)`
  con locators de Playwright SIN protección. Cuando la página re-renderiza el formulario
  (habitual en GetOnBoard/ATS), `get_attribute` lanzaba `TimeoutError: Locator.get_attribute:
  Timeout 30000ms exceeded`, que **no estaba capturado** -> tumbaba el script y cerraba la
  ventana, dejando `about:blank`.
- Se confirmó que la ventana ya navegaba a la oferta ("Senior Full-Stack Engineer... | Get on
  Board - Google Chrome for Testing"), pero el crash en el bucle de vigilancia la cerraba.

**Correcciones aplicadas en `autofill.py`:**
- `_field_attrs_text()`: ahora lee `name/id/placeholder/aria-label` uno a uno y cada lectura va
  protegida con `try/except` (devuelve cadena vacía si el elemento desaparece).
- `_fill_frame_fields()`: la detección de formulario (`has_application_field`) se reescribió como
  bucle protegido en vez de `any(...)` con `get_attribute` sin protección.
- `page.goto()` con `try/except`: si la navegación falla, imprime el detalle, cierra el navegador
  y retorna (antes moría sin mensaje).
- Bucle principal: `browser.pages` y `is_closed()` ahora van protegidos; `_fill_frame_fields()` se
  invoca dentro de `try/except` por frame.
- `report.py`: añadidos `himalayas.app`, `workana.com` y `linkedin.com` a `_ANTIBOT_DOMAINS`
  (junto a `jobicy.com`). Himalayas y Workana usan Cloudflare que entra en bucle infinito dentro del
  Chromium de Playwright; LinkedIn requiere sesión/login y no es automatizable de forma confiable.
  Para todos ellos, el botón "Autorrellenar" abre la oferta en el navegador NORMAL del usuario.
  Regla de excepción puntual aprobada por el usuario, sin cambiar el flujo del resto de fuentes.

**Validación real:**
- Pipeline completo OK: 44 vacantes de empleo relevantes (de 1.417 consultadas) + 145 freelance,
  reporte `report_2026-09-18.html` generado y servido por `local_server.py` (HTTP 200).
- Autofill reproducido con URL real de GetOnBoard: título de ventana correcto, sin crash, sin
  `TimeoutError`.
- `py_compile` OK en `autofill.py`.

**NOTA para el operador:** si vuelve a aparecer una ventana de autofill en blanco, primero cerrar
los Chromium/Python zombie del perfil (`chrome_profile_pw`) y reintentar; este fix eliminó el crash
por `TimeoutError`, pero el perfil sigue siendo persistente y puede quedar tomado por procesos de
pruebas anteriores.


## 2026-09-18 (sesión 6: revisión integral + fuentes nuevas + autofill) — CERRADA

**Revisión integral del código (sintaxis OK) + correcciones de bugs:**
- `run_freelance.py`: el semáforo de afinidad (verde/amarillo/rojo) era pisado por
  `priority="green"`/`priority_label="Freelance"`, por lo que TODO salía verde. Se eliminaron
  los overrides; el semáforo vuelve a funcionar. Leyenda del template freelance corregida.
- `db.py`: `get_company_score()` usaba `datetime.now()` naive para el corte de 90 días, mientras
  que los sights se guardaban UTC-aware. Se corrige a `datetime.now(timezone.utc)`.
- `platform_directory.py`: Remotive estaba en freelance (pero su conector es de empleo) -> movida
  a `EMPLOYMENT_PLATFORMS`. Catálogo validado con `validate_platform_catalog()` (sin duplicados).
- `freelancer.py`: `project['id']`/`project['seo_url']`/`project['time_submitted']` ahora usan
  `.get()` para no romper un lote entero ante una clave ausente.
- `autofill.py`: typo "telefono" duplicado (faltaba "teléfono" acentuado) corregido.
- **Perfil de autofill roto CORREGIDO**: `profile_data.json` tenía `full_name` y `email` con el
  valor literal `message_reaction_email` (corrupto). Se restauró nombre y email reales.

**Ampliación masiva de fuentes:**
- `ats_companies.yaml` ampliado de ~37 a **95 empresas** con ATS público (Greenhouse/Lever/Ashby),
  tras sondeo real de 150+ slugs y quedándonos solo con los que responden 200. Cada empresa es un
  portal de postulación distinto con API sin login.
- **Nuevo conector `connectors/linkedin.py`**: usa la LinkedIn Guest API (pública, sin login)
  `jobs-guest/jobs/api/seeMoreJobPostings/search`, filtrada a 24h, parseando el HTML con
  BeautifulSoup. Se consultan varias keywords (web/fullstack/frontend/backend/react) en Colombia
  con 2 páginas de 25 resultados. Verificado en vivo: 34 ofertas traídas, 28 relevantes y aptas
  para Colombia. Registrado en `connectors/__init__.py` y marcado integrado en el directorio.
- Torre: `search.torre.co` responde 200 de nuevo (ya no 404). Se confirmó que su API anónima
  **ignora filtros por rol/fecha** (devuelve siempre el mismo pool genérico), por lo que Torre no
  puede traer vacantes web relevantes de forma confiable. Se mantiene su ventana amplia de 30 días
  y su ubicación "Worldwide / Remoto" cuando `place.anywhere` es true, y se conserva en el
  directorio para búsqueda manual (Torre sigue siendo la favorita del usuario por contratación
  LatAm).

---

## 2026-09-17 (sesión 5: GetOnBoard solo remotas + anti-bot Jobicy + render rápido) — CERRADA

**Requerimientos del usuario:**
1. GetOnBoard traía ofertas HÍBRIDAS (ej. Chile); deben ser SOLO remotas.
2. Jobicy abre una verificación anti-bot ("no soy un robot") que no avanza -> arreglar para que
   el proceso NO se pare.
3. El software toma demasiado tiempo en cada cambio -> optimizar.

**1. GetOnBoard solo remotas (CORREGIDO):**
- Causa raíz: el conector ignoraba los campos `remote` y `remote_modality` de la API.
- Fix en `connectors/getonbrd.py`: se leen `remote` (bool) y `remote_modality`
  ("fully_remote" | "remote_local" | "hybrid"). Regla: `fully_remote`/`remote_local` = remota;
  `hybrid` o `remote=false` = se DESCARTA. Se setea `Job.remote` para el filtro global.
- Verificado con sondeo real: antes salían hibridas (Chile); ahora 21/21 remotas.

**2. Jobicy / challenges anti-bot (CORREGIDO en 2 capas):**
- `report.py verify_link()`: un challenge anti-bot (200 con "just a moment"/"no soy un robot",
  o 503/520/521/526 de Cloudflare) YA NO cuenta como link muerto -> la oferta se conserva y el
  proceso avanza. Marcadores en `_BOT_CHALLENGE_MARKERS`.
- `fase2_autofill/autofill.py`: `_is_bot_challenge()` detecta el challenge; avisa UNA vez (consola
  + banner violeta en la propia pagina) y NO se cuelga: sigue monitoreando por si el usuario lo
  resuelve a mano, y rellena en cuanto desaparece.

**3. Optimización (NUEVO):**
- `run_daily.py`: al terminar, guarda la cache de filas en `reports/_cache_rows.json`.
- `dev_render.py` (NUEVO): re-renderiza el reporte desde la cache SIN re-consultar fuentes ni
  verificar links -> **~1.6 s** (antes: minutos). Uso: `python dev_render.py [--open]`.
- `report.py generate_report()`: nuevo flag `verify_links=False` (modo dev) y respeta el orden de
  `run_daily` (clave `order`) en vez de re-ordenar siempre por score.
- `run_daily.py`: marca `order` en cada fila tras el round-robin.

**BUGS de esta sesión (corregidos):**
- `getonbrd.py` quedó con líneas duplicadas/mal indentadas por ediciones repetidas -> reescrito
  limpio (via script temporal).
- `autofill.py`: `try:` mal indentado tras el edit -> corregido.

**PENDIENTE próxima sesión:**
1. Conector LinkedIn Guest API (público, sin login): trae ~30 ofertas por keyword+Colombia.
2. Revisar/arreglar `connectors/torre.py` (la API pública search.torre.co devuelve 404).
3. Ampliar masivamente `ats_companies.yaml`.

## 2026-09-17 (sesión 4: autofill arreglado + semáforo canal + filtros + spinner) — CERRADA

**Requerimientos del usuario:**
1. Botón "Autorrellenar" no funcionaba.
2. Retomar semaforización: AMARILLO=empleo formal, VERDE=freelance, VIOLETA=recién publicadas
   (violeta como marca de frescura, NO como reemplazo del color de canal).
3. Volver a poner los filtros arriba (Empleo formal / Freelance).
4. Al pulsar "Buscar nuevas ahora", mostrar un botón girando (spinner) mientras corre la búsqueda,
   para no tentar a pulsarlo de nuevo.

**BUG autofill (CORREGIDO):**
- Causa: `autofill.py` abría el **Chrome del sistema**; como el usuario tiene Chrome abierto,
  colisionaba (`TargetClosedError` / "Se está abriendo en una sesión de navegador existente").
- Fix: `_launch_browser()` ahora usa el **Chromium propio de Playwright** (instalado con
  `playwright install chromium`) con **perfil propio** `chrome_profile_pw` (independiente del
  Chrome del usuario). Fallback al Chrome del sistema solo si el de Playwright no está.
- Verificado: lanzado como lo hace el servidor, abre la ventana (7 procesos con `chrome_profile_pw`)
  y no colisiona con el Chrome abierto.

**BUG JS del reporte (CORREGIDO):**
- Error en consola: `Uncaught SyntaxError: Unexpected token ')'`. Causa: una línea huérfana
  `" (destacadas arriba las mas recientes).");` pegada al `catch` en `checkStatus()`, que rompía
  TODO el `<script>` (por eso ningún botón funcionaba). Eliminada. JS validado con `node --check`.

**Semaforización (CORREGIDA):**
- `run_daily.py` `_apply_freshness()`: ya NO sobreescribe `priority` con "violet"; conserva el
  color de canal (amarillo=empleo, verde=freelance) y solo marca `is_very_fresh`.
- `report_template.html`: nueva clase `tr.recent` = barra lateral violeta (antes el fondo entero
  se ponía lila y borraba el canal). El `<tr>` ahora es `class="{{item.priority}} {% if
  item.is_very_fresh %}recent{% endif %}"`. Añadida leyenda de colores.

**Filtros + spinner (NUEVOS):**
- `report_template.html`: botones de filtro arriba (Todos / Empleo formal / Freelance) que
  muestran/ocultan filas por canal (clase activa resaltada).
- El botón "Buscar nuevas ahora" ahora muestra un **spinner** girando y se **deshabilita** mientras
  la búsqueda corre; se reactiva al terminar (sondas cada 3 s mientras corre, 15 s en reposo).
- NOTA: `report.py` reordena `jobs` por score al final (línea ~66), lo que DESHACE el round-robin
  por frescura+fuente de `run_daily.py`. Revisar en próxima sesión si se quiere conservar ese orden.

**Trampa encontrada:** el `<tr>` del template seguía con el formato viejo (mi edición previa no
prendió); se reaplicó y se validó con render aislado.

## 2026-09-17 (sesión 3: métrica rápido+varias fuentes + importador de fuentes) — CERRADA

**Métrica de éxito declarada por el usuario:** el software se mide por las **postulaciones más
rápidas** listadas y por venir de **VARIAS fuentes**, no de una sola.

**Cambios hechos:**
- `run_daily.py`: nuevo orden del reporte alineado con la métrica:
  `_order_by_freshness_and_source_diversity()` -> bloque 1 (muy frescas) y bloque 2 (resto),
  cada uno con **round-robin por fuente** (las filas alternan fuentes por score, así el top no lo
  copa el ATS). `_source_coverage()` calcula cuántas fuentes distintas aportaron (y cuántas entre
  las muy frescas). La cabecera del reporte ahora lo muestra: "…desde N fuentes (a, b, c). Total
  de fuentes con resultados: M."
- `platform_discovery.import_platforms(entries, source)`: importa una lista (nombre, url) y **AÑADE
  SOLO LAS NUEVAS**, ignorando repetidas; refresca `last_seen` de las ya conocidas. `known_domains()`
  coteja contra semillas estáticas + candidatas guardadas. `_guess_category()` y `_label_for_domain()`.
- `import_sources.py` (NUEVO): lee `sources_to_import.txt` (o `--url`), parsea `Nombre | url` o
  `solo_url`, y llama a `import_platforms`. Idempotente.
- `sources_to_import.txt` (NUEVO): donde el usuario pega sus listados periódicos de fuentes.
- `local_server.py`: al iniciar, además de `refresh_if_stale()`, ahora **importa `sources_to_import.txt`**
  (solo nuevas) en segundo plano.

**Verificado:**
- Lógica de orden probada: bloque fresco ordenado `ats0, job0, rem0, wwr0` (4 fuentes distintas
  arriba), luego continúa intercalando. `_source_coverage` correcta.
- Importador probado: 1ª pasada "3 nuevas, 2 repetidas ignoradas"; 2ª pasada "0 nuevas, 5 repetidas
  ignoradas". Idempotente. Fuentes de prueba borradas de la DB.
- `py_compile` OK en `run_daily.py`, `platform_discovery.py`, `local_server.py`, `import_sources.py`.
- BUG menor: `import_sources.py` salió con prefijo corrupto `no d` al inicio -> corregido
  (reescritura binaria). Compila OK.

**Sondeo de fuentes LATAM (scripts temporales, YA BORRADOS):**
- `search.torre.co/opportunities/_search/` ahora responde **404** -> la API pública de Torre cambió.
  Por eso Torre aporta poco/0; revisar `connectors/torre.py`.
- **LinkedIn Jobs Guest API** (`linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search`) responde
  **200 sin login** y devuelve ~30 tarjetas por keyword+ubicación (probado con "Colombia"). Candidata
  fuerte para añadir como conector (pendiente).
- GetOnBoard: endpoints search + categorías OK. HN Who's Hiring (Algolia) OK.
- Bloqueadas: workana, fiverr, toptal, computrabajo, indeed-rss, nubela.

**PENDIENTE:**
1. Crear conector **LinkedIn Guest API** (público, sin login) para LatAm/Colombia.
2. Revisar/arreglar `connectors/torre.py` (la API pública devuelve 404).
3. Ampliar masivamente `ats_companies.yaml` (camino a "cientos de sitios").

## 2026-09-16 (sesión 2: quitar violeta + ampliar fuentes formal y freelance) — CERRADA

**Lo que pidió el usuario esta sesión:**
1. Quitar la etiqueta de texto "VIOLETA · MUY FRESCA" (sobraba el texto; el color de frescura bastaba).
2. El frente freelance dependía casi solo de Freelancer.com: AMPLIAR fuentes (no puede ser un solo sitio).
3. Reforzar el frente de EMPLEO FORMAL (casi no salían frescas).
4. Revisar errores del `report_template.html`.
5. Botón "Autorrellenar": que la pestaña puente se CIERRE SOLA tras abrir la ventana real.

**Cambios hechos:**
- `report_template.html`: ELIMINADO el texto "VIOLETA · MUY FRESCA" y todo el texto "violeta"
  (queda solo el color lila + barra lateral + badge de tiempo "⏱ lanzada hace X h"). Sin caracteres
  corruptos (0 `\ufffd`). Render Jinja2 validado.
- `report_template.html`: el botón "Autorrellenar" ya NO es un enlace `target=_blank`, sino un
  `<button data-autofill-url>` que hace `window.open(...)`; así la pestaña puente puede cerrarse.
- `local_server.py` (`/autofill`): la página puente ahora se **autocierra** (`window.close()` a los
  2 s) y, si el navegador bloquea el cierre, muestra un botón "Cerrar esta pestaña". Ya no muestra
  el mensaje viejo "nunca se envia automaticamente".
- `connectors/ats.py` (NUEVO): conector genérico de **ATS públicos** (Greenhouse/Lever/Ashby) para
  empresas remote-first. Lee el catálogo `ats_companies.yaml`. Es la mayor mina nueva de empleo
  formal fresco: con ~30 empresas dio **10 vacantes de rol relevante en 24h** y **89 en 72h**.
- `ats_companies.yaml` (NUEVO): catálogo de empresas con ATS (slugs VERIFICADOS por sondeo):
  Greenhouse: stripe, gitlab, remotecom, reddit, discord, dropbox, vercel, figma, calendly, twilio,
  cloudflare, elastic, instacart, affirm, robinhood, coinbase, binance, bitso. Ashby: openai, ramp,
  vanta, replit, linear, sardine, gamma, watershed, posthog, supabase, neon, clerk, render.
  Lever: toptal. (Fácil de ampliar: añadir `{ats, slug, name}`.)
- `connectors/freelancer.py`: AMPLIADO con 10 consultas por palabra clave (web dev, wordpress, react,
  node, python, php, frontend, backend, full stack, shopify) + dedup por id. Pasó de **98 a 250
  proyectos** en 24h desde la misma API (145 relevantes y elegibles para Colombia).
- `connectors/__init__.py`: registrado `ATSConnector` en `EMPLOYMENT_CONNECTOR_TYPES`.
- `platform_directory.py`: marcadas Greenhouse/Lever/Ashby como integradas.

**Sondeo de APIs (scripts temporales, BORRAR):** `_probe_fuentes.py`, `_probe_slugs.py`,
`_probe_slugs2.py`, `_probe_freelance.py`. Resultados: Greenhouse/Ashby/Remotive/getonbrd OK.
Bloqueadas: Workana(403 Cloudflare), Upwork RSS(403), Reddit(403), WWR JSON(403), GitHub Jobs(muerto).

**Resultado real de la corrida (706 ofertas consultadas):**
- Empleo formal: 20 vacantes relevantes aptas Colombia de 706 totales; el ATS aportó **342 ofertas**
  (Stripe, GitLab, OpenAI, Vercel, Coinbase, Figma, etc. ya aparecen).
- Freelance: **157 elegibles**; Freelancer.com pasó de 98 → **257 proyectos** con las 10 consultas.
- Reporte `report_2026-09-16.html`: 175 filas, 177 botones Autorrellenar, 0 "VIOLETA"/"violeta".

**BUG del botón Autorrellenar (CORREGIDO):**
- El botón hacía `window.open(url, "autofill_puente", "width=420,height=240,noopener=no")`. El
  argumento `noopener=no` es INVALIDO y rompia/ignoraba la llamada -> no abria nada.
- Fix en `report_template.html`: `window.open(url, "autofill_puente", "width=460,height=280")`
  (features validas) + respaldo: si `win` es null/closed, `window.location.href = url`.
- Se dejo el nombre propio (no `_blank`) para que la pestana puente pueda autocerrarse con
  `window.close()`.
- Si aun asi no abre: suele ser el BLOQUEADOR DE POPUPS del navegador; permitir emergentes de
  `127.0.0.1:8765`. Verificacion manual: abrir
  `http://127.0.0.1:8765/autofill?url=https%3A%2F%2Fexample.com` (debe abrir y autocerrarse).

**BUG "Autorrellenar abre en blanco" (CORREGIDO):**
- Sintoma: al pulsar Autorrellenar la pestana puente abria pero quedaba BLANCA y se cerraba sola;
  la ventana real de Chrome del autofill NUNCA aparecia.
- Causa raiz: `autofill.py` usa perfil persistente `fase2_autofill/chrome_profile`. Habia **9 procesos
  chrome.exe zombie** usando ese perfil (de intentos previos). Chrome no puede abrir una ventana
  nueva si el perfil esta tomado -> Playwright lanzaba
  `TargetClosedError: Target page, context or browser has been closed` -> la pestana puente moria.
- Por que se generaban los zombies: al cerrar la ventana de autofill el script salia del bucle
  `while True` SIN cerrar el contexto de Playwright (`browser.close()`), dejando el perfil bloqueado.
- Fix en `fase2_autofill/autofill.py`:
  (1) el bucle ahora esta en `try/finally` y SIEMPRE hace `browser.close()` al salir;
  (2) si el lanzamiento falla por perfil ocupado, imprime un mensaje claro en vez de morir en silencio.
- Limpieza aplicada: se mataron los 9 chrome.exe con `chrome_profile`; servidor local reiniciado.
- Receta si vuelve a pasar (limpiar zombies):
  `Get-CimInstance Win32_Process -Filter "name='chrome.exe'" | Where-Object { $_.CommandLine -like '*chrome_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }`

**PENDIENTE / NOTA:**
- El pipeline completo con ATS tarda >2 min; correr con paciencia (o en segundo plano).
- Ampliar `ats_companies.yaml` y las `SEARCH_QUERIES` de freelancer con más entradas cuando se quiera.
- BORRAR los `_probe_*.py`, `_diag_torre.py`, `_run_autofill.py` cuando ya no se necesiten.

## 2026-09-16 (sesión 1: Torre + fuentes similares LatAm + frescura violeta) — CERRADA

**Requerimientos de esta sesión (guardados también en IDEA.md):**
1. Excepción Torre (ventana 30 d) por alta contratación LatAm -> buscar plataformas SIMILARES
   (redes profesionales / bolsas tech LatAm) y anadirlas. Evitar LinkedIn/Upwork (ToS/login).
2. Frescura: las mas importantes son las recien lanzadas. El reporte debe refrescar con F5 e
   incluir postulaciones nuevas. Marcar en VIOLETA las publicadas hace <= 8 h; marcar 8-24 h con
   popup "lanzada hace X horas". Modo asincrono AUTORIZADO. Env var `MINILOAN_FRESH_HOURS` (8).

**Diagnóstico Torre (`connectors/torre.py`) — YA REGISTRADO:**
- Registrado en `connectors/__init__.py`; probado aislado devuelve 8 ofertas, pero de roles NO
  relevantes (brand/forex/pharma) -> `is_relevant_role` las descarta todas. Causa: la API publica
  POST ordena por relevancia e ignora `offset`. Hasta hoy Torre NO aporta vacantes al reporte.
- Corrida real 2026-09-16: `[torre] 8 ofertas encontradas` (ya aparece en el log, confirmado).

**Sondeo de APIs publicas (scripts temporales `_diag_torre.py`, `_probe_*.py`):**
- Similares a Torre que funcionan sin auth (ATS de empresas remote-first): Greenhouse
  (`boards-api.greenhouse.io/v1/boards/{slug}/jobs`), Lever (`api.lever.co/v0/postings/{slug}?mode=json`,
  ya mostro locations LatAm), Ashby (`api.ashbyhq.com/posting-api/job-board/{slug}`).
- Descartadas: hiring.lat, findjobit, remotejobs.lat, remoto.dev, deel, remote.com, toptal API,
  wellfound, github jobs.

**Frescura + refresco en vivo — IMPLEMENTADO Y VERIFICADO:**
- `run_daily.py`: `FRESH_HOURS` (env `MINILOAN_FRESH_HOURS`, default 8) + `_hours_since()` +
  `_apply_freshness()` que marca `priority="violet"` y `freshness_label` en cada fila. Orden:
  primero las muy frescas, luego canal y score. Añadido `--no-open` (para el refresco del servidor).
- `report_template.html`: CSS `tr.violet` (con barra violeta), badge `.fresh-badge`
  ("VIOLETA · MUY FRESCA" y "⏱ lanzada hace X h"), popup con `title=freshness_label`, boton
  "🔄 Buscar nuevas ahora" y script de auto-refresh (sondea `/refresh-status` cada 15 s y recarga
  si `report_mtime` cambia).
- `local_server.py`: refresco en vivo asincrono. `GET /refresh` lanza `run_daily.py --no-open
  --no-refresh-catalog` en un hilo daemon; `GET /refresh-status` devuelve
  `{running, last_started, last_finished, last_error, runs, report_mtime}`.
- Verificado: reporte 2026-09-16 con **25 filas violeta**, 25 badges "MUY FRESCA", 69 etiquetas de
  frescura, boton y script presentes. Servidor local OK (`/profile` 200, `/refresh-status` JSON).
- Sintaxis validada (`ast.parse`) en `run_daily.py`, `local_server.py`, `report.py`.

**PENDIENTE:**
1. Crear conector ATS generico (Greenhouse/Lever/Ashby) como fuente similar a Torre.
2. BORRAR scripts temporales `_diag_torre.py`, `_probe_*.py`, `_probe_sources.py` al terminar.
3. Opcional: auto-refresh tambien por meta-tag para quien no use el servidor local.

## 2026-08-07 (filtro solo remoto)
- El frente freelance ahora descarta antes de puntuar ofertas híbridas, presenciales o que exijan
  reubicación. Las ofertas remotas se conservan sin filtrar por continente o país de publicación.
- Ejecución previa a 168 horas: Freelancer aportó 28 proyectos web remotos; Remotive aportó 2
  oportunidades web de aplicación directa; Workana mantuvo su bloqueo externo 403 sin afectar el
  reporte.

## 2026-08-07 (fuentes freelance globales y acceso)
- Se añadió Remotive como fuente pública mundial de oportunidades de software, contratos y freelance
  con aplicación directa, sin usar cuentas ni credenciales. El frente freelance ahora consulta
  Freelancer, Remotive y Workana (esta última puede seguir bloqueada externamente por 403).
- El reporte cambió a “Oportunidades freelance y contrato web” e incorpora la columna **Acceso**:
  identifica explícitamente Freelancer como posible uso de créditos y Remotive como aplicación
  directa. Así se puede evitar abrir primero oportunidades que exijan pago en plataforma.
- No se integró inicio de sesión ni scraping de LinkedIn: su acceso automatizado con credenciales
  puede provocar bloqueos de cuenta y no es requerido para ampliar el descubrimiento global.

## 2026-08-07 (volumen, prioridad regional y reportes conectados)
- Diagnóstico real: con `--min-score 0` se identificaron 17 vacantes de empleo web remoto relevantes
  en 72 horas; el umbral anterior de 30 mostraba solo 2. El umbral predeterminado pasó a 15 y el
  reporte conserva un mínimo de 10 candidatas, siempre ordenadas por score.
- El filtro de rol ahora lee también la descripción y la elegibilidad regional reconoce países y
  expresiones de Latinoamérica/Sudamérica en español e inglés. Se añadió consulta no bloqueante a
  Get on Board como fuente regional; si su API pública no devuelve datos, el resto del pipeline
  continúa sin fallar.
- `run_freelance.py` devolvió 28 proyectos web relevantes de Freelancer en 24 horas. Workana siguió
  bloqueado con 403. El reporte de empleo muestra un enlace verde al reporte freelance semaforizado,
  y `iniciar.cmd` actualiza los dos frentes.
- El script de autofill ya no espera obligatoriamente un clic previo cuando la URL abre directamente
  un formulario identificable por email/teléfono. La extensión y el script Python compilaron sin
  errores; recargar la extensión en `chrome://extensions` sigue siendo necesario después de cambios.

## 2026-08-05 (prueba de autofill y operación autónoma)
- En una postulación real se confirmó que el autofill completa los campos básicos, pero formularios
  como Greenhouse pueden presentar preguntas dentro de contenedores y comboboxes personalizados.
  Se amplió `autofill_extension.js` para leer el texto de la pregunta cercana y operar comboboxes
  para datos explícitos del perfil, como ubicación y autorización laboral. La sintaxis se validó
  con `node --check`.
- Consentimiento de datos, adaptaciones, expectativa de compensación, fuente de la vacante y
  preguntas técnicas permanecen manuales hasta que el usuario confirme valores reutilizables.
- Creada `GUIA_DE_USO.md` con el paso a paso autónomo para los dos frentes, servidor local y
  extensión Chrome.

## 2026-08-05 (dos frentes independientes confirmados)
- **Frente de postulaciones:** `run_daily.py` busca únicamente vacantes de empleo remoto para
  web/full-stack/frontend/backend en RemoteOK, Himalayas, Jobicy, Arbeitnow y We Work Remotely.
  Conserva el reporte `report_YYYY-MM-DD.html` y el autofill asistido de Chrome para postular.
- **Frente freelance:** `run_freelance.py` busca proyectos en Freelancer.com y Workana, y genera
  `freelance_YYYY-MM-DD.html` con el semáforo aplicado a toda la fila. No se mezcla con empleo.
- Validación del frente de postulaciones: 15 vacantes web remotas relevantes de 295 ofertas
  consultadas en 24 horas; Workana no fue consultado en esa ejecución.

## 2026-08-05 (frente freelance separado)
- Implementado segundo frente para proyectos freelance estilo Upwork: `run_freelance.py` consulta
  la API pública de Freelancer.com y el listado público de Workana, sin iniciar sesión ni enviar
  propuestas automáticas.
- El filtro prioriza desarrollo web/full-stack, frontend (React/Vue/Angular), backend
  (Python/Django/Node/PHP), WordPress/WooCommerce/Shopify/e-commerce.
- Genera `reports/freelance_YYYY-MM-DD.html`, separado del reporte de empleo remoto, con
  semáforo de prioridad: verde (mejor afinidad y menor competencia), amarillo (revisar) y rojo
  (menor prioridad). Incluye presupuesto y número de propuestas cuando Freelancer.com lo publica.
- Validación real: Freelancer.com devolvió 99 proyectos activos; 15 fueron relevantes y el reporte
  generado tuvo 10 verdes, 3 amarillos y 2 rojos. Workana sigue respondiendo 403 por su anti-bot,
  pero el frente continúa operando con Freelancer.com.
- Uso: `python run_freelance.py --hours 24`.

## 2026-08-05 (autofill de Chrome validado)
- Se inició `local_server.py --report report_2026-08-05.html`; el reporte y `GET /profile`
  respondieron correctamente en `http://127.0.0.1:8765`.
- La extensión local se cargó en Chrome desde `fase2_autofill`. Chrome inicialmente la rechazó por
  la carpeta `__pycache__` generada por Python; se eliminó. No debe recrearse dentro de esa
  carpeta antes de usar "Cargar descomprimida".
- Prueba real sobre un formulario de Greenhouse: al pulsar la extensión se completaron
  correctamente First Name, Last Name, Email y Phone (insignia `4`). La extensión no envía el
  formulario.
- El perfil ahora incluye ubicación Pasto, Nariño, Colombia; autorización laboral para EE. UU.;
  no requiere patrocinio de visa; `male`; no veterano; y sin discapacidad. La extensión reconoce
  campos de texto, `select` nativos y radios para estos datos, además de experiencia e inglés.
- Después de cambiar `autofill_extension.js`, recargar la tarjeta de la extensión desde
  `chrome://extensions` antes de repetir la prueba.
- Pendiente: identificar la ruta local del CV PDF. Por la seguridad del navegador, una extensión
  no puede adjuntar archivos automáticamente; el usuario debe confirmarlo en el selector de
  archivos de Chrome.

## 2026-08-05 (retomado, sesión 3)
- `fase2_autofill/profile_data.json` ya tiene datos reales del usuario (nombre, email, teléfono,
  portfolio, GitHub, LinkedIn, resumen profesional, años de experiencia, nivel de inglés). Ya no
  contiene placeholders — el autofill es funcional de punta a punta.
- Preparada prueba end-to-end del autofill contra una oferta real del reporte del día
  (`reports/report_2026-08-05.html`, ej. una vacante de Jobicy) usando
  `python fase2_autofill/autofill.py "<apply_url>"`.

## 2026-08-05 (retomado, sesión 2)
- **Bug crítico corregido**: `verify_link()` descartaba TODAS las ofertas porque Jobicy responde
  403 a cualquier request no-navegador (protección anti-bot/TLS fingerprinting), aunque el link
  funciona bien en un navegador real. Ahora 401/403/429 se tratan como "no verificable" (se asume
  válido) en vez de "muerto". Esto es lo que causaba el reporte con "0 ofertas verificadas".
- Agregado fallback en `run_daily.py`: si ninguna oferta supera `--min-score`, se muestran igual
  las 15 mejores disponibles (con aviso visible en el reporte) en vez de dejarlo vacío. También se
  amplía automáticamente la ventana de búsqueda (24h → 72h → 168h) si hay muy pocas ofertas
  relevantes.
- Agregado filtro **remoto-only**: `Job.remote` (bool) + `is_remote_job()` en `scoring.py`
  descartan ofertas híbridas/presenciales. Arbeitnow es la única fuente que mezcla empleos
  presenciales (bolsa alemana); su conector ahora usa el flag `remote` real de la API. Las demás
  fuentes son 100% remotas por naturaleza, más un filtro de palabras clave
  (hybrid/onsite/presencial) como red de seguridad adicional.
- Habilitado `autoescape=True` en Jinja2 (`report.py`): corrige un bug de HTML roto (comandos con
  comillas embebidas rompían los atributos `title`/`data-cmd`) y un riesgo de XSS (títulos/empresas
  vienen de APIs externas y se renderizaban sin escapar).
- Reporte HTML ahora incluye columna **"Autocompletar (asistido)"** por oferta: comando listo para
  copiar (`python fase2_autofill/autofill.py "<apply_url>"`) + botón de copiar al portapapeles.
- `fase2_autofill/autofill.py`: agregado mecanismo de **aprendizaje persistente** en
  `profile_data.json` (`learned_fields`). Cualquier campo de texto que el usuario llene
  manualmente y no sea uno de los campos fijos (nombre, email, teléfono, portfolio, GitHub,
  LinkedIn, resumen) se guarda normalizado por su `name`/`id`/`placeholder` y se reutiliza
  automáticamente en futuras postulaciones con un campo de nombre similar (ej. salario esperado,
  años de experiencia, status migratorio). También refresca los campos fijos si el usuario los
  edita. Nunca envía el formulario automáticamente (sin cambios en esa garantía).

## 2026-08-05 (retomado)
- Dependencias ya estaban instaladas en `.venv`; primera ejecución real (`python run_daily.py`)
  confirmó que el pipeline corre de punta a punta sin errores fatales.
- **Bug encontrado y corregido**: los conectores traían ofertas de *todas* las categorías (legal,
  salud, ventas, etc.), no solo desarrollo web, porque no existía ningún filtro por rol. Se agregó
  `is_relevant_role()` en `scoring.py` (keywords: web developer, frontend, backend, fullstack,
  software engineer, React/Vue/Angular/Node/PHP/WordPress dev, etc.) y se aplica en `run_daily.py`
  antes del scoring. Antes: 0 ofertas relevantes evaluadas de 295 encontradas. Después: 34 ofertas
  relevantes correctamente identificadas.
- Verificado con ventanas más amplias (`--hours 72 --min-score 20`) que el score máximo real de las
  ofertas dev disponibles ese día fue 15/100 (solo señal bilingüe): ninguna de las ofertas
  recientes es explícitamente LatAm-eligible, de empresa curada, o con historial — por lo tanto
  el reporte queda vacío legítimamente ese día. No es un bug, es el filtro de calidad funcionando
  como se diseñó (`--min-score` default 30).
- Fuentes con 0 resultados hoy por causas externas (no son bugs del conector):
  - `remoteok`: API solo devuelve un lote fijo de ~100 ofertas más recientes; ninguna cayó dentro
    de la ventana exacta de 24h en el momento de la ejecución.
  - `wwr`: el RSS público no se ha actualizado en ~2 semanas al momento de la ejecución (fuente
    externa, fuera de nuestro control).
  - `workana`: bloqueo 403 (probable protección anti-bot/Cloudflare); el conector maneja el error
    con gracia y no rompe el resto del pipeline. Pendiente evaluar si vale la pena mantenerlo.
- Reporte generado y verificado: `reports/report_2026-08-05.html` (0 ofertas ese día, comportamiento
  esperado dado lo anterior).
- Pendiente: considerar si agregar un fallback (ampliar ventana automáticamente si hay muy pocos
  resultados) o notificar al usuario cuando el reporte queda vacío, en vez de solo imprimir por
  consola.

## 2026-08-05
- Definido el modelo compartido `Job` y la interfaz `BaseConnector` (`connectors/base.py`).
- Implementados los conectores de Fase 1: RemoteOK, Himalayas, Jobicy, Arbeitnow, We Work Remotely
  (RSS) y Workana (scraping del listado público).
- Implementado el motor de scoring (`scoring.py`) con las 4 señales acordadas y el historial de
  empresas en SQLite (`db.py`).
- Implementado el generador de reporte HTML con verificación de links (`report.py` +
  `report_template.html`).
- Implementado el entrypoint `run_daily.py` que conecta todo el pipeline.
- Implementado el prototipo de Fase 2 (`fase2_autofill/autofill.py`) con autofill semi-automático
  (nunca auto-envía).
- Creados `IDEA.md` y esta bitácora.
- Pendiente: instalar dependencias y correr una primera ejecución real para validar el reporte.

