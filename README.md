# buscaChambas × Career-Ops (2026 Edition)

Motor personal de búsqueda de empleo remoto **cero ruido**, filtrado estrictamente para **Colombia / LATAM / Worldwide**, con adaptación real de CV PDF ATS-safe mediante **Gemini AI** y postulación asistida **Semi-Auto Turbo** (Human-in-the-Loop).

---

## 1. Posicionamiento Dual 2026 (Andres Caicedo)

El mercado remoto 2025–2026 cambió con la adopción masiva de IA en ingeniería:
- **68%** de los ingenieros senior en hubs de Colombia, México y Argentina ya reciben salario en **USD** desde empresas extranjeras.
- Los roles que combinan ingeniería de producto/software con **IA aplicada y automatización (LLM APIs, agentes, pipelines)** pagan una **prima salarial del +20% al +35%** sobre el desarrollo web tradicional.
- **Referencia salarial remota USA desde Colombia:** Mid \$3,500–\$5,500/mes · **Senior (4–7 años) \$5,000–\$8,000/mes** · Staff/Lead/AI \$8,000–\$12,500+/mes.

Por eso el software trabaja con **2 perfiles maestros ATS-safe** (1 columna, sin foto, inglés limpio, auto-generados en `cvs_maestros/`):
1. **Track A — `🚀 CV Product & Full-Stack`:** *Senior Product & Full-Stack Engineer — Python · Laravel · React · AWS · AI Workflows*
2. **Track B — `🤖 CV AI & E-Com`:** *AI Automation & E-Commerce Systems Engineer — LLM APIs · n8n · Shopify · Python*

---

## 2. Plataformas de Mayor Conversión para Talento LATAM (Cero Ruido)

### Tier 1 — Redes Curadas LATAM (mayor tasa de entrevista a oferta USD)
Pasan filtro técnico/inglés una sola vez y te conectan directo con startups USA con presupuesto aprobado y nómina/B2B lista:
- **Revelo** (`revelo.com`) — Colocación full-time en startups USA para seniors LATAM; maneja nómina y compliance.
- **Strider** (`onstrider.com`) — Startups USA Seed a Serie C con shortlisting en ~72h.
- **Howdy** (`howdy.com`) — Escuadrones nearshore integrados a startups de producto en horario EST/PST.
- **Lemon.io** (`lemon.io`) — Matching curado de alta conversión para contratos remotos con startups fondeadas.
- **Arc.dev** (`arc.dev`) — Red *Arc Verified* (foco en devs *AI-fluent* Full-Stack/Backend) + bolsa remota filtrable por LATAM.
- **Terminal** (`terminal.io`) — Equipos remotos senior en Colombia (ATS integrado en `ats_companies.yaml`).

### Tier 2 — Bolsas y ATS Directos (integrados en `buscaChambas` + Radar 24h)
- **ATS públicos directos (`ats_companies.yaml`):** Greenhouse, Ashby, Lever, Workable y SmartRecruiters (incluye empresas activas en Colombia como **Mimica, Wagmo, Terminal, Stack Builders, Gorilla Logic, BairesDev, Devsu, Resend, Remote.com, Deel, Oyster, Nubank, Bitso, Rappi**, etc.).
- **LinkedIn Jobs (API pública 24h):** Filtrado estrictamente para Colombia, LATAM, Worldwide y vacantes USA-to-LATAM reales.
- **Himalayas (paginado + filtro estricto de `locationRestrictions`):** Solo pasan vacantes `Worldwide` o con permiso explícito para Colombia/LATAM.
- **GetOnBoard (6 categorías reales):** Programación, Machine Learning/AI, Data Science, DevOps/QA, Innovation y Marketing Digital.
- **YC Hacker News (`Who is Hiring`):** Postulaciones directas con founders/CTOs de startups YC.
- **Google X-Ray ATS (24h en la barra Radar):**
  - Greenhouse: `site:boards.greenhouse.io ("Colombia" OR "Latin America" OR "LATAM") ("Python" OR "React" OR "Laravel" OR "Shopify" OR "AI")`
  - Ashby: `site:jobs.ashbyhq.com ("Colombia" OR "Latin America" OR "LATAM") ("Product Engineer" OR "Full Stack" OR "Python" OR "AI")`
- **Indeed & Wellfound / YC Work at a Startup:** Accesos directos 24h en la barra superior para pegar cualquier enlace en **`➕ Vacante externa`** y disparar Gemini CV + Autofill.

---

## 3. Pendientes Clave Fuera del Software (Recordatorio Persistente)

> Estos ajustes aparecen automáticamente como **recordatorio interactivo en la parte superior de la aplicación** en cualquier equipo donde la ejecutes (guardado en `checklist_pendientes.json`). Márcalos como completados conforme los vayas terminando y sincroniza con `sincronizar.cmd`.

### ✅ Ajuste 1: Alinear LinkedIn con tus nuevos CVs 2026
- **Titular recomendado:**
  `Senior Product & Full-Stack Engineer | Python · React · Laravel · AWS | AI Workflows & E-Commerce Automation`
- **Unificar fechas exactas y etiquetas de contrato** (para evitar alertas de solapamiento ante recruiters USA):
  - **Nariño Departmental Health Institute** — `Jan 2024 – Dec 2026` *(Senior Product & Full-Stack Engineer / Tech Lead)*
  - **Independent E-Commerce & AI Automation Consulting** — `Jan 2022 – Nov 2026` *(Remote · Independent Contract)*
  - **Nariño Government (Secretariat of Equity & Gender)** — `Jan 2023 – Jun 2024` *(Contract / Project-Based)*
  - **Proinsalud Clinic** — `Dec 2021 – Mar 2024` *(Full-Stack Tech Lead & Engineering Manager)*
  - **Mercadería S.A.S (Hard Discount Stores)** — `Oct 2019 – Aug 2021` *(Technology Analyst)*
- **Sección About:** destaca tus métricas reales verificadas (`250+ reglas / >90% menos errores`, `99.9% precisión sync Shopify`, `55% menos latencia / 99.9% uptime`, `+45% velocidad checkout/CRO`, `inglés C1`, `GMT-5 EST/CST`).

### ✅ Ajuste 2: Optimizar GitHub (`github.com/jeshua8es`) con 2–3 repos fijados (Pinned)
- Fija **2–3 repositorios** en la portada de tu perfil con `README.md` claro (problema, arquitectura, stack, capturas y resultados).
- **Recomendación:** usa este mismo proyecto (**`buscaChambas`**) o una versión limpia de portafolio como prueba real de **Product & Applied AI Engineering** (orquestación de Gemini API, Playwright, motor de scoring semántico y extensión de navegador).
- Añade un segundo repo centrado en **AI Automation / Shopify / APIs** (ej. sincronizador o pipeline con n8n/Python + OpenAI/Claude API).

### ✅ Ajuste 3: Cerrar el gap #1 de startups USA (`TypeScript` + `Next.js` / `FastAPI` + LLM API)
- Aproximadamente el **60%** de las startups USA que pagan \$4,000–\$8,000 USD/mes piden **TypeScript** en su stack principal.
- Construye y despliega **1 demo pequeño pero pulido** en **TypeScript + React/Next.js + Python FastAPI + OpenAI/Claude API** (desplegado gratis en Vercel/Render) y fíjalo en GitHub + LinkedIn.

### ✅ Ajuste 4: Registro único en Redes Curadas Tier-1 LATAM
- Dedica 30–45 minutos una sola vez a subir tus **2 nuevos CVs Maestros** en: **Revelo, Lemon.io, Strider, Howdy, Arc.dev, Terminal y Wellfound**.

---

## 4. Instalación, Uso y Sincronización Entre Equipos

### Primera vez en un equipo
```powershell
.\instalar.cmd
```
Edita `fase2_autofill\profile_data.json` con tus datos (ignorado por Git por privacidad) y activa tu `GEMINI_API_KEY` una sola vez desde el botón **`🔑 Activar Gemini AI Turbo`** en la interfaz (se guarda solo en `.env` local, ignorado por Git).

### Uso diario
```powershell
.\iniciar.cmd
```
- Al abrir o pulsar **F5** (si pasaron >3 min desde el último escaneo), corre el **Radar Rápido** automáticamente y recarga la tabla con vacantes recién salidas.
- Usa **`🚀 Turbo`** en cada vacante de **`🎯 Para Atacar Hoy`**: adapta tu CV PDF con Gemini, abre el formulario rellenado con el PDF adjunto (revisas 30s y pulsas *Submit*) y te deja listo el botón **`🔍 Buscar Founder/CTO ↗`** + DM corto para LinkedIn.
- Los **2 CVs Maestros** (`📄 CV Maestro Product/FS` y `📄 CV Maestro AI/E-Com`) se auto-generan al primer clic en cualquier máquina.

### Sincronizar cambios entre tus equipos
```powershell
.\sincronizar.cmd
```
