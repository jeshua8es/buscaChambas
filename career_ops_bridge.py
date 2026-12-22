"""Motor de integracion Career-Ops para buscaChambas (Andres Caicedo).

Incorpora la arquitectura de career-ops (creado por Santiago Fernandez de Valderrama Aparicio):
  1. Verificacion de vigencia (liveness) y extraccion de JD completo (Greenhouse/Ashby/Lever/HTML).
  2. Evaluacion estructurada A-G (escala 1.0-5.0, arquetipo, matriz de evidencia, gaps y Knock-Out).
  3. Seleccion inteligente dual-CV (Full-Stack Software Engineer vs E-Commerce & AI Automation).
  4. Generacion de CV adaptado ATS-safe usando `career-ops/templates/cv-template.html` + Playwright PDF
     sin fabricar experiencia ni metricas (estrictamente verificado contra los 2 CVs reales).
  5. Generacion de Cover Letter, respuestas ATS (Why this company, About me, Relevant project,
     Remote/Timezone) y mensaje LinkedIn <=300 caracteres para reclutador/hiring manager.
  6. Sincronizacion con `career-ops/reports/`, `career-ops/output/` y `career-ops/data/applications.md`.
  7. Modo Turbo LLM opcional: si existe GEMINI_API_KEY en `career-ops/.env` o entorno, refina
     la narrativa manteniendo cero fabricacion; funciona 100% offline/gratis sin API key.
"""
from __future__ import annotations

import html
import json
import os
import re
import threading
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from ai_matcher import (
    classify_cv_track,
    detect_knockout_warning,
    get_salary_floor_usd,
    load_candidate_profile,
    parse_max_monthly_usd,
    score_to_career_ops_grade,
)
from db import application_key, upsert_prepared_pipeline_entry

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "company_history.db")
BUSCA_ROOT = os.path.dirname(BASE_DIR)
CAREER_OPS_DIR = os.path.join(BUSCA_ROOT, "career-ops")
CAREER_OPS_TEMPLATE = os.path.join(CAREER_OPS_DIR, "templates", "cv-template.html")
CAREER_OPS_OUTPUT_DIR = os.path.join(CAREER_OPS_DIR, "output")
CAREER_OPS_REPORTS_DIR = os.path.join(CAREER_OPS_DIR, "reports")
CAREER_OPS_TRACKER = os.path.join(CAREER_OPS_DIR, "data", "applications.md")
CAREER_OPS_ENV = os.path.join(CAREER_OPS_DIR, ".env")
LOCAL_ENV_PATH = os.path.join(BASE_DIR, ".env")
MASTER_CVS_DIR = os.path.join(BASE_DIR, "cvs_maestros")
PACKS_DIR = os.path.join(BASE_DIR, "reports", "career_ops_packs")
ACTIVE_PACK_PATH = os.path.join(PACKS_DIR, "_active_pack.json")
CACHE_PATH = os.path.join(BASE_DIR, "reports", "_cache_rows.json")

_TRACKER_LOCK = threading.Lock()
_PDF_LOCK = threading.Lock()

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_CLOSED_MARKERS = (
    "no longer accepting applications",
    "this job is no longer available",
    "position has been filled",
    "this posting has expired",
    "job not found",
    "posting not found",
    "vacante cerrada",
    "ya no acepta postulaciones",
    "empleo cerrado",
)

_ANTIBOT_MARKERS = (
    "just a moment",
    "verifying you are human",
    "checking your browser",
    "cf-challenge",
    "challenge-platform",
)

# ---------------------------------------------------------------------------
# Banco de hechos verificados de Andres Caicedo (estrictamente de sus 2 CVs)
# ---------------------------------------------------------------------------

CANDIDATE_CONTACT = {
    "name": "Andres Caicedo",
    "first_name": "Andres",
    "last_name": "Caicedo",
    "phone": "+57 301 470 2909",
    "email": "jeshua8es@gmail.com",
    "linkedin_url": "https://www.linkedin.com/in/andres-caicedo-347170221",
    "linkedin_display": "linkedin.com/in/andres-caicedo-347170221",
    "portfolio_url": "https://github.com/jeshua8es",
    "portfolio_display": "github.com/jeshua8es",
    "location_en": "Pasto, Colombia (GMT-5 / EST-CST)",
    "location_es": "Pasto, Colombia (GMT-5)",
}

# Cada rol conserva orden cronologico inverso estricto (regla Career-Ops).
# Fechas exactas verificadas por Andres Caicedo; roles paralelos etiquetados como
# Independent Consulting / Contract para transparencia total ante recruiters USA.
EXPERIENCE_BANK: list[dict[str, Any]] = [
    {
        "id": "idsn",
        "company_en": "Nariño Departmental Health Institute",
        "company_es": "Instituto Departamental de Salud de Nariño",
        "location": "Colombia · Remote / Hybrid",
        "period_en": "Jan 2024 – Dec 2026",
        "period_es": "Ene 2024 – Dic 2026",
        "role_fullstack_en": "Senior Product & Full-Stack Engineer (Tech Lead)",
        "role_ecommerce_en": "Lead Systems & Data Automation Engineer",
        "role_fullstack_es": "Ingeniero Senior de Producto y Full-Stack (Líder Técnico)",
        "role_ecommerce_es": "Ingeniero Líder de Sistemas y Automatización de Datos",
        "bullets": [
            {
                "tags": ["data", "csv", "pipeline", "automation", "validation", "rules", "audit", "analytics", "ecommerce", "ai", "backend", "python", "sql", "fullstack", "laravel", "postgresql", "product", "ownership"],
                "tracks": ["fullstack", "ecommerce", "hybrid"],
                "en": "Engineered an automated CSV ingestion pipeline and programmatic rules engine with <strong>250+ continuous operational functions auditing 119 regulatory variables</strong> in real time, cutting error rates by <strong>over 90%</strong>, flagging financial leakage, and reducing turnaround from days to minutes.",
                "es": "Desarrollé un pipeline automatizado de ingesta CSV y motor programático de reglas con <strong>250+ funciones evaluando 119 variables regulatorias</strong> en tiempo real, reduciendo errores en <strong>más del 90%</strong>, detectando fugas financieras y bajando los tiempos de respuesta de días a minutos.",
            },
            {
                "tags": ["laravel", "php", "vue", "postgresql", "filemaker", "healthcare", "compliance", "fullstack", "architecture", "backend", "rest", "api", "product"],
                "tracks": ["fullstack", "hybrid"],
                "en": "Architected and scaled a mission-critical healthcare compliance web platform and RESTful APIs using <strong>Laravel, Vue.js, PostgreSQL, and FileMaker</strong> to enforce national Resolution 202 standards across regional providers.",
                "es": "Diseñé y escalé una plataforma web crítica de cumplimiento en salud y APIs RESTful con <strong>Laravel, Vue.js, PostgreSQL y FileMaker</strong> para auditar la Resolución 202 nacional en prestadores regionales.",
            },
            {
                "tags": ["aws", "ec2", "s3", "rds", "aurora", "phpunit", "testing", "ci", "performance", "mysql", "postgresql", "concurrency", "backend", "cloud", "data"],
                "tracks": ["fullstack", "ecommerce", "hybrid"],
                "en": "Deployed and operated cloud infrastructure on <strong>AWS (EC2, S3, RDS MySQL/Aurora)</strong>, optimized memory handling and high-concurrency SQL pipelines, and implemented automated <strong>PHPUnit</strong> test suites supporting CI reliability.",
                "es": "Desplegué y operé infraestructura en <strong>AWS (EC2, S3, RDS MySQL/Aurora)</strong>, optimicé memoria y consultas SQL de alta concurrencia e implementé pruebas automatizadas con <strong>PHPUnit</strong> para pipelines CI.",
            },
            {
                "tags": ["lead", "team", "scrum", "agile", "code review", "manager", "sprint", "fullstack", "product"],
                "tracks": ["fullstack", "hybrid"],
                "en": "Led a cross-functional team of <strong>10 specialists</strong>, owning sprint execution, architectural decisions, code reviews, and end-to-end delivery of executive reporting capabilities.",
                "es": "Lideré un equipo multidisciplinario de <strong>10 especialistas</strong>, dirigiendo sprints, decisiones de arquitectura, revisiones de código y entregas end-to-end para seguimiento ejecutivo.",
            },
        ],
    },
    {
        "id": "freelance",
        "company_en": "Independent E-Commerce & AI Automation Consulting",
        "company_es": "Consultoría Independiente de E-Commerce y Automatización IA",
        "location": "Remote · Independent Contract",
        "period_en": "Jan 2022 – Nov 2026",
        "period_es": "Ene 2022 – Nov 2026",
        "role_fullstack_en": "Senior Full-Stack & AI Automation Consultant",
        "role_ecommerce_en": "AI Automation & E-Commerce Systems Engineer",
        "role_fullstack_es": "Consultor Senior Full-Stack y Automatización IA",
        "role_ecommerce_es": "Ingeniero de Automatización IA y Sistemas E-Commerce",
        "bullets": [
            {
                "tags": ["ai", "chatgpt", "claude", "openai", "anthropic", "llm", "n8n", "make", "automation", "copywriting", "pricing", "ecommerce", "product", "applied ai", "agent", "workflow"],
                "tracks": ["ecommerce", "hybrid", "fullstack"],
                "en": "Built production AI automation workflows integrating <strong>ChatGPT and Claude APIs</strong> with <strong>n8n, Make, and custom Python/PHP scripts</strong> for programmatic copywriting, dynamic listing optimization, and automated bulk competitor pricing reviews.",
                "es": "Construí flujos de automatización IA en producción integrando <strong>APIs de ChatGPT y Claude</strong> con <strong>n8n, Make y scripts en Python/PHP</strong> para copywriting programático, optimización dinámica de fichas y análisis masivo de precios.",
            },
            {
                "tags": ["shopify", "api", "rest", "catalog", "inventory", "sync", "ecommerce", "automation", "pricing", "backend", "integrations"],
                "tracks": ["ecommerce", "fullstack", "hybrid"],
                "en": "Engineered automated multi-channel RESTful API synchronization pipelines connecting external stores to <strong>Shopify</strong> (descriptions, images, pricing, variants, real-time inventory) at <strong>99.9% accuracy</strong>, cutting manual overhead and stockouts.",
                "es": "Construí pipelines automatizados vía API REST para sincronizar catálogos multicanal con <strong>Shopify</strong> (descripciones, imágenes, precios, variantes e inventario en tiempo real) con <strong>99.9% de precisión</strong>, reduciendo trabajo manual y quiebres de stock.",
            },
            {
                "tags": ["payment", "checkout", "cro", "conversion", "seo", "google ads", "search console", "performance", "caching", "ecommerce", "marketing", "product", "growth"],
                "tracks": ["ecommerce", "hybrid", "fullstack"],
                "en": "Integrated financial payment gateways, engineered responsive <strong>CRO checkout flows</strong>, and executed technical SEO (Google Search Console) and Google Ads conversion tracking—optimizing SQL queries and caching to boost <strong>page load speeds by 45%</strong>.",
                "es": "Integré pasarelas de pago, optimicé flujos de <strong>checkout (CRO)</strong>, SEO técnico en Google Search Console y medición en Google Ads, mejorando la <strong>velocidad de carga en un 45%</strong> mediante caché y optimización SQL.",
            },
            {
                "tags": ["laravel", "vue", "react", "php", "django", "python", "wordpress", "mysql", "postgresql", "aws", "ec2", "s3", "rds", "phpunit", "shopify", "fullstack", "ecommerce"],
                "tracks": ["fullstack", "ecommerce", "hybrid"],
                "en": "Delivered end-to-end custom web applications and e-commerce backends using <strong>PHP/Laravel, Python/Django, React/Vue, WordPress, PostgreSQL/MySQL, AWS (EC2, S3, RDS), and PHPUnit</strong> across multiple digital brands.",
                "es": "Desarrollé aplicaciones web y backends e-commerce end-to-end usando <strong>PHP/Laravel, Python/Django, React/Vue, WordPress, PostgreSQL/MySQL, AWS (EC2, S3, RDS) y PHPUnit</strong> para múltiples marcas digitales.",
            },
        ],
    },
    {
        "id": "narino_gov",
        "company_en": "Nariño Government — Secretariat of Equity & Gender",
        "company_es": "Gobernación de Nariño — Secretaría de Equidad y Género",
        "location": "Colombia · Contract / Project-Based",
        "period_en": "Jan 2023 – Jun 2024",
        "period_es": "Ene 2023 – Jun 2024",
        "role_fullstack_en": "Full-Stack Product & Systems Engineer (Contract)",
        "role_ecommerce_en": "Full-Stack & Analytics Platform Lead (Contract)",
        "role_fullstack_es": "Ingeniero Full-Stack de Producto y Sistemas (Contrato)",
        "role_ecommerce_es": "Líder de Plataforma Full-Stack y Analítica KPI (Contrato)",
        "bullets": [
            {
                "tags": ["kpi", "dashboard", "analytics", "reporting", "rbac", "automation", "data", "ecommerce", "fullstack", "product", "ownership"],
                "tracks": ["fullstack", "ecommerce", "hybrid"],
                "en": "Owned end-to-end product engineering of the Annual Operating Plan (POAE) KPI platform (<strong>Laravel, React.js, Python/Django, MySQL</strong>) with RBAC and automated reporting, cutting report generation times by <strong>70%</strong> and reaching <strong>100% departmental adoption</strong>.",
                "es": "Lideré de principio a fin la plataforma de KPIs del Plan Operativo Anual (POAE) en <strong>Laravel, React.js, Python/Django y MySQL</strong> con RBAC y reportería automatizada, reduciendo tiempos en <strong>70%</strong> y logrando <strong>100% de adopción</strong>.",
            },
            {
                "tags": ["docker", "aws", "ec2", "s3", "rds", "api", "rest", "architecture", "mysql", "fullstack", "cloud", "devops"],
                "tracks": ["fullstack", "hybrid", "ecommerce"],
                "en": "Containerized services with <strong>Docker</strong>, deployed cloud infrastructure on <strong>AWS (EC2, S3, RDS)</strong>, and designed modular RESTful APIs and optimized relational schemas for reliable cross-department analytics.",
                "es": "Contenericé servicios con <strong>Docker</strong>, desplegué infraestructura en <strong>AWS (EC2, S3, RDS)</strong> y diseñé APIs RESTful modulares con esquemas relacionales optimizados para analítica institucional.",
            },
        ],
    },
    {
        "id": "proinsalud",
        "company_en": "Proinsalud Clinic",
        "company_es": "Clínica Proinsalud",
        "location": "Colombia",
        "period_en": "Dec 2021 – Mar 2024",
        "period_es": "Dic 2021 – Mar 2024",
        "role_fullstack_en": "Full-Stack Tech Lead & Engineering Manager",
        "role_ecommerce_en": "Full-Stack Tech Lead & Engineering Manager",
        "role_fullstack_es": "Líder Técnico Full-Stack y Engineering Manager",
        "role_ecommerce_es": "Líder Técnico Full-Stack y Engineering Manager",
        "bullets": [
            {
                "tags": ["architecture", "modular", "jwt", "crm", "migration", "monolith", "latency", "uptime", "performance", "mysql", "fullstack", "ecommerce", "product"],
                "tracks": ["fullstack", "ecommerce", "hybrid"],
                "en": "Migrated legacy monoliths into modular architectures with <strong>JWT authentication</strong> and integrated CRM/document workflows, cutting data retrieval latency by <strong>55%</strong>, sustaining <strong>99.9% uptime</strong>, and accelerating admin processing by <strong>over 60%</strong>.",
                "es": "Migré monolitos heredados hacia arquitecturas modulares con <strong>autenticación JWT</strong> e integración CRM/gestión documental, reduciendo la latencia en <strong>55%</strong>, manteniendo <strong>99.9% de disponibilidad</strong> y acelerando procesos administrativos en <strong>más del 60%</strong>.",
            },
            {
                "tags": ["lead", "manager", "team", "php", "laravel", "javascript", "react", "django", "asp.net", "mvc", "mysql", "bootstrap", "phpunit", "testing", "fullstack"],
                "tracks": ["fullstack", "hybrid", "ecommerce"],
                "en": "Led and mentored a multidisciplinary team of <strong>10 engineers and analysts</strong> delivering scalable healthcare modules in <strong>PHP/Laravel, JavaScript, React.js, Python/Django, ASP.NET MVC, and MySQL</strong> with <strong>PHPUnit</strong> testing and agile code reviews.",
                "es": "Lideré y capacité a un equipo multidisciplinario de <strong>10 ingenieros y analistas</strong> entregando módulos escalables en <strong>PHP/Laravel, JavaScript, React.js, Python/Django, ASP.NET MVC y MySQL</strong> con pruebas <strong>PHPUnit</strong> y code reviews ágiles.",
            },
        ],
    },
    {
        "id": "mercaderia",
        "company_en": "Mercadería S.A.S (Hard Discount Stores)",
        "company_es": "Mercadería S.A.S (Tiendas Hard Discount)",
        "location": "Colombia",
        "period_en": "Oct 2019 – Aug 2021",
        "period_es": "Oct 2019 – Ago 2021",
        "role_fullstack_en": "Technology Analyst",
        "role_ecommerce_en": "Retail Technology Analyst",
        "role_fullstack_es": "Analista de Tecnología",
        "role_ecommerce_es": "Analista de Tecnología Retail",
        "bullets": [
            {
                "tags": ["retail", "sales", "sql", "database", "async", "performance", "pos", "ecommerce", "fullstack", "data"],
                "tracks": ["fullstack", "ecommerce", "hybrid"],
                "en": "Analyzed, designed, and maintained high-volume retail sales platforms and POS infrastructure, optimizing asynchronous relational database queries to ensure responsive user views and operational stability.",
                "es": "Analicé, diseñé y mantuve plataformas de ventas retail de alto volumen e infraestructura POS, optimizando consultas asíncronas en bases de datos relacionales para maximizar la estabilidad operativa.",
            },
        ],
    },
]

# Requisitos/skills reconocibles en JDs para matriz de evidencia + gaps honestos
SKILL_CATALOG: list[dict[str, Any]] = [
    {"name": "Product Engineering & Business Ownership", "aliases": ["product engineer", "product-minded", "ownership", "end-to-end", "founding", "growth engineer", "unit economics"], "owned": True, "proof": "Owned end-to-end KPI/compliance platforms (100% adoption) & CRO checkout engineering (+45% speed)"},
    {"name": "Python / Django", "aliases": ["python", "django", "fastapi", "flask"], "owned": True, "proof": "Built POAE KPI platform, Proinsalud modules, AI scripts & e-commerce API backends"},
    {"name": "PHP / Laravel", "aliases": ["php", "laravel", "eloquent"], "owned": True, "proof": "7+ yrs across Nariño Health Institute, Nariño Gov, Proinsalud & Independent Consulting"},
    {"name": "JavaScript (ES6+)", "aliases": ["javascript", "es6", "ecmascript", "js"], "owned": True, "proof": "7+ yrs building responsive SPAs, checkout UX & asynchronous retail UIs"},
    {"name": "React.js", "aliases": ["react", "reactjs", "react.js", "next.js", "nextjs"], "owned": True, "proof": "POAE Strategic KPI platform & Proinsalud modular healthcare systems"},
    {"name": "Vue.js", "aliases": ["vue", "vuejs", "vue.js", "nuxt"], "owned": True, "proof": "Healthcare Resolution 202 platform & custom e-commerce web apps"},
    {"name": "PostgreSQL / MySQL / SQL", "aliases": ["postgresql", "postgres", "mysql", "sql", "relational database", "query optimization", "aurora"], "owned": True, "proof": "55% lower latency at Proinsalud; high-concurrency PostgreSQL/MySQL pipelines at Health Institute"},
    {"name": "AWS (EC2, S3, RDS)", "aliases": ["aws", "ec2", "s3", "rds", "amazon web services", "cloud"], "owned": True, "proof": "Production deployment, storage & RDS MySQL/Aurora management across Health Institute, Nariño Gov & Consulting"},
    {"name": "Docker & CI/Automated Testing", "aliases": ["docker", "container", "phpunit", "unit test", "ci/cd", "ci pipeline"], "owned": True, "proof": "Containerized POAE platform with Docker and implemented PHPUnit unit/integration test suites for CI"},
    {"name": "AI Automation (ChatGPT / Claude / n8n / Make)", "aliases": ["chatgpt", "claude", "openai", "anthropic", "n8n", "make.com", "zapier", "llm", "ai automation", "workflow automation", "applied ai", "ai agent", "ai "], "owned": True, "proof": "ChatGPT & Claude API + n8n/Make pipelines for programmatic copywriting, listings & bulk pricing reviews"},
    {"name": "RESTful APIs & Integrations", "aliases": ["rest api", "restful", "api integration", "webhooks", "jwt", "api"], "owned": True, "proof": "99.9% accurate multi-channel Shopify REST API catalog sync & JWT modular systems"},
    {"name": "Shopify API & E-Commerce", "aliases": ["shopify", "shopify plus", "liquid", "e-commerce", "ecommerce", "catalog"], "owned": True, "proof": "Multi-channel Shopify sync (descriptions, pricing, variants, inventory) at 99.9% accuracy"},
    {"name": "WordPress / WooCommerce", "aliases": ["wordpress", "woocommerce"], "owned": True, "proof": "Custom WordPress/WooCommerce scaling, payment gateways & 45% speed optimization"},
    {"name": "Data Pipelines & Validation Engines", "aliases": ["data pipeline", "csv", "etl", "data validation", "analytics", "rules engine", "reporting", "kpi"], "owned": True, "proof": "250+ rules engine auditing 119 variables (>90% error drop, days-to-minutes turnaround)"},
    {"name": "Technical SEO / CRO / Payment Gateways", "aliases": ["seo", "cro", "conversion", "payment gateway", "checkout", "google ads", "search console", "indexing"], "owned": True, "proof": "Payment gateway & CRO checkout engineering, GSC SEO & Google Ads tracking (+45% speed)"},
    {"name": "Technical Leadership / Agile / Scrum", "aliases": ["tech lead", "team lead", "engineering manager", "scrum", "jira", "agile", "mentoring", "code review"], "owned": True, "proof": "Led cross-functional teams of 10 engineers & specialists at Proinsalud & Health Institute"},
    {"name": "ASP.NET MVC / FileMaker", "aliases": ["asp.net", ".net", "filemaker", "mvc"], "owned": True, "proof": "Enterprise healthcare systems at Proinsalud & Nariño Health Institute"},
    # Skills de mercado frecuentes para detectar gaps honestos
    {"name": "TypeScript", "aliases": ["typescript"], "owned": False, "gap_note": "Strong JS (ES6+) + React/Vue foundation; ramp-up to strict TypeScript is minimal"},
    {"name": "Node.js / Express / NestJS", "aliases": ["node.js", "nodejs", "nestjs", "express"], "owned": False, "gap_note": "Deep backend API architecture in Python/Django & PHP/Laravel transfers directly"},
    {"name": "GCP / Azure / Terraform / Kubernetes", "aliases": ["gcp", "google cloud", "azure", "terraform", "kubernetes", "k8s"], "owned": False, "gap_note": "Hands-on AWS (EC2, S3, RDS) & Docker production track record; fast ramp-up to other clouds"},
    {"name": "GraphQL", "aliases": ["graphql"], "owned": False, "gap_note": "Extensive RESTful API & Shopify API architecture background"},
    {"name": "Go / Rust / Java / Ruby", "aliases": ["golang", "rust", "spring boot", "ruby on rails"], "owned": False, "gap_note": "Primary backend stack is Python/Django & PHP/Laravel — emphasize polyglot product execution"},
]

STAR_STORIES = [
    {
        "id": "audit_engine",
        "tracks": ["fullstack", "ecommerce", "hybrid"],
        "tags": ["data", "csv", "pipeline", "validation", "laravel", "vue", "postgresql", "automation", "analytics", "ai", "compliance"],
        "title": "250+ Rule Automated Compliance & Audit Engine (Health Institute)",
        "star": "S: Regional healthcare providers submitted massive unstructured CSV datasets with high error rates taking days to audit. T: Enforce national Resolution 202 compliance in real time. A: Architected a Laravel + Vue.js + PostgreSQL platform with an automated CSV ingestion pipeline and 250+ programmatic rules auditing 119 clinical/administrative variables while leading 10 specialists. R: Cut error rates by >90%, flagged financial leakage, and reduced turnaround from days to minutes.",
    },
    {
        "id": "shopify_ai",
        "tracks": ["ecommerce", "hybrid"],
        "tags": ["shopify", "ecommerce", "api", "catalog", "ai", "chatgpt", "claude", "n8n", "make", "seo", "cro", "wordpress", "payment"],
        "title": "Multi-Channel Shopify Catalog Sync & AI Automation Pipelines",
        "star": "S: Digital e-commerce brands suffered manual catalog bottlenecks, stockouts, slow pages, and repetitive listing copywriting. T: Automate multi-channel operations and improve store conversion. A: Built RESTful API sync pipelines to Shopify (descriptions, images, pricing, variants, inventory), integrated ChatGPT/Claude APIs with n8n/Make for programmatic copywriting and competitor pricing review, and optimized checkout/DB caching/SEO. R: 99.9% sync accuracy and 45% faster page load speeds.",
    },
    {
        "id": "proinsalud_migration",
        "tracks": ["fullstack", "hybrid"],
        "tags": ["lead", "manager", "react", "laravel", "django", "mysql", "jwt", "monolith", "architecture", "crm", "uptime"],
        "title": "Monolith-to-Modular Healthcare Migration & 10-Person Team Leadership",
        "star": "S: Legacy monolithic healthcare modules created high latency and slow admin workflows. T: Modernize architecture without downtime while mentoring engineers. A: Led 10 engineers/analysts migrating legacy monoliths into modular PHP/Laravel, React.js, Django, and MySQL services with JWT auth and CRM/document integrations. R: Reduced data retrieval latency by 55%, sustained 99.9% uptime, and accelerated admin processing by >60%.",
    },
    {
        "id": "poae_kpi",
        "tracks": ["fullstack", "ecommerce", "hybrid"],
        "tags": ["kpi", "dashboard", "reporting", "laravel", "react", "django", "mysql", "rbac", "analytics"],
        "title": "POAE Strategic KPI & Automated Reporting Platform (Nariño Government)",
        "star": "S: Administrative departments relied on error-prone manual spreadsheets to track annual operating KPIs. T: Deliver a centralized, secure analytics platform. A: Led full-cycle architecture using Laravel, React.js, Python/Django, and MySQL with RBAC and automated reporting services. R: Cut institutional report generation time by 70%, eliminated spreadsheet errors, and reached 100% departmental adoption.",
    },
]


def _slugify(text: str, max_len: int = 36) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").strip()).strip("-")
    return slug[:max_len] or "role"


def _load_env_key(key: str) -> str:
    val = os.environ.get(key, "").strip()
    if val:
        return val
    for env_path in (LOCAL_ENV_PATH, CAREER_OPS_ENV):
        if os.path.isfile(env_path):
            try:
                with open(env_path, "r", encoding="utf-8") as fh:
                    for line in fh:
                        stripped = line.strip()
                        if not stripped or stripped.startswith("#") or "=" not in stripped:
                            continue
                        k, v = stripped.split("=", 1)
                        if k.strip() == key:
                            cleaned = v.strip().strip('"').strip("'")
                            if cleaned:
                                return cleaned
            except OSError:
                pass
    return ""


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.5-flash",
)
_DEPRECATED_GEMINI_MODELS = {"gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"}


def get_gemini_key_status() -> dict[str, Any]:
    """Devuelve estado seguro de GEMINI_API_KEY sin exponer la clave completa."""
    key = _load_env_key("GEMINI_API_KEY") or _load_env_key("GOOGLE_API_KEY")
    raw_model = _load_env_key("CAREER_OPS_GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    model = DEFAULT_GEMINI_MODEL if raw_model in _DEPRECATED_GEMINI_MODELS else raw_model
    if not key:
        return {"configured": False, "masked": "", "model": model}
    masked = f"{key[:6]}...{key[-4:]}" if len(key) > 12 else "***"
    return {"configured": True, "masked": masked, "model": model}


def save_gemini_api_key(api_key: str, model: str = "") -> dict[str, Any]:
    """Guarda GEMINI_API_KEY localmente en buscaChambas/.env (archivo ignorado por git)."""
    clean_key = (api_key or "").strip().strip('"').strip("'")
    clean_model = (model or "").strip() or DEFAULT_GEMINI_MODEL
    if clean_model in _DEPRECATED_GEMINI_MODELS:
        clean_model = DEFAULT_GEMINI_MODEL
    lines: list[str] = []
    if os.path.isfile(LOCAL_ENV_PATH):
        try:
            with open(LOCAL_ENV_PATH, "r", encoding="utf-8") as fh:
                lines = fh.readlines()
        except OSError:
            lines = []
    kept = [
        ln for ln in lines
        if not ln.strip().startswith("GEMINI_API_KEY=")
        and not ln.strip().startswith("CAREER_OPS_GEMINI_MODEL=")
    ]
    if clean_key:
        kept.append(f"GEMINI_API_KEY={clean_key}\n")
        kept.append(f"CAREER_OPS_GEMINI_MODEL={clean_model}\n")
    with open(LOCAL_ENV_PATH, "w", encoding="utf-8") as fh:
        fh.writelines(kept)
    if clean_key:
        os.environ["GEMINI_API_KEY"] = clean_key
        os.environ["CAREER_OPS_GEMINI_MODEL"] = clean_model
    else:
        os.environ.pop("GEMINI_API_KEY", None)
    return get_gemini_key_status()


def _contains_alias(text_lower: str, alias: str) -> bool:
    a = alias.lower().strip()
    if not a:
        return False
    if len(a) <= 3 and a.isalpha():
        return re.search(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])", text_lower) is not None
    return a in text_lower


def detect_language(title: str, description: str) -> str:
    """Detecta si la oferta esta en espanol ('es') o ingles ('en')."""
    sample = f"{title} {description[:1800]}".lower()
    es_markers = [
        "buscamos", "requisitos", "experiencia en", "desarrollador", "ingeniero",
        "conocimientos", "funciones", "ofrecemos", "remoto", "habilidades",
        "postular", "salario", "equipo de trabajo", "disponibilidad", "responsabilidades",
    ]
    en_markers = [
        "we are looking", "requirements", "responsibilities", "experience with",
        "software engineer", "full-stack", "developer", "qualifications", "benefits",
        "you will", "about the role", "apply now", "remote", "skills",
    ]
    es_hits = sum(1 for m in es_markers if m in sample)
    en_hits = sum(1 for m in en_markers if m in sample)
    if es_hits >= 2 and es_hits > en_hits:
        return "es"
    return "en"


def _extract_ats_json_jd(apply_url: str) -> tuple[str, str]:
    """Consulta API publica de Greenhouse / Lever / Ashby para liveness + JD completo."""
    parsed = urlparse(apply_url)
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""

    try:
        # Greenhouse: https://job-boards.greenhouse.io/<slug>/jobs/<id>
        if "greenhouse.io" in host:
            m = re.match(r"^/([^/]+)/jobs/(\d+)", path)
            if m:
                slug, job_id = m.group(1), m.group(2)
                api_url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{job_id}?content=true"
                resp = httpx.get(api_url, timeout=8.0, headers={"User-Agent": _USER_AGENT})
                if resp.status_code == 404:
                    return "expired", ""
                if resp.status_code == 200:
                    data = resp.json()
                    raw_html = data.get("content") or ""
                    loc = (data.get("location") or {}).get("name") or ""
                    clean = BeautifulSoup(html.unescape(raw_html), "html.parser").get_text("\n", strip=True)
                    return "live", f"Location: {loc}\n{clean}".strip()

        # Lever: https://jobs.lever.co/<slug>/<id>
        if "lever.co" in host:
            m = re.match(r"^/([^/]+)/([a-zA-Z0-9-]+)", path)
            if m:
                slug, job_id = m.group(1), m.group(2)
                api_url = f"https://api.lever.co/v0/postings/{slug}/{job_id}"
                resp = httpx.get(api_url, timeout=8.0, headers={"User-Agent": _USER_AGENT})
                if resp.status_code == 404:
                    return "expired", ""
                if resp.status_code == 200:
                    data = resp.json()
                    parts = [data.get("descriptionPlain") or ""]
                    for lst in data.get("lists") or []:
                        parts.append(str(lst.get("text") or ""))
                        parts.append(BeautifulSoup(str(lst.get("content") or ""), "html.parser").get_text(" ", strip=True))
                    parts.append(data.get("additionalPlain") or "")
                    return "live", "\n".join(p for p in parts if p).strip()

        # Ashby: https://jobs.ashbyhq.com/<slug>/<id>
        if "ashbyhq.com" in host:
            m = re.match(r"^/([^/]+)/([a-zA-Z0-9-]+)", path)
            if m:
                slug, job_id = m.group(1), m.group(2)
                api_url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
                resp = httpx.get(api_url, timeout=8.0, headers={"User-Agent": _USER_AGENT})
                if resp.status_code == 200:
                    jobs = resp.json().get("jobs") or []
                    for j in jobs:
                        if j.get("id") == job_id or job_id in str(j.get("jobUrl") or ""):
                            desc = j.get("descriptionPlain") or BeautifulSoup(j.get("descriptionHtml") or "", "html.parser").get_text("\n", strip=True)
                            return "live", desc
                    return "expired", ""
    except Exception:
        pass
    return "", ""


def fetch_live_jd(apply_url: str, fallback_description: str = "") -> dict[str, Any]:
    """Verifica liveness (como career-ops/check-liveness.mjs) y extrae texto completo del JD."""
    if not apply_url:
        return {"status": "uncertain", "description": fallback_description}

    ats_status, ats_text = _extract_ats_json_jd(apply_url)
    if ats_status:
        merged = ats_text if len(ats_text) > len(fallback_description) else fallback_description
        return {"status": ats_status, "description": merged[:12000]}

    try:
        resp = httpx.get(
            apply_url,
            timeout=9.0,
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT},
        )
        if resp.status_code in {404, 410}:
            return {"status": "expired", "description": fallback_description}
        if resp.status_code in {401, 403, 429, 503}:
            return {"status": "antibot", "description": fallback_description}
        if 200 <= resp.status_code <= 299:
            body_lower = resp.text.lower()
            if any(m in body_lower for m in _ANTIBOT_MARKERS):
                return {"status": "antibot", "description": fallback_description}
            if any(m in body_lower for m in _CLOSED_MARKERS):
                return {"status": "expired", "description": fallback_description}
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "noscript", "nav", "footer"]):
                tag.decompose()
            main = soup.find("main") or soup.find("article") or soup.body or soup
            extracted = main.get_text("\n", strip=True)
            best_desc = extracted if len(extracted) > max(200, len(fallback_description)) else fallback_description
            return {"status": "live", "description": best_desc[:12000]}
    except Exception:
        pass

    return {"status": "uncertain", "description": fallback_description}


def _find_cached_job(application_key_val: str = "", apply_url: str = "") -> dict[str, Any]:
    """Recupera metadatos (descripcion, tags, location, salary) desde _cache_rows.json."""
    if not os.path.isfile(CACHE_PATH):
        return {}
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as fh:
            rows = (json.load(fh) or {}).get("rows") or []
        for row in rows:
            if apply_url and row.get("apply_url") == apply_url:
                return row
            if application_key_val and application_key(row.get("company", ""), row.get("title", "")) == application_key_val:
                return row
    except Exception:
        pass
    return {}


def _detect_archetype(title: str, full_text: str, track: str) -> str:
    tl = title.lower()
    if any(k in tl for k in ("product engineer", "founding", "growth engineer")):
        return "Senior Product & Full-Stack Engineer"
    if any(k in tl for k in ("ai automation", "automation", "n8n", "workflow", "applied ai", "ai engineer", "ai solutions", "forward deployed", "forward-deployed")):
        return "Applied AI & Automation Systems Engineer"
    if any(k in tl for k in ("shopify", "e-commerce", "ecommerce", "woocommerce", "wordpress", "cro")):
        return "AI Automation & E-Commerce Systems Engineer"
    if any(k in tl for k in ("tech lead", "technical lead", "engineering manager", "staff", "architect", "lead")):
        return "Tech Lead / Product Systems Architect"
    if any(k in tl for k in ("backend", "laravel", "php", "django", "python", "api")):
        return "Senior Backend & Data Systems Engineer"
    if any(k in tl for k in ("frontend", "front-end", "react", "vue")):
        return "Senior Product Frontend / Full-Stack Engineer"
    if track == "ecommerce":
        return "AI Automation & E-Commerce Systems Engineer"
    return "Senior Product & Full-Stack Engineer"


def _build_tailored_headline(title: str, track: str, lang: str, matched_skill_names: list[str]) -> str:
    """Genera un titular veraz y espejado al rol del JD sin inflar titulo."""
    top_tags = []
    for name in matched_skill_names:
        short = name.split("(")[0].strip()
        if short == "Product Engineering & Business Ownership":
            short = "Product Engineering"
        elif short == "AI Automation":
            short = "AI Workflows"
        elif short == "Data Pipelines & Validation Engines":
            short = "Data Pipelines"
        elif short == "Technical Leadership / Agile / Scrum":
            short = "Tech Lead"
        if short not in top_tags:
            top_tags.append(short)
        if len(top_tags) >= 3:
            break
    stack_str = " · ".join(top_tags)
    tl = (title or "").lower()

    if lang == "es":
        if any(k in tl for k in ("product", "founding", "growth")):
            base = "Ingeniero Senior de Producto y Full-Stack (IA Aplicada)"
        elif any(k in tl for k in ("ai ", "automation", "n8n", "workflow", "applied ai")):
            base = "Ingeniero de Automatización IA y Sistemas Web"
        elif track == "ecommerce":
            base = "Ingeniero de Automatización IA y Sistemas E-Commerce"
        elif track == "hybrid":
            base = "Ingeniero Senior de Producto Full-Stack e IA Aplicada"
        else:
            base = "Ingeniero Senior de Producto y Full-Stack"
    else:
        if any(k in tl for k in ("product", "founding", "growth")):
            base = "Senior Product & Full-Stack Engineer"
        elif any(k in tl for k in ("ai ", "automation", "n8n", "workflow", "applied ai", "forward deployed")):
            base = "Applied AI & Automation Systems Engineer"
        elif track == "ecommerce":
            base = "AI Automation & E-Commerce Systems Engineer"
        elif track == "hybrid":
            base = "Senior Product, Full-Stack & AI Automation Engineer"
        else:
            base = "Senior Product & Full-Stack Engineer"

    return f"{base} — {stack_str}" if stack_str else base


def _build_tailored_summary(
    company: str,
    title: str,
    track: str,
    lang: str,
    matched_skill_names: list[str],
) -> str:
    clean_skills = [s.split("(")[0].strip() for s in matched_skill_names[:5]]
    skills_txt = ", ".join(clean_skills) if clean_skills else "Python/Django, PHP/Laravel, React.js, Vue.js, PostgreSQL, AWS & AI Workflows"
    if lang == "es":
        if track == "ecommerce":
            return (
                f"Ingeniero de Automatización IA y Sistemas E-Commerce con <strong>7+ años de experiencia</strong> "
                f"construyendo integraciones <strong>Shopify/WordPress</strong>, APIs REST y flujos en producción con <strong>ChatGPT/Claude APIs, n8n y Make</strong>. "
                f"Alineado con <strong>{html.escape(skills_txt)}</strong>. Resultados comprobados: sincronización de catálogos multicanal con "
                f"<strong>99.9% de precisión</strong>, mejora de velocidad y CRO del <strong>45%</strong> y motor programático de auditoría de datos "
                f"(250+ reglas, <strong>&gt;90% menos errores</strong>). Remoto desde Colombia (GMT-5, horario EST/CST) con inglés C1."
            )
        return (
            f"Ingeniero Senior de Producto y Full-Stack con <strong>7+ años de experiencia</strong> diseñando, escalando y liderando "
            f"productos web de misión crítica, pipelines de datos y flujos de automatización IA sobre <strong>AWS y Docker</strong>. "
            f"Dominio en <strong>{html.escape(skills_txt)}</strong>. Liderazgo de equipos de hasta <strong>10 especialistas</strong>, "
            f"reducción de latencia en <strong>55%</strong>, <strong>99.9% de disponibilidad</strong> y recortes del <strong>70%–90%</strong> "
            f"en tiempos y errores operativos. Remoto desde Colombia (GMT-5) con inglés C1 profesional."
        )

    if track == "ecommerce":
        return (
            f"AI Automation &amp; E-Commerce Systems Engineer with <strong>7+ years of experience</strong> building high-impact web backends, "
            f"multi-channel <strong>Shopify/WordPress</strong> integrations, and production AI workflows (<strong>ChatGPT/Claude APIs, n8n, Make</strong>) "
            f"on <strong>AWS</strong>. Aligned with <strong>{html.escape(skills_txt)}</strong>. Verified business outcomes: <strong>99.9% catalog sync accuracy</strong>, "
            f"<strong>45% faster storefront/checkout load speeds</strong>, and a 250+ function programmatic audit engine cutting data errors by <strong>&gt;90%</strong>. "
            f"100% remote from Colombia (GMT-5 — direct US EST/CST overlap) with full professional English (C1)."
        )
    if track == "hybrid":
        return (
            f"Senior Product, Full-Stack &amp; AI Automation Engineer with <strong>7+ years of experience</strong> owning end-to-end web products, "
            f"cloud backends (<strong>AWS, Docker</strong>), LLM automation workflows (<strong>ChatGPT/Claude APIs, n8n</strong>), and e-commerce APIs. "
            f"Core strengths aligned to this role: <strong>{html.escape(skills_txt)}</strong>. Proven impact leading teams of <strong>10 engineers</strong>, "
            f"cutting audit errors by <strong>&gt;90%</strong>, delivering <strong>99.9% uptime &amp; sync accuracy</strong>, and reducing latency by <strong>55%</strong>. "
            f"100% remote from Colombia (GMT-5, full EST/CST overlap) with C1 English."
        )
    return (
        f"Product-minded Senior Full-Stack Engineer with <strong>7+ years of experience</strong> owning end-to-end web platforms, high-volume data pipelines, "
        f"cloud deployments (<strong>AWS EC2/S3/RDS, Docker</strong>), and AI-driven workflow automation. Hands-on expertise in "
        f"<strong>{html.escape(skills_txt)}</strong>. Proven track record leading cross-functional teams of <strong>10 specialists</strong>, cutting data latency by <strong>55%</strong>, "
        f"reducing operational error rates by <strong>&gt;90%</strong> via a 250-function validation engine, and sustaining <strong>99.9% uptime</strong>. "
        f"100% remote from Colombia (GMT-5, direct US EST/CST overlap) with C1 English."
    )


def _select_competencies(track: str, matched_skill_names: list[str], lang: str) -> list[str]:
    base_fs = [
        "Product Engineering", "Python / Django", "PHP / Laravel", "React.js & Vue.js",
        "PostgreSQL & MySQL", "AWS (EC2/S3/RDS) & Docker", "AI Workflows (OpenAI/Claude)",
        "RESTful APIs & JWT", "Data Pipelines & Validation", "Tech Lead & Ownership",
    ]
    base_ec = [
        "AI Workflows (ChatGPT/Claude)", "n8n & Make Automation", "Shopify API & Catalog Sync",
        "Python / Django & Laravel", "Payment Gateways & CRO", "Technical SEO & Analytics",
        "PostgreSQL & MySQL", "AWS (EC2/S3/RDS)", "Programmatic Data Audits",
        "React.js & Vue.js",
    ]
    ordered: list[str] = []
    seen_roots: set[str] = set()

    def _add_unique(label: str) -> None:
        clean = label.replace(" (ChatGPT / Claude / n8n / Make)", " (AI APIs · n8n · Make)")
        tokens = {t for t in re.findall(r"[a-z0-9]+", clean.lower()) if len(t) >= 3 and t not in {"and", "api", "apis", "data", "tech", "web"}}
        if tokens and any(t in seen_roots for t in tokens):
            return
        ordered.append(clean)
        seen_roots.update(tokens)

    for m in matched_skill_names:
        _add_unique(m)
    defaults = base_ec if track == "ecommerce" else base_fs
    for item in defaults:
        if len(ordered) >= 9:
            break
        _add_unique(item)
    return ordered[:9]


def _render_cv_html(
    company: str,
    title: str,
    track: str,
    lang: str,
    full_text_lower: str,
    matched_skill_names: list[str],
    summary_override: str | None = None,
    headline_override: str | None = None,
    bullet_overrides: dict[str, list[str]] | None = None,
) -> str:
    """Rellena `career-ops/templates/cv-template.html` manteniendo orden cronologico y ATS-safety."""
    with open(CAREER_OPS_TEMPLATE, "r", encoding="utf-8") as fh:
        tpl = fh.read()

    headline = headline_override or _build_tailored_headline(title, track, lang, matched_skill_names)
    summary_html = summary_override or _build_tailored_summary(company, title, track, lang, matched_skill_names)
    competencies = _select_competencies(track, matched_skill_names, lang)
    comp_html = "\n      ".join(f'<span class="competency-tag">{html.escape(c)}</span>' for c in competencies)

    # Experiencia en orden cronologico inverso estricto; dentro de cada rol priorizamos
    # los bullets mas relevantes para el JD real (o los bullets refinados por LLM anti-invencion).
    exp_blocks: list[str] = []
    for role in EXPERIENCE_BANK:
        company_name = role["company_es"] if lang == "es" else role["company_en"]
        period = role["period_es"] if lang == "es" else role["period_en"]
        if track == "ecommerce":
            role_title = role["role_ecommerce_es"] if lang == "es" else role["role_ecommerce_en"]
        else:
            role_title = role["role_fullstack_es"] if lang == "es" else role["role_fullstack_en"]

        max_b = 3 if role["id"] in {"idsn", "freelance"} else (2 if role["id"] in {"narino_gov", "proinsalud"} else 1)
        custom_bullets = (bullet_overrides or {}).get(role["id"])
        if isinstance(custom_bullets, list) and custom_bullets:
            bullets_html = "\n      ".join(
                f"<li>{html.escape(str(item).strip())}</li>"
                for item in custom_bullets[:max_b]
                if isinstance(item, str) and len(item.strip()) >= 25
            )
        else:
            scored_bullets = []
            for idx, b in enumerate(role["bullets"]):
                tag_hits = sum(1 for t in b["tags"] if t in full_text_lower)
                track_bonus = 2 if track in b["tracks"] else 0
                scored_bullets.append((tag_hits * 3 + track_bonus, -idx, b))
            scored_bullets.sort(reverse=True)
            chosen = [item[2] for item in scored_bullets[:max_b]]
            bullets_html = "\n      ".join(f"<li>{b['es'] if lang == 'es' else b['en']}</li>" for b in chosen)

        exp_blocks.append(
            f'<div class="job">\n'
            f'  <div class="job-header">\n'
            f'    <span class="job-company">{html.escape(company_name)}</span>\n'
            f'    <span class="job-period">{html.escape(period)}</span>\n'
            f'  </div>\n'
            f'  <div class="job-role">{html.escape(role_title)} <span class="job-location">· {html.escape(role["location"])}</span></div>\n'
            f'  <ul>\n      {bullets_html}\n  </ul>\n'
            f'</div>'
        )
    exp_html = "\n".join(exp_blocks)

    if lang == "es":
        edu_html = (
            '<div class="edu-item"><div class="edu-header">'
            '<span class="edu-title">Ingeniería de Sistemas — <span class="edu-org">Universidad Mariana</span></span>'
            '<span class="edu-year">Pasto, Colombia</span>'
            '</div><div class="edu-desc">Idiomas: Español (Nativo) · Inglés (C1 — Dominio Profesional Completo)</div></div>'
        )
        skill_groups = [
            ("AI y Automatización", "ChatGPT API, Claude API, n8n, Make, Copywriting Programático, Motores de Reglas"),
            ("E-Commerce y Growth", "Shopify API, WordPress/WooCommerce, Pasarelas de Pago, CRO, SEO Técnico, Google Search Console, Google Ads"),
            ("Backend y Arquitectura", "Python, Django, PHP, Laravel, ASP.NET MVC, APIs RESTful, JWT, Arquitectura Modular"),
            ("Frontend", "JavaScript (ES6+), React.js, Vue.js, HTML5, CSS3, Bootstrap"),
            ("Cloud, DevOps y QA", "AWS (EC2, S3, RDS/Aurora), Docker, PHPUnit, Pipelines CI, Git, Jira, Scrum"),
            ("Bases de Datos y Datos", "PostgreSQL, MySQL, SQL, Optimización de Consultas, Pipelines CSV, FileMaker"),
        ]
    else:
        edu_html = (
            '<div class="edu-item"><div class="edu-header">'
            '<span class="edu-title">B.S. in Systems Engineering — <span class="edu-org">Mariana University</span></span>'
            '<span class="edu-year">Pasto, Colombia</span>'
            '</div><div class="edu-desc">Languages: Spanish (Native) · English (C1 — Full Professional Proficiency)</div></div>'
        )
        skill_groups = [
            ("AI Tools & Automation", "ChatGPT API, Claude API, n8n, Make, Programmatic Copywriting, Automated Audit & Pricing Pipelines"),
            ("E-Commerce & Growth", "Shopify API, WordPress/WooCommerce, Payment Gateways, CRO Engineering, Multi-Channel Sync, Technical SEO, Google Search Console, Google Ads"),
            ("Backend & Architecture", "Python, Django, PHP, Laravel, ASP.NET MVC, RESTful APIs, JWT Authentication, Modular Architecture"),
            ("Frontend", "JavaScript (ES6+), React.js, Vue.js, HTML5, CSS3, Bootstrap"),
            ("Cloud, DevOps & Testing", "AWS (EC2, S3, RDS MySQL/Aurora), Docker, PHPUnit, CI Pipelines, Git, Jira, Scrum"),
            ("Databases & Data", "PostgreSQL, MySQL, SQL, Relational Schema Design, Query Optimization, CSV Ingestion Pipelines, FileMaker"),
        ]

    # En track Full-Stack ponemos Backend/Frontend/Databases primero; en E-Com ponemos AI/E-Commerce primero.
    if track != "ecommerce":
        skill_groups = skill_groups[2:] + skill_groups[:2]

    skills_html = '<div class="skills-grid">' + "".join(
        f'<div class="skill-item"><span class="skill-category">{html.escape(cat)}:</span> {html.escape(vals)}</div>'
        for cat, vals in skill_groups
    ) + "</div>"

    # Inyectar tokens de tema sobrio profesional (sin foto, ATS-safe, <=2 paginas)
    theme_css = (
        "<style>:root{"
        "--accent-color:#1e3a5f;--secondary-color:#0e7490;"
        "--tag-color:#1e3a5f;--tag-bg:#f0f6fa;--tag-border:#cbdbe8;"
        "--font-size:10.5px;--page-margin:0.5in;--job-break-inside:avoid;"
        "}.header-title{font-size:13px;letter-spacing:0.05em;}"
        ".section{margin-bottom:13px;}.job{margin-bottom:10px;}.header{margin-bottom:14px;}</style></head>"
    )
    tpl = tpl.replace("</head>", theme_css, 1)

    replacements = {
        "{{LANG}}": lang,
        "{{NAME}}": html.escape(CANDIDATE_CONTACT["name"]),
        "{{PAGE_WIDTH}}": "8.5in",
        "{{PHOTO}}": "",
        "{{TITLE_BLOCK}}": f'<div class="header-title">{html.escape(headline)}</div>',
        "{{PHONE}}": html.escape(CANDIDATE_CONTACT["phone"]),
        "{{EMAIL}}": html.escape(CANDIDATE_CONTACT["email"]),
        "{{LINKEDIN_URL}}": html.escape(CANDIDATE_CONTACT["linkedin_url"]),
        "{{LINKEDIN_DISPLAY}}": html.escape(CANDIDATE_CONTACT["linkedin_display"]),
        "{{PORTFOLIO_URL}}": html.escape(CANDIDATE_CONTACT["portfolio_url"]),
        "{{PORTFOLIO_DISPLAY}}": html.escape(CANDIDATE_CONTACT["portfolio_display"]),
        "{{LOCATION}}": html.escape(CANDIDATE_CONTACT["location_es"] if lang == "es" else CANDIDATE_CONTACT["location_en"]),
        "{{SECTION_SUMMARY}}": "Resumen Profesional" if lang == "es" else "Professional Summary",
        "{{SUMMARY_TEXT}}": summary_html,
        "{{SECTION_COMPETENCIES}}": "Competencias Clave" if lang == "es" else "Core Competencies",
        "{{COMPETENCIES}}": comp_html,
        "{{SECTION_EXPERIENCE}}": "Experiencia Laboral" if lang == "es" else "Work Experience",
        "{{EXPERIENCE}}": exp_html,
        "{{SECTION_EDUCATION}}": "Educación e Idiomas" if lang == "es" else "Education & Languages",
        "{{EDUCATION}}": edu_html,
        "{{SECTION_SKILLS}}": "Habilidades Técnicas" if lang == "es" else "Technical Skills",
        "{{SKILLS}}": skills_html,
        "{{CONSENT}}": "",
    }
    for key, val in replacements.items():
        tpl = tpl.replace(key, val)

    # Eliminar secciones opcionales vacias (Projects, Certifications, Awards, Interests)
    for empty_marker in (
        r"<!-- PROJECTS -->[\s\S]*?</div>\s*(?=<!-- EDUCATION -->)",
        r"<!-- CERTIFICATIONS -->[\s\S]*?</div>\s*(?=<!-- AWARDS -->)",
        r"<!-- AWARDS -->[\s\S]*?</div>\s*(?=<!-- INTERESTS -->)",
        r"<!-- INTERESTS -->[\s\S]*?</div>\s*(?=<!-- SKILLS -->)",
    ):
        tpl = re.sub(empty_marker, "", tpl)

    return tpl


def _render_html_to_pdf(html_content: str, html_path: str, pdf_path: str, browser_page: Any = None) -> None:
    """Renderiza HTML -> PDF ATS-safe con Playwright Chromium."""
    os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(html_content)

    if browser_page is not None:
        browser_page.set_content(html_content, wait_until="load")
        browser_page.pdf(
            path=pdf_path,
            format="Letter",
            print_background=True,
            margin={"top": "0.48in", "right": "0.5in", "bottom": "0.48in", "left": "0.5in"},
        )
        return

    with _PDF_LOCK:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.set_content(html_content, wait_until="load")
                page.pdf(
                    path=pdf_path,
                    format="Letter",
                    print_background=True,
                    margin={"top": "0.48in", "right": "0.5in", "bottom": "0.48in", "left": "0.5in"},
                )
            finally:
                browser.close()


def _build_cover_letter_and_answers(
    company: str,
    title: str,
    track: str,
    lang: str,
    matched_skills: list[dict[str, Any]],
    top_star: dict[str, Any],
) -> dict[str, str]:
    """Genera Cover Letter, respuestas ATS y nota LinkedIn <=300 caracteres sin fabricar hechos."""
    skill_names = [s["name"].split("(")[0].strip() for s in matched_skills[:4]]
    skills_str = ", ".join(skill_names) if skill_names else "Laravel, Python/Django, Vue.js, React.js, PostgreSQL, and Shopify API"

    if lang == "es":
        if track == "ecommerce":
            cover_letter = (
                f"Hola equipo de {company},\n\n"
                f"Me postulo al rol de {title}. Cuento con más de 7 años de experiencia desarrollando plataformas web, "
                f"integraciones e-commerce (Shopify API, WordPress, pasarelas de pago y CRO) y flujos de automatización con IA "
                f"(APIs de ChatGPT/Claude, n8n y Make), directamente alineado con {skills_str}.\n\n"
                f"Entre mis resultados verificados destacan la sincronización automatizada de catálogos multicanal hacia Shopify "
                f"con 99.9% de precisión, optimizaciones SQL/caché y SEO que mejoraron la velocidad de carga en 45%, y el diseño "
                f"de un motor programático de validación de datos con 250+ funciones que redujo errores en más del 90%.\n\n"
                f"Trabajo 100% remoto desde Colombia (GMT-5, horario EST/CST) con inglés C1 avanzado y disponibilidad inmediata "
                f"para aportar impacto medible a {company}.\n\n"
                f"Cordialmente,\nAndres Caicedo\n+57 301 470 2909 · jeshua8es@gmail.com\n"
                f"LinkedIn: {CANDIDATE_CONTACT['linkedin_url']} · GitHub: {CANDIDATE_CONTACT['portfolio_url']}"
            )
            why_company = (
                f"Me entusiasma {company} por el reto de {title}, donde puedo combinar mis 7+ años en {skills_str} "
                f"con mi experiencia real automatizando catálogos Shopify (99.9% precisión), pipelines con ChatGPT/Claude + n8n/Make "
                f"y optimización de conversión/velocidad (+45%) para generar impacto directo en ingresos y eficiencia."
            )
        else:
            cover_letter = (
                f"Hola equipo de {company},\n\n"
                f"Presento mi postulación para {title}. Soy Ingeniero de Sistemas y Desarrollador Full-Stack Senior con más de "
                f"7 años diseñando, escalando y liderando plataformas web críticas en salud, gobierno y e-commerce usando {skills_str}.\n\n"
                f"He liderado equipos de hasta 10 ingenieros y especialistas, migrado monolitos a arquitecturas modulares reduciendo "
                f"la latencia en 55% con 99.9% de disponibilidad, creado motores de validación de datos de 250+ funciones (recortando "
                f"errores en >90%) y reducido tiempos de reportería institucional en 70%.\n\n"
                f"Opero 100% remoto desde Colombia (GMT-5, traslape directo con EE. UU. EST/CST) con inglés C1. Será un gusto "
                f"conversar sobre cómo apoyar las metas técnicas de {company}.\n\n"
                f"Cordialmente,\nAndres Caicedo\n+57 301 470 2909 · jeshua8es@gmail.com\n"
                f"LinkedIn: {CANDIDATE_CONTACT['linkedin_url']} · GitHub: {CANDIDATE_CONTACT['portfolio_url']}"
            )
            why_company = (
                f"Me motiva {company} porque el rol de {title} coincide directamente con mis 7+ años construyendo sistemas "
                f"escalables en {skills_str}. He entregado 99.9% de uptime, 55% menos latencia y pipelines automatizados con >90% "
                f"de reducción de errores liderando equipos de hasta 10 personas."
            )
        about_me = (
            f"Ingeniero de Sistemas con 7+ años de experiencia en {skills_str}, liderazgo técnico (equipos de 10 personas), "
            f"automatización de datos/IA y plataformas web de alta concurrencia con 99.9% de disponibilidad. Remoto desde Colombia (GMT-5, inglés C1)."
        )
        remote_tz = "100% remoto desde Pasto, Colombia (GMT-5 / horario EST-CST). Inglés C1 profesional y experiencia trabajando en modalidad remota/B2B."
        linkedin_note = (
            f"Hola! Acabo de postularme a {title} en {company}. Tengo 7+ años en {skills_str} (99.9% uptime, >90% menos errores en pipelines y Shopify/IA). "
            f"Remoto GMT-5 con inglés C1. ¿Podemos conectar?"
        )[:295]
    else:
        if track == "ecommerce":
            cover_letter = (
                f"Hello {company} team,\n\n"
                f"I am applying for the {title} role. I bring 7+ years of experience building scalable web backends, "
                f"Shopify/WordPress e-commerce integrations, and production AI automation workflows (ChatGPT/Claude APIs, n8n, Make), "
                f"directly aligned with {skills_str}.\n\n"
                f"Selected verified outcomes include automated multi-channel REST API catalog synchronization to Shopify at 99.9% accuracy, "
                f"checkout/CRO, technical SEO and caching optimizations improving page load speeds by 45%, and a 250+ function programmatic "
                f"data validation engine cutting error rates by over 90%.\n\n"
                f"Based in Colombia (GMT-5 — direct US EST/CST overlap) with full professional English (C1), I am ready to contribute "
                f"measurable revenue and operational efficiency to {company}.\n\n"
                f"Best regards,\nAndres Caicedo\n+57 301 470 2909 · jeshua8es@gmail.com\n"
                f"LinkedIn: {CANDIDATE_CONTACT['linkedin_url']} · GitHub: {CANDIDATE_CONTACT['portfolio_url']}"
            )
            why_company = (
                f"I am excited about {company} and the {title} opportunity because it sits right at the intersection of my 7+ years in "
                f"{skills_str}. I have built 99.9%-accurate Shopify catalog syncs, ChatGPT/Claude + n8n/Make automation workflows, and "
                f"CRO/performance upgrades (+45% page speed) that translate technical execution directly into business growth."
            )
        else:
            cover_letter = (
                f"Hello {company} team,\n\n"
                f"I am excited to apply for the {title} position. I am a Senior Full-Stack Software Engineer with 7+ years of experience "
                f"architecting, scaling, and leading mission-critical web platforms across healthcare, government, and e-commerce using {skills_str}.\n\n"
                f"In recent roles, I led cross-functional teams of 10 engineers and specialists, engineered an automated CSV ingestion and "
                f"250+ function validation engine cutting error rates by over 90% (days to minutes), migrated legacy monoliths to modular "
                f"JWT architectures reducing latency by 55% with 99.9% uptime, and cut institutional reporting times by 70%.\n\n"
                f"Working remotely from Colombia (GMT-5 — direct US EST/CST overlap) with C1 English, I would welcome the chance to help "
                f"{company} ship reliable, high-impact software.\n\n"
                f"Best regards,\nAndres Caicedo\n+57 301 470 2909 · jeshua8es@gmail.com\n"
                f"LinkedIn: {CANDIDATE_CONTACT['linkedin_url']} · GitHub: {CANDIDATE_CONTACT['portfolio_url']}"
            )
            why_company = (
                f"I am drawn to {company}'s {title} role because my 7+ years building production systems with {skills_str} directly match "
                f"your stack and scale. I bring hands-on leadership of 10-person teams, 99.9% uptime delivery, 55% latency reductions, and "
                f"high-volume data automation that cuts turnaround from days to minutes."
            )
        about_me = (
            f"Senior Full-Stack & AI Automation Engineer (7+ yrs) specialized in {skills_str}. Proven track record leading 10-person teams, "
            f"delivering 99.9% uptime, cutting latency 55%, automating 250+ data audit rules (>90% fewer errors), and building 99.9%-accurate Shopify/AI workflows."
        )
        remote_tz = "100% remote from Pasto, Colombia (GMT-5 — full US EST/CST business-hours overlap). C1 English; ready for B2B/contractor (Deel, Remote.com, Oyster) or EOR."
        linkedin_note = (
            f"Hi! I just applied for {title} at {company}. 7+ yrs in {skills_str} (99.9% uptime, 55% lower latency, >90% error cut via data/AI automation). "
            f"Remote GMT-5 (EST overlap), C1 English. Would love to connect!"
        )[:295]

    floor_usd = get_salary_floor_usd(track)
    annual_floor = floor_usd * 12
    if lang == "es":
        salary_expectation = (
            f"Desde ${floor_usd:,} USD/mes en adelante (${annual_floor:,}+ USD/año) en modalidad remota/B2B, "
            f"flexible según alcance del rol y paquete total."
        )
    else:
        salary_expectation = (
            f"${floor_usd:,}+ USD/month (${annual_floor:,}+ USD/year) remote B2B/EOR, "
            f"flexible depending on role scope and total compensation package."
        )

    return {
        "cover_letter": cover_letter,
        "why_company": why_company,
        "about_me": about_me,
        "relevant_project": f"{top_star['title']}: {top_star['star']}",
        "remote_timezone": remote_tz,
        "salary_expectation": salary_expectation,
        "linkedin_outreach": linkedin_note,
    }


def _optional_gemini_refine(
    company: str,
    title: str,
    jd_text: str,
    lang: str,
    track: str,
    base_answers: dict[str, str],
) -> tuple[dict[str, str], dict[str, Any], bool]:
    """Si GEMINI_API_KEY esta configurada, adapta CV (headline, resumen, bullets) + respuestas con cero fabricacion."""
    api_key = _load_env_key("GEMINI_API_KEY") or _load_env_key("GOOGLE_API_KEY")
    if not api_key:
        return base_answers, {}, False

    configured = _load_env_key("CAREER_OPS_GEMINI_MODEL")
    candidates: list[str] = []
    if configured and configured not in _DEPRECATED_GEMINI_MODELS:
        candidates.append(configured)
    for m in GEMINI_FALLBACK_MODELS:
        if m not in candidates:
            candidates.append(m)

    verified_bank = {
        r["id"]: {
            "company": r["company_es"] if lang == "es" else r["company_en"],
            "period": r["period_es"] if lang == "es" else r["period_en"],
            "bullets": [re.sub(r"<[^>]+>", "", b["es"] if lang == "es" else b["en"]) for b in r["bullets"]],
        }
        for r in EXPERIENCE_BANK
        if r["id"] in {"idsn", "freelance", "narino_gov", "proinsalud"}
    }

    jd_excerpt = (jd_text or "").strip()[:3400] or f"Role: {title} at {company} (track: {track})"
    prompt = (
        f"You are career-ops, an anti-fabrication CV & application tailoring engine for Andres Caicedo "
        f"(Systems Engineer, 7+ yrs, Colombia GMT-5 EST/CST overlap, C1 English).\n"
        f"STRICT ANTI-FABRICATION RULE: NEVER invent companies, tools, degrees, dates, or numbers. "
        f"Every claim MUST come directly from the verified facts below, rephrased naturally to mirror the JD's exact domain and keywords.\n"
        f"Target company: {company}\nTarget role: {title}\nTrack: {track}\nLanguage: {lang}\n"
        f"Job Description excerpt:\n{jd_excerpt}\n\n"
        f"Verified Experience Fact Bank:\n{json.dumps(verified_bank, ensure_ascii=False)}\n\n"
        f"Base Answers Draft:\n{json.dumps({'cover_letter': base_answers['cover_letter'], 'why_company': base_answers['why_company'], 'about_me': base_answers['about_me'], 'linkedin_outreach': base_answers['linkedin_outreach']}, ensure_ascii=False)}\n\n"
        f"Return ONLY valid JSON with these keys:\n"
        f"- cv_headline (string, concise truthful headline mirroring the target role + top 3 matched skills, max 95 chars)\n"
        f"- cv_summary (string, 3 crisp sentences tailored to the JD with verified metrics, plain text without HTML)\n"
        f"- role_bullets (object with keys 'idsn' [3 strings], 'freelance' [3 strings], 'narino_gov' [2 strings], 'proinsalud' [2 strings] — each bullet tailored to emphasize JD-relevant skills strictly from that role's verified facts)\n"
        f"- cover_letter (string, concise 3 short paragraphs addressing the company's actual domain & pain points)\n"
        f"- why_company (string, 2-3 specific sentences)\n"
        f"- about_me (string, 2 crisp sentences)\n"
        f"- linkedin_outreach (string, <=285 chars, direct punchy message to founder/CTO/hiring manager)"
    )

    for model in candidates:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        try:
            resp = httpx.post(
                url,
                timeout=22.0,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.3,
                        "responseMimeType": "application/json",
                    },
                },
            )
            if resp.status_code != 200:
                continue
            parts = resp.json()["candidates"][0]["content"]["parts"]
            raw_text = ""
            for part in parts:
                if isinstance(part, dict) and part.get("text") and not part.get("thought"):
                    raw_text = part["text"]
                    break
            if not raw_text:
                raw_text = next((p.get("text", "") for p in reversed(parts) if isinstance(p, dict) and p.get("text")), "")
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.I)
            parsed = json.loads(raw_text)
            updated = dict(base_answers)
            for k in ("cover_letter", "why_company", "about_me", "linkedin_outreach"):
                if isinstance(parsed.get(k), str) and len(parsed[k].strip()) >= 35:
                    updated[k] = parsed[k].strip()[:295] if k == "linkedin_outreach" else parsed[k].strip()

            cv_overrides: dict[str, Any] = {}
            if isinstance(parsed.get("cv_headline"), str) and 15 <= len(parsed["cv_headline"].strip()) <= 115:
                cv_overrides["headline"] = parsed["cv_headline"].strip()
            if isinstance(parsed.get("cv_summary"), str) and 80 <= len(parsed["cv_summary"].strip()) <= 750:
                cv_overrides["summary"] = html.escape(parsed["cv_summary"].strip())
            raw_bullets = parsed.get("role_bullets")
            if isinstance(raw_bullets, dict):
                clean_bullets: dict[str, list[str]] = {}
                for rid in ("idsn", "freelance", "narino_gov", "proinsalud"):
                    items = raw_bullets.get(rid)
                    if isinstance(items, list):
                        valid = [str(x).strip() for x in items if isinstance(x, str) and 30 <= len(x.strip()) <= 340]
                        if valid:
                            clean_bullets[rid] = valid
                if clean_bullets:
                    cv_overrides["bullets"] = clean_bullets
            return updated, cv_overrides, True
        except Exception:
            continue
    return base_answers, {}, False


def _next_report_number() -> int:
    os.makedirs(CAREER_OPS_REPORTS_DIR, exist_ok=True)
    highest = 0
    for fname in os.listdir(CAREER_OPS_REPORTS_DIR):
        m = re.match(r"^(\d{3})-", fname)
        if m:
            highest = max(highest, int(m.group(1)))
    return highest + 1


def _upsert_career_ops_tracker(
    report_num: int,
    company: str,
    title: str,
    track_label: str,
    grade_5: float,
    status: str,
    pdf_filename: str,
    apply_url: str,
    report_filename: str,
    notes: str,
) -> None:
    """Registra o actualiza la fila en `career-ops/data/applications.md`."""
    with _TRACKER_LOCK:
        os.makedirs(os.path.dirname(CAREER_OPS_TRACKER), exist_ok=True)
        if not os.path.isfile(CAREER_OPS_TRACKER):
            with open(CAREER_OPS_TRACKER, "w", encoding="utf-8") as fh:
                fh.write(
                    "# Career-Ops Application Tracker -- Andres Caicedo\n\n"
                    "| # | Date | Company | Role | Track | Score | Status | PDF | URL | Report | Notes |\n"
                    "|---|------|---------|------|-------|-------|--------|-----|-----|--------|-------|\n"
                )
        with open(CAREER_OPS_TRACKER, "r", encoding="utf-8") as fh:
            lines = fh.readlines()

        def _esc(val: str) -> str:
            return str(val or "").replace("|", "/").replace("\n", " ").strip()

        today = datetime.now().strftime("%Y-%m-%d")
        new_row = (
            f"| {report_num:03d} | {today} | {_esc(company)} | {_esc(title)} | {_esc(track_label)} "
            f"| {grade_5}/5 | {status} | `{_esc(pdf_filename)}` | {_esc(apply_url)} "
            f"| `reports/{_esc(report_filename)}` | {_esc(notes)[:120]} |\n"
        )
        updated = False
        for i, line in enumerate(lines):
            if apply_url and apply_url in line:
                lines[i] = new_row
                updated = True
                break
        if not updated:
            lines.append(new_row)
        with open(CAREER_OPS_TRACKER, "w", encoding="utf-8") as fh:
            fh.writelines(lines)


def mark_tracker_applied(company: str, title: str, apply_url: str = "") -> None:
    """Actualiza el estado a `Applied` en `career-ops/data/applications.md` cuando el usuario marca Hecha."""
    if not os.path.isfile(CAREER_OPS_TRACKER):
        return
    with _TRACKER_LOCK:
        try:
            with open(CAREER_OPS_TRACKER, "r", encoding="utf-8") as fh:
                lines = fh.readlines()
            changed = False
            comp_l = (company or "").strip().lower()
            title_l = (title or "").strip().lower()
            for i, line in enumerate(lines):
                if not line.startswith("|") or line.startswith("| #") or line.startswith("|---"):
                    continue
                if (apply_url and apply_url in line) or (comp_l and comp_l in line.lower() and title_l and title_l in line.lower()):
                    lines[i] = re.sub(r"\|\s*(Evaluated|Prepared|Ready)\s*\|", "| Applied |", line)
                    changed = True
            if changed:
                with open(CAREER_OPS_TRACKER, "w", encoding="utf-8") as fh:
                    fh.writelines(lines)
        except Exception:
            pass


def _write_markdown_report(
    report_num: int,
    company: str,
    title: str,
    apply_url: str,
    track: str,
    archetype: str,
    grade_5: float,
    verdict: str,
    liveness: str,
    knockout: str,
    matched_skills: list[dict[str, Any]],
    gap_skills: list[dict[str, Any]],
    stars: list[dict[str, Any]],
    answers: dict[str, str],
    pdf_filename: str,
) -> tuple[str, str]:
    """Escribe reporte A-G completo estilo Career-Ops en `career-ops/reports/`."""
    os.makedirs(CAREER_OPS_REPORTS_DIR, exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d")
    report_filename = f"{report_num:03d}-{_slugify(company, 28)}-{today}.md"
    report_path = os.path.join(CAREER_OPS_REPORTS_DIR, report_filename)

    match_rows = "\n".join(
        f"| {s['name']} | ✅ Verified | {s['proof']} |" for s in matched_skills
    ) or "| Core Full-Stack / Web | ✅ Verified | 7+ yrs production web platforms |"
    gap_rows = "\n".join(
        f"| {g['name']} | ⚠ Gap / Bridge | {g.get('gap_note', 'Clarify scope in interview')} |" for g in gap_skills
    ) or "| None critical detected | ✅ | Strong direct alignment |"
    star_md = "\n\n".join(f"### {st['title']}\n{st['star']}" for st in stars)

    md = (
        f"# Career-Ops Evaluation #{report_num:03d}: {company} — {title}\n\n"
        f"- **Date:** {today}\n"
        f"- **URL:** {apply_url}\n"
        f"- **Score:** **{grade_5}/5** ({verdict})\n"
        f"- **Selected Track:** `{track}` | **Archetype:** {archetype}\n"
        f"- **Liveness (Block G):** `{liveness}`\n"
        f"- **Knock-Out Check:** {knockout or '✅ Clear (no US-only / sponsorship blocker detected)'}\n"
        f"- **Tailored CV PDF:** `output/{pdf_filename}`\n\n"
        f"## Block A — Role & Archetype Summary\n"
        f"- Company: **{company}** | Role: **{title}**\n"
        f"- Recommended framing: **{archetype}** from Pasto, Colombia (GMT-5 / EST-CST overlap, C1 English).\n\n"
        f"## Block B — CV Match & Evidence Matrix\n\n"
        f"| Requirement | Status | Verified Evidence |\n"
        f"|-------------|--------|-------------------|\n"
        f"{match_rows}\n\n"
        f"### Gaps & Framing Bridges\n\n"
        f"| Skill in JD | Status | Honest Bridge |\n"
        f"|-------------|--------|---------------|\n"
        f"{gap_rows}\n\n"
        f"## Block C & D — Level, Remote & Compensation Strategy\n"
        f"- Position as Senior IC / Tech Lead (7+ yrs, led teams of 10 engineers & specialists).\n"
        f"- Highlight direct US EST/CST overlap (GMT-5) and seamless B2B/EOR contractor setup.\n\n"
        f"## Block E — Tailored Application Materials\n\n"
        f"### Cover Letter\n\n{answers['cover_letter']}\n\n"
        f"### Why {company}?\n\n{answers['why_company']}\n\n"
        f"### LinkedIn Outreach (<=300 chars)\n\n> {answers['linkedin_outreach']}\n\n"
        f"## Block F — Interview STAR+R Stories\n\n{star_md}\n"
    )
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write(md)
    return report_filename, report_path


def prepare_application(
    company: str,
    title: str,
    apply_url: str,
    source: str = "",
    description: str = "",
    location: str = "",
    salary: str = "",
    track_override: str = "auto",
    lang_override: str = "auto",
    fetch_live: bool = True,
    browser_page: Any = None,
) -> dict[str, Any]:
    """Ejecuta el pipeline completo de Career-Ops para una oferta y devuelve el pack listo."""
    app_key = application_key(company, title)
    cached = _find_cached_job(app_key, apply_url)
    base_desc = description or cached.get("description") or ""
    loc = location or cached.get("location") or ""
    sal = salary or cached.get("salary") or ""
    tags = cached.get("tags") or []

    # 1) Verificacion de vigencia + extraccion de JD completo
    if fetch_live and apply_url:
        live_info = fetch_live_jd(apply_url, base_desc)
        liveness = live_info["status"]
        jd_text = live_info["description"] or base_desc
    else:
        liveness = "cached"
        jd_text = base_desc

    full_text = f"{title} {company} {loc} {' '.join(str(t) for t in tags)} {sal} {jd_text}"
    full_text_lower = full_text.lower()
    profile = load_candidate_profile()

    # 2) Idioma + Track CV optimo
    lang = lang_override if lang_override in {"en", "es"} else detect_language(title, jd_text)
    auto_track, auto_track_label = classify_cv_track(title.lower(), full_text_lower, profile)
    if track_override in {"fullstack", "ecommerce", "hybrid"}:
        track = track_override
        track_label = {
            "fullstack": "🚀 CV Product & Full-Stack",
            "ecommerce": "🤖 CV AI & E-Com",
            "hybrid": "⚡ CV Product + AI",
        }[track]
    else:
        track = auto_track
        track_label = auto_track_label

    archetype = _detect_archetype(title, full_text_lower, track)
    knockout = detect_knockout_warning(full_text_lower, loc)
    salary_floor = get_salary_floor_usd(track, profile)
    est_monthly = parse_max_monthly_usd(sal) if sal else None
    if est_monthly is not None and est_monthly < salary_floor and not knockout:
        knockout = f"Salario bajo (${int(est_monthly):,}/mes < piso ${salary_floor:,}/mes)"

    # 3) Matriz de evidencia vs gaps reales
    matched_skills: list[dict[str, Any]] = []
    gap_skills: list[dict[str, Any]] = []
    for item in SKILL_CATALOG:
        if any(_contains_alias(full_text_lower, alias) for alias in item["aliases"]):
            if item["owned"]:
                matched_skills.append(item)
            else:
                gap_skills.append(item)

    # Score Career-Ops (1.0 - 5.0)
    base_ai_pct = int(cached.get("ai_match_score") or 0)
    if base_ai_pct <= 0:
        # Calcular rapidamente si viene de una URL suelta
        skill_pct = min(65, len(matched_skills) * 14)
        gap_pen = min(15, len(gap_skills) * 4)
        base_ai_pct = max(35, min(95, 38 + skill_pct - gap_pen))
    else:
        # Ajustar ligeramente si el JD completo trajo mas evidencia
        bonus = min(10, max(-6, (len(matched_skills) - len(gap_skills)) * 2))
        base_ai_pct = max(20, min(98, base_ai_pct + bonus))

    if liveness == "expired":
        grade_5, verdict = 1.0, "⛔ Oferta Expirada"
    else:
        grade_5, verdict = score_to_career_ops_grade(base_ai_pct, bool(knockout))

    # 4) Seleccion de historias STAR+R relevantes
    scored_stars = []
    for st in STAR_STORIES:
        hits = sum(1 for t in st["tags"] if t in full_text_lower)
        tb = 2 if track in st["tracks"] else 0
        scored_stars.append((hits * 2 + tb, st))
    scored_stars.sort(key=lambda x: x[0], reverse=True)
    top_stars = [x[1] for x in scored_stars[:3]]

    # 5) Cover letter, respuestas ATS, nota LinkedIn y adaptacion real de CV con Gemini (si hay API key)
    answers = _build_cover_letter_and_answers(company, title, track, lang, matched_skills, top_stars[0])
    answers, cv_overrides, used_llm = _optional_gemini_refine(company, title, jd_text, lang, track, answers)

    # 6) Generacion del CV PDF adaptado usando `career-ops/templates/cv-template.html`
    matched_names = [s["name"] for s in matched_skills]
    cv_html = _render_cv_html(
        company=company,
        title=title,
        track=track,
        lang=lang,
        full_text_lower=full_text_lower,
        matched_skill_names=matched_names,
        summary_override=cv_overrides.get("summary"),
        headline_override=cv_overrides.get("headline"),
        bullet_overrides=cv_overrides.get("bullets"),
    )
    os.makedirs(CAREER_OPS_OUTPUT_DIR, exist_ok=True)
    safe_stem = f"Andres-Caicedo-{_slugify(company, 22)}-{_slugify(title, 24)}-CV"
    pdf_filename = f"{safe_stem}.pdf"
    html_filename = f"{safe_stem}.html"
    pdf_path = os.path.join(CAREER_OPS_OUTPUT_DIR, pdf_filename)
    html_path = os.path.join(CAREER_OPS_OUTPUT_DIR, html_filename)
    _render_html_to_pdf(cv_html, html_path, pdf_path, browser_page=browser_page)

    # 7) Guardar reporte Markdown y sincronizar tracker Career-Ops
    report_num = _next_report_number()
    report_filename, report_path = _write_markdown_report(
        report_num=report_num,
        company=company,
        title=title,
        apply_url=apply_url,
        track=track,
        archetype=archetype,
        grade_5=grade_5,
        verdict=verdict,
        liveness=liveness,
        knockout=knockout,
        matched_skills=matched_skills,
        gap_skills=gap_skills,
        stars=top_stars,
        answers=answers,
        pdf_filename=pdf_filename,
    )
    tracker_status = "Expired" if liveness == "expired" else ("Knockout" if knockout else "Prepared")
    _upsert_career_ops_tracker(
        report_num=report_num,
        company=company,
        title=title,
        track_label=track_label,
        grade_5=grade_5,
        status=tracker_status,
        pdf_filename=pdf_filename,
        apply_url=apply_url,
        report_filename=report_filename,
        notes=f"{archetype} | {', '.join(matched_names[:3])}",
    )

    pack = {
        "application_key": app_key,
        "prepared_at": datetime.now().isoformat(timespec="seconds"),
        "company": company,
        "title": title,
        "source": source,
        "apply_url": apply_url,
        "lang": lang,
        "track": track,
        "track_label": track_label,
        "archetype": archetype,
        "grade_5": grade_5,
        "ai_match_score": base_ai_pct,
        "verdict": verdict,
        "liveness": liveness,
        "knockout_warning": knockout,
        "used_llm": used_llm,
        "llm_tailored_cv": bool(used_llm and cv_overrides),
        "matched_skills": [{"name": s["name"], "proof": s["proof"]} for s in matched_skills],
        "gap_skills": [{"name": g["name"], "note": g.get("gap_note", "")} for g in gap_skills],
        "star_stories": [{"title": s["title"], "star": s["star"]} for s in top_stars],
        "answers": answers,
        "pdf_filename": pdf_filename,
        "pdf_path": pdf_path,
        "pdf_url": f"/career-ops/pdf/{pdf_filename}",
        "report_filename": report_filename,
        "report_path": report_path,
    }

    os.makedirs(PACKS_DIR, exist_ok=True)
    pack_path = os.path.join(PACKS_DIR, f"{app_key}.json")
    with open(pack_path, "w", encoding="utf-8") as fh:
        json.dump(pack, fh, indent=2, ensure_ascii=False)
    pack["pack_path"] = pack_path

    # Guardar como pack activo para la extension de Chrome + registrar en SQLite pipeline
    try:
        with open(ACTIVE_PACK_PATH, "w", encoding="utf-8") as fh:
            json.dump(pack, fh, indent=2, ensure_ascii=False)
    except OSError:
        pass
    try:
        upsert_prepared_pipeline_entry(
            DB_PATH,
            company=company,
            title=title,
            source=source or "career-ops",
            apply_url=apply_url,
            track=track,
            grade_5=grade_5,
            pdf_filename=pdf_filename,
            notes=f"{archetype} | {verdict}",
        )
    except Exception:
        pass
    return pack


def _extract_title_and_company_from_url(url: str, fallback_text: str = "") -> tuple[str, str, str]:
    """Extrae titulo, empresa y JD desde cualquier URL externa (LinkedIn, Greenhouse, Lever, Ashby, etc.)."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""

    # ATS JSON directos primero (rapidos y precisos)
    try:
        if "greenhouse.io" in host:
            m = re.match(r"^/([^/]+)/jobs/(\d+)", path)
            if m:
                slug, job_id = m.group(1), m.group(2)
                resp = httpx.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{job_id}?content=true", timeout=8.0, headers={"User-Agent": _USER_AGENT})
                if resp.status_code == 200:
                    data = resp.json()
                    raw_html = data.get("content") or ""
                    clean = BeautifulSoup(html.unescape(raw_html), "html.parser").get_text("\n", strip=True)
                    return slug.replace("-", " ").title(), str(data.get("title") or "Software Engineer"), clean
        if "lever.co" in host:
            m = re.match(r"^/([^/]+)/([a-zA-Z0-9-]+)", path)
            if m:
                slug, job_id = m.group(1), m.group(2)
                resp = httpx.get(f"https://api.lever.co/v0/postings/{slug}/{job_id}", timeout=8.0, headers={"User-Agent": _USER_AGENT})
                if resp.status_code == 200:
                    data = resp.json()
                    return slug.replace("-", " ").title(), str(data.get("text") or "Software Engineer"), str(data.get("descriptionPlain") or "")
        if "ashbyhq.com" in host:
            m = re.match(r"^/([^/]+)/([a-zA-Z0-9-]+)", path)
            if m:
                slug, job_id = m.group(1), m.group(2)
                resp = httpx.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=8.0, headers={"User-Agent": _USER_AGENT})
                if resp.status_code == 200:
                    for j in resp.json().get("jobs") or []:
                        if j.get("id") == job_id or job_id in str(j.get("jobUrl") or ""):
                            desc = j.get("descriptionPlain") or BeautifulSoup(j.get("descriptionHtml") or "", "html.parser").get_text("\n", strip=True)
                            return slug.replace("-", " ").title(), str(j.get("title") or "Software Engineer"), desc
    except Exception:
        pass

    # Fallback HTML general (LinkedIn publico, Wellfound, Torre, sitios corporativos)
    company_guess = host.replace("www.", "").split(".")[0].title() if host else "Empresa Externa"
    title_guess = "Software Engineer"
    desc_text = fallback_text
    if url:
        try:
            resp = httpx.get(url, timeout=9.0, follow_redirects=True, headers={"User-Agent": _USER_AGENT})
            if 200 <= resp.status_code <= 299:
                soup = BeautifulSoup(resp.text, "html.parser")
                raw_title = ""
                og = soup.find("meta", attrs={"property": "og:title"})
                if og and og.get("content"):
                    raw_title = str(og["content"]).strip()
                elif soup.title and soup.title.string:
                    raw_title = soup.title.string.strip()
                elif soup.find("h1"):
                    raw_title = soup.find("h1").get_text(" ", strip=True)
                if raw_title:
                    # Ejemplos: "Senior Full-Stack Engineer at Acme | LinkedIn" o "Acme hiring Full Stack Developer"
                    cleaned = re.sub(r"\s*[\|\-]\s*(LinkedIn|Greenhouse|Lever|Ashby|Workable|Wellfound|Torre).*$", "", raw_title, flags=re.I).strip()
                    m_hiring = re.match(r"^(.+?)\s+hiring\s+(.+?)(?:\s+in\s+.+)?$", cleaned, flags=re.I)
                    m_at = re.match(r"^(.+?)\s+(?:at|en|@)\s+(.+)$", cleaned, flags=re.I)
                    if m_hiring:
                        company_guess, title_guess = m_hiring.group(1).strip(), m_hiring.group(2).strip()
                    elif m_at:
                        title_guess, company_guess = m_at.group(1).strip(), m_at.group(2).strip()
                    else:
                        title_guess = cleaned[:100]
                for tag in soup(["script", "style", "noscript", "nav", "footer"]):
                    tag.decompose()
                body_txt = (soup.find("main") or soup.find("article") or soup.body or soup).get_text("\n", strip=True)
                if len(body_txt) > len(desc_text):
                    desc_text = body_txt[:12000]
        except Exception:
            pass
    return company_guess, title_guess, desc_text


def analyze_external_job(
    url: str = "",
    jd_text: str = "",
    company: str = "",
    title: str = "",
    track_override: str = "auto",
    lang_override: str = "auto",
) -> dict[str, Any]:
    """Analiza y adapta CV para CUALQUIER vacante externa (URL o texto pegado de LinkedIn/Torre/DM)."""
    url = (url or "").strip()
    jd_text = (jd_text or "").strip()
    inferred_company, inferred_title, extracted_jd = (
        _extract_title_and_company_from_url(url, jd_text) if url else ("Empresa Externa", "Software Engineer", jd_text)
    )
    final_company = (company or "").strip() or inferred_company
    final_title = (title or "").strip() or inferred_title
    if not title and not url and jd_text:
        first_line = next((ln.strip() for ln in jd_text.splitlines() if len(ln.strip()) >= 5), "Software Engineer")
        final_title = first_line[:90]
    final_jd = jd_text if len(jd_text) >= len(extracted_jd) else extracted_jd
    return prepare_application(
        company=final_company,
        title=final_title,
        apply_url=url or "https://manual-jd.local",
        source="externo",
        description=final_jd,
        track_override=track_override,
        lang_override=lang_override,
        fetch_live=bool(url and not extracted_jd),
    )


def get_active_pack() -> dict[str, Any] | None:
    """Devuelve el ultimo pack Career-Ops preparado (usado por la extension de Chrome)."""
    if not os.path.isfile(ACTIVE_PACK_PATH):
        return None
    try:
        with open(ACTIVE_PACK_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def update_tracker_status(company: str, title: str, apply_url: str, status: str) -> None:
    """Sincroniza cualquier cambio de estado del embudo en `career-ops/data/applications.md`."""
    if not os.path.isfile(CAREER_OPS_TRACKER):
        return
    status_map = {
        "Preparada": "Prepared",
        "Aplicada": "Applied",
        "Entrevista": "Interview",
        "Oferta": "Offer",
        "Rechazada": "Rejected",
    }
    mapped = status_map.get(status, status)
    with _TRACKER_LOCK:
        try:
            with open(CAREER_OPS_TRACKER, "r", encoding="utf-8") as fh:
                lines = fh.readlines()
            comp_l = (company or "").strip().lower()
            title_l = (title or "").strip().lower()
            changed = False
            for i, line in enumerate(lines):
                if not line.startswith("|") or line.startswith("| #") or line.startswith("|---"):
                    continue
                if (apply_url and apply_url in line) or (comp_l and comp_l in line.lower() and title_l and title_l in line.lower()):
                    parts = line.split("|")
                    if len(parts) >= 9:
                        parts[7] = f" {mapped} "
                        lines[i] = "|".join(parts)
                        changed = True
            if changed:
                with open(CAREER_OPS_TRACKER, "w", encoding="utf-8") as fh:
                    fh.writelines(lines)
        except Exception:
            pass


def prepare_batch_top_fresh(limit: int = 5) -> list[dict[str, Any]]:
    """Prepara en lote las N ofertas mas recientes con mejor fit usando un solo Chromium."""
    if not os.path.isfile(CACHE_PATH):
        return []
    with open(CACHE_PATH, "r", encoding="utf-8") as fh:
        rows = (json.load(fh) or {}).get("rows") or []

    # Priorizar ofertas 'Para Atacar Hoy' (is_focus_target) ordenadas por Fit x Velocidad
    candidates = [
        r for r in rows
        if r.get("apply_url") and not r.get("knockout_warning") and (r.get("ai_match_score") or 0) >= 50
    ]
    candidates.sort(
        key=lambda r: (
            0 if r.get("is_focus_target") else 1,
            -float(r.get("attack_priority") or (r.get("ai_match_score") or 0)),
            r.get("order", 999),
        )
    )
    selected = candidates[: max(1, min(limit, 10))]
    if not selected:
        return []

    results: list[dict[str, Any]] = []
    with _PDF_LOCK:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                for row in selected:
                    try:
                        pack = prepare_application(
                            company=row.get("company", ""),
                            title=row.get("title", ""),
                            apply_url=row.get("apply_url", ""),
                            source=row.get("source", ""),
                            description=row.get("description", ""),
                            location=row.get("location", ""),
                            salary=row.get("salary", ""),
                            fetch_live=True,
                            browser_page=page,
                        )
                        results.append(pack)
                    except Exception as err:
                        results.append({
                            "company": row.get("company", ""),
                            "title": row.get("title", ""),
                            "error": str(err)[:200],
                        })
            finally:
                browser.close()
    return results


def list_prepared_packs() -> dict[str, dict[str, Any]]:
    """Devuelve un mapa application_key -> resumen del pack ya preparado."""
    packs: dict[str, dict[str, Any]] = {}
    if not os.path.isdir(PACKS_DIR):
        return packs
    for fname in os.listdir(PACKS_DIR):
        if not fname.endswith(".json"):
            continue
        fpath = os.path.join(PACKS_DIR, fname)
        try:
            with open(fpath, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            key = data.get("application_key")
            if key:
                packs[key] = data
        except Exception:
            continue
    return packs


def get_pack_by_key(app_key: str) -> dict[str, Any] | None:
    if not app_key or not re.match(r"^[a-f0-9]{16,64}$", app_key):
        return None
    fpath = os.path.join(PACKS_DIR, f"{app_key}.json")
    if not os.path.isfile(fpath):
        return None
    try:
        with open(fpath, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def generate_master_cvs(output_dir: str = MASTER_CVS_DIR) -> list[dict[str, str]]:
    """Genera los 2 CVs maestros 2026 ATS-safe (1 columna, sin foto, ingles impecable, fechas exactas)."""
    os.makedirs(output_dir, exist_ok=True)
    specs = [
        {
            "stem": "Andres-Caicedo-Senior-Product-FullStack-AI-Engineer-CV",
            "track": "fullstack",
            "title": "Senior Product & Full-Stack Engineer",
            "headline": "Senior Product & Full-Stack Engineer — Python · Laravel · React · AWS · AI Workflows",
            "jd_focus": "product engineer full-stack python django laravel react vue postgresql aws docker phpunit ai automation api architecture tech lead",
            "matched": [
                "Product Engineering",
                "Python / Django",
                "PHP / Laravel",
                "React.js",
                "PostgreSQL / MySQL / SQL",
                "AWS (EC2, S3, RDS)",
                "Docker & CI/Automated Testing",
                "AI Automation (ChatGPT / Claude / n8n / Make)",
                "RESTful APIs & Integrations",
            ],
        },
        {
            "stem": "Andres-Caicedo-AI-Automation-Ecommerce-Systems-Engineer-CV",
            "track": "ecommerce",
            "title": "AI Automation & E-Commerce Systems Engineer",
            "headline": "AI Automation & E-Commerce Systems Engineer — LLM APIs · n8n · Shopify · Python",
            "jd_focus": "ai automation chatgpt claude openai anthropic n8n make shopify api catalog sync ecommerce cro conversion payment gateway checkout seo google ads search console performance caching",
            "matched": [
                "AI Automation (ChatGPT / Claude / n8n / Make)",
                "Shopify API & E-Commerce",
                "Technical SEO / CRO / Payment Gateways",
                "Data Pipelines & Validation Engines",
                "RESTful APIs & Integrations",
                "Python / Django",
                "PHP / Laravel",
                "AWS (EC2, S3, RDS)",
                "WordPress / WooCommerce",
            ],
        },
    ]

    generated: list[dict[str, str]] = []
    with _PDF_LOCK:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                for spec in specs:
                    cv_html = _render_cv_html(
                        company="Target Startup",
                        title=spec["title"],
                        track=spec["track"],
                        lang="en",
                        full_text_lower=spec["jd_focus"],
                        matched_skill_names=spec["matched"],
                        headline_override=spec["headline"],
                    )
                    html_path = os.path.join(output_dir, f"{spec['stem']}.html")
                    pdf_path = os.path.join(output_dir, f"{spec['stem']}.pdf")
                    _render_html_to_pdf(cv_html, html_path, pdf_path, browser_page=page)
                    generated.append({
                        "track": spec["track"],
                        "title": spec["title"],
                        "pdf_path": pdf_path,
                        "html_path": html_path,
                    })
            finally:
                browser.close()
    return generated
