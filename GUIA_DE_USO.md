# Guía de uso diario

## Flujo rápido

Desde PowerShell ejecuta:

```powershell
cd C:\xampp\htdocs\buscaChambas\job-latam-finder
.\iniciar.cmd
```

También puedes abrir `iniciar.cmd` con doble clic. La interfaz aparece usando el último reporte
disponible y las ofertas se actualizan en segundo plano. El conector ATS puede tardar varios minutos,
pero ya no bloquea la apertura de la aplicación.

### Ver los datos desde el teléfono u otra máquina (misma WiFi)

El servidor solo escucha en `127.0.0.1` (esta máquina). Para abrirlo a la red, en `local_server.py`
cambia `("127.0.0.1", 8765)` por `("0.0.0.0", 8765)` y entra desde el móvil a
`http://IP_DE_TU_PC:8765/report_YYYY-MM-DD.html`. (Hazlo solo en redes de confianza.)

## Fuentes que alimentan el reporte

- **Empleo formal**: RemoteOK, GetOnBoard, Himalayas, Jobicy, Arbeitnow, We Work Remotely (Full-Stack, Front, Back, DevOps), Remotive,
  AI Dev Board, Torre, Working Nomads, NoDesk, Jobspresso, **LinkedIn (Remoto LatAm estricto)**, **GitHub Jobs (vagas abiertas en repositorios LatAm)**
  y **ATS públicos (Greenhouse/Lever/Ashby)** vía `ats_companies.yaml`.
- **Freelance**: Freelancer.com (búsquedas por palabra clave, web dev + marketing), Workana,
  PeoplePerHour, Truelancer, Freelancermap, Remotive y vacantes PJ/contrato de GitHub.
- **Marketing** (canal propio en el reporte, color cian): e-commerce (Shopify/WordPress/WooCommerce)
  y marketing digital (SEO, SEM, PPC, Google/Facebook Ads, content, social media, email, growth,
  branding...), desde empleo formal + freelance. Usa una ventana ampliada (72h por defecto,
  configurable con la variable de entorno `MINILOAN_MARKETING_WINDOW_HOURS`).

### Renovar fuentes pegando una lista (añade solo las nuevas)

Pega tus fuentes periódicamente en `sources_to_import.txt` (una por línea, en formato
`solo_url` o `Nombre | url`). Al **iniciar el servidor** se leen automáticamente: las que **ya
existen se ignoran** y solo se **añaden las nuevas**. También puedes importarlas a mano:

```powershell
cd C:\xampp\htdocs\buscaChambas\job-latam-finder; `
.\.venv\Scripts\python.exe import_sources.py
```

O una sola fuente suelta:

```powershell
.\.venv\Scripts\python.exe import_sources.py --url https://nuevafuente.com --name "Nueva Fuente"
```

Es idempotente: puedes pegar listas enormes con muchas repetidas; el software coteja y solo
registra lo nuevo. Tras importar puedes vaciar `sources_to_import.txt` (ya quedó guardado en
`platform_catalog.db`).

### Métrica del software: rápido + varias fuentes

El reporte se ordena para postular **rápido** y con **diversidad de fuentes**: primero las muy
frescas (violeta), y dentro de cada bloque las filas se **intercalan por fuente** (round-robin),
de modo que el top no lo copa un solo sitio (p. ej. el ATS, que trae cientos). La cabecera del
reporte indica cuántas **fuentes distintas** aportaron a las muy frescas y cuántas hay en total.

### Cómo ampliar fuentes (fácil)

- **Empleo por ATS**: añade líneas a `ats_companies.yaml` con el formato
  `- { ats: greenhouse, slug: <empresa>, name: <Nombre> }`. El slug de Greenhouse es el subdominio de
  `job-boards.greenhouse.io/<slug>`; para Lever, `jobs.lever.co/<slug>`; para Ashby,
  `jobs.ashbyhq.com/<slug>`. Las entradas inválidas se ignoran (no rompen nada).
- **Freelance (Freelancer.com)**: añade términos a `SEARCH_QUERIES` en `connectors/freelancer.py`
  (cada término es una consulta más; multiplica el volumen y la diversidad).

## Preparación

1. Abre PowerShell en la carpeta `job-latam-finder`.
2. Si es la primera vez en un equipo, crea e instala el entorno:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

3. En usos posteriores, ejecuta los comandos con ` .\.venv\Scripts\python.exe`.

## Frente 1: vacantes de empleo y postulación asistida

1. Genera las vacantes remotas web/full-stack. El umbral predeterminado es 15 y el reporte
   conserva al menos 10 candidatas para que no queden ocultas opciones que vale la pena revisar:

```powershell
.\.venv\Scripts\python.exe run_daily.py --hours 24
```

2. Abre el reporte generado en `reports\report_YYYY-MM-DD.html`. Prioriza empleadores con
   apertura a Latinoamérica/Sudamérica, en inglés y español, y empresas con historial positivo
   de contratación regional. La fuente Get on Board se consulta como bolsa regional cuando su
   API pública tiene publicaciones disponibles.
3. El enlace verde **Ver proyectos freelance** abre `reports\freelance_YYYY-MM-DD.html`, donde
   cada proyecto aparece con fila verde, amarilla o roja. Ejecuta antes el frente freelance, o usa
   `iniciar.cmd`, para tener ambos reportes actualizados.
4. Para que la extensión de Chrome lea el perfil, deja este servidor ejecutándose en otra terminal:

```powershell
.\.venv\Scripts\python.exe local_server.py --report report_YYYY-MM-DD.html
```

5. Abre `http://127.0.0.1:8765/report_YYYY-MM-DD.html`.
6. En la oferta elegida, lee requisitos, país permitido y preguntas antes de iniciar la postulación.
7. Abre uno o varios formularios de empresas. La extensión **Autocompletar postulaciones local**
   detecta y rellena automáticamente cada pestaña, incluidos formularios que aparecen después de
   pulsar **Apply** o dentro de un iframe. El icono sirve para reintentar manualmente; su insignia
   muestra la cantidad de campos y `!` indica que el servidor local no está disponible.
8. Revisa nombre, email, teléfono, ubicación, enlaces y cualquier respuesta autocompletada. Adjunta
   el CV manualmente: Chrome no permite que una extensión seleccione archivos locales.
9. Responde personalmente consentimiento, términos de privacidad, expectativa salarial y preguntas
   técnicas que no estén explícitamente configuradas en `fase2_autofill\profile_data.json`.
10. Envía el formulario solo después de revisar todo. La extensión nunca lo envía por sí sola.

### Instalar o recargar la extensión

1. Abre `chrome://extensions`.
2. Activa **Modo de desarrollador**.
3. La primera vez, pulsa **Cargar descomprimida** y selecciona `fase2_autofill`.
4. Si cambiaste archivos de la extensión, pulsa el icono de recarga de su tarjeta antes de usarla.
   Después de actualizar a la versión 1.2.0, esta recarga es obligatoria para conceder acceso a
   las páginas de oferta. Actualiza también las pestañas que ya estaban abiertas. Si Chrome muestra
   **Acceso al sitio**, selecciona **En todos los sitios**.
5. Si Chrome rechaza la carga por una carpeta `__pycache__`, elimina esa carpeta de `fase2_autofill`
   y vuelve a cargar la extensión.

## Frente 2: oportunidades freelance y contrato globales

1. Genera el reporte de proyectos:

```powershell
.\.venv\Scripts\python.exe run_freelance.py --hours 24
```

La ventana es estrictamente de 24 horas y no se amplía por falta de resultados. Tanto empleo formal
como freelance deben ser remotos y aceptar postulantes ubicados en Colombia; una vacante de Chile
se conserva si también está abierta a Colombia, Latinoamérica o globalmente.

2. Abre `reports\freelance_YYYY-MM-DD.html`. El directorio incluye la red completa de plataformas
   para consulta manual; el recolector automático consulta actualmente Freelancer, Remotive,
   Workana, Guru y PeoplePerHour.
3. Revisa la columna **Acceso** antes de abrir una oportunidad: Freelancer puede requerir créditos;
   Remotive es aplicación directa y no consume créditos de esta herramienta.
4. El filtro descarta antes de mostrar ofertas híbridas, presenciales o con reubicación obligatoria.
   Una oferta remota es válida sin importar el país o continente desde el que se publique.
5. La semaforización representa modalidad: verde para freelance y amarillo para empleo formal.
   El score técnico ordena los resultados, pero no cambia su modalidad.
6. Abre el proyecto y prepara/envía la propuesta manualmente en la plataforma. Este frente no usa
   el autofill de formularios de empleo ni se mezcla con el reporte de vacantes.
7. Para actualizar ambos frentes de una vez, ejecuta `iniciar.cmd` desde el Explorador o PowerShell.

## Valores a actualizar

- Perfil de autofill: `fase2_autofill\profile_data.json`.
- Datos aprendidos de campos de texto: sección `learned_fields` dentro del mismo archivo.
- Reglas de selección de empleo: `scoring.py`.
- Filtros del frente freelance: `run_freelance.py`.
- Directorio de plataformas: `platform_directory.py`. Las fuentes marcadas como integradas en el reporte
   tienen conector automático; el resto queda disponible mediante enlace para búsqueda manual, sin
   automatizar inicio de sesión, pagos, propuestas ni postulación.
- Secciones nuevas al final del reporte: **Agencias de staffing LATAM** (BairesDev, Revelo,
   BEON.tech, Toptal, Andela, Talently, LatamCent, TECLA, Nearsure, Turing, Jobsity, Encora,
   Softtek) y **Agencias de staffing ecommerce y marketing** (Storetasker, MarketerHire,
   GrowthAssistant, PartnerHero, SupportNinja, ModSquad, Virtual Latinos, etc.). Son búsqueda
   manual LATAM: no se automatizan (login/invitación), pero son la vía de alta contratación LatAm.
- El directorio crece por tandas y no duplica plataformas. Las entradas sin conector automático quedan
   disponibles como enlaces de consulta manual; la marca integrada solo aparece cuando existe un
   conector activo en el registro central de `connectors\__init__.py`.

## Problemas frecuentes

- Insignia `!` en la extensión: confirma que el servidor local sigue abierto y que
  `http://127.0.0.1:8765/profile` muestra el perfil.
- La extensión no llena un campo: completa la respuesta manualmente; si es recurrente, agrega un
  valor explícito al perfil y adapta la regla de campo.
- Workana muestra `403`: es una protección externa; el reporte freelance continúa con Freelancer.com.
- El botón "Autorrellenar" abre dos ventanas o se queda en `about:blank`: son perfiles de navegador
  bloqueados por un autofill previo colgado. Cierra las ventanas de Chrome de `chrome_profile` /
  `chrome_profile_pw`, borra esas carpetas y reintenta. Las fuentes freelance (Freelancer.com,
  Freelancermap, PeoplePerHour, Truelancer) abren directo en tu navegador normal (no Playwright)
  por su verificación anti-bot.