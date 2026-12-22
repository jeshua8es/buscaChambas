"""Cálculo del score final de una oferta combinando elegibilidad LatAm, historial y catálogo curado."""
import os
import re
from typing import Any

import yaml

from ai_matcher import evaluate_job, is_us_only_trap
from connectors.base import Job

WEIGHT_AI_MATCH = 0.50         # peso del motor semantico AI Match (stack, rol, seniority, USA/USD)
WEIGHT_LATAM_ELIGIBLE = 0.20   # peso de elegibilidad LatAm/Colombia
WEIGHT_COMPANY_HISTORY = 0.12  # peso del historial de la empresa contratando LatAm
WEIGHT_CURATED_BOOST = 0.12    # peso del catálogo curado de empresas USA/nearshore
WEIGHT_BILINGUAL = 0.06        # peso de señal bilingüe/inglés

LATAM_LOCATION_KEYWORDS = [
    "latam",
    "latin america",
    "latin-america",
    "latinoamerica",
    "latinoamérica",
    "latino america",
    "america latina",
    "américa latina",
    "colombia",
    "argentina",
    "mexico",
    "méxico",
    "brazil",
    "brasil",
    "peru",
    "perú",
    "uruguay",
    "south america",
    "south-america",
    "sur america",
    "sudamerica",
    "sudamérica",
    "remote from latin america",
    "remoto desde latinoamérica",
    "remote latam",
    "remoto latam",
    "nearshore",
    "worldwide",
    "anywhere",
    "work from anywhere",
    "remote (global)",
    "americas",
    "global",
    "all countries",
    "us-to-latam",
    "remote anywhere",
    "fully remote",
    "global remote",
    "remote-first",
    "remote first",
    "distributed",
    "international",
    "europe / latam",
    "canada / latam",
]

COLOMBIA_EXCLUSION_KEYWORDS = [
    "chile only",
    "only in chile",
    "solo chile",
    "sólo chile",
    "residentes en chile",
    "residencia en chile",
    "residir en chile",
    "must be based in chile",
    "based in chile",
    "eu only",
    "europe only",
    "european union only",
    "must reside in europe",
    "must be based in europe",
    "eu work permit",
    "uk only",
    "united kingdom only",
    "right to work in the uk",
    "authorized to work in the uk",
    "canada only",
    "must reside in canada",
    "authorized to work in canada",
    "germany only",
    "based in germany",
    "brazil only",
    "only in brazil",
    "somente brasil",
    "mexico only",
    "solo mexico",
    "solo méxico",
    "argentina only",
    "solo argentina",
    "spain only",
    "solo españa",
    "residir en españa",
]

# Marcadores explicitos en job.location / job.tags que SI permiten postular desde Colombia.
_OPEN_LOCATION_MARKERS = (
    "colombia",
    "bogota",
    "bogotá",
    "medellin",
    "medellín",
    "latam",
    "latin america",
    "latin-america",
    "latinoamerica",
    "latinoamérica",
    "america latina",
    "américa latina",
    "south america",
    "south-america",
    "sudamerica",
    "sudamérica",
    "sur america",
    "worldwide",
    "anywhere",
    "work from anywhere",
    "all countries",
    "global",
    "us-to-latam",
    "usa -> latam",
    "nearshore",
    "americas",
)

# Frases EXPLICITAS en la descripcion (nunca palabras genericas como 'global' o 'distributed'
# que cualquier empresa usa en 'we are a global leader' o 'distributed systems').
_EXPLICIT_DESC_ELIGIBILITY = (
    "remote from latin america",
    "remoto desde latinoamérica",
    "remoto desde latinoamerica",
    "remote latam",
    "remoto latam",
    "hiring in colombia",
    "based in colombia",
    "colombia",
    "latin america",
    "latinoamérica",
    "latinoamerica",
    "south america",
    "work from anywhere",
    "remote anywhere",
    "remote worldwide",
    "hiring globally",
    "anywhere in the world",
    "open to candidates worldwide",
    "worldwide remote",
    "nearshore",
)

# Paises / ciudades / regiones en job.location que bloquean a candidatos de Colombia
# cuando job.location NO incluye tambien Colombia / LATAM / Worldwide.
_RESTRICTED_LOCATION_RE = re.compile(
    r"\b("
    r"united states|u\.s\.a\.?|usa|u\.s\.|us only|north america|"
    r"new york|san francisco|los angeles|austin|seattle|boston|chicago|miami|denver|atlanta|dallas|philadelphia|houston|provo|tampa|santa clara|east coast|west coast|"
    r"canada|toronto|vancouver|montreal|"
    r"united kingdom|england|scotland|london|manchester|uk|"
    r"germany|deutschland|berlin|munich|münchen|hamburg|stuttgart|cologne|düsseldorf|frankfurt|homeoffice|"
    r"france|paris|lille|bordeaux|lyon|"
    r"spain|españa|madrid|barcelona|"
    r"poland|warsaw|krakow|wroclaw|"
    r"switzerland|zurich|zürich|basel|geneva|"
    r"netherlands|holland|amsterdam|rotterdam|"
    r"ireland|dublin|cork|portugal|lisbon|porto|braga|"
    r"romania|bucharest|cluj|iași|iasi|"
    r"italy|milan|rome|sweden|stockholm|belgium|brussels|austria|vienna|denmark|norway|finland|czech|prague|hungary|ukraine|greece|estonia|"
    r"europe|european union|emea|eu|"
    r"india|bangalore|bengaluru|hyderabad|mumbai|pune|delhi|noida|"
    r"australia|sydney|melbourne|new zealand|singapore|japan|tokyo|korea|china|hong kong|taiwan|philippines|vietnam|indonesia|malaysia|thailand|pakistan|bangladesh|turkey|apac|"
    r"latvia|lithuania|slovakia|slovenia|croatia|bulgaria|serbia|cyprus|malta|luxembourg|iceland|"
    r"israel|tel aviv|uae|dubai|south africa|nigeria|kenya|egypt|morocco|"
    r"brazil|brasil|são paulo|sao paulo|mexico|méxico|argentina|buenos aires|chile|santiago|peru|perú|uruguay|costa rica|ecuador|panama|puerto rico"
    r")\b|,\s*(?:al|ak|az|ar|ca|co|ct|de|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)\b",
    re.I,
)

FREELANCE_KEYWORDS = [
    "fixed price",
    "fixed-price",
    "project-based",
    "one-time project",
    "hourly rate",
    "freelance",
    "contract project",
]

BILINGUAL_KEYWORDS = [
    "bilingual",
    "bilingüe",
    "english b2",
    "english c1",
    "fluent english",
    "english required",
    "english proficiency",
]

ROLE_KEYWORDS = [
    "web developer",
    "web development",
    "frontend",
    "front-end",
    "front end",
    "fullstack",
    "full-stack",
    "full stack",
    "backend",
    "back-end",
    "back end",
    "software developer",
    "software engineer",
    "software architect",
    "solutions architect",
    "tech lead",
    "technical lead",
    "staff engineer",
    "principal engineer",
    "engineering manager",
    "javascript developer",
    "typescript",
    "react developer",
    "react.js",
    "reactjs",
    "next.js",
    "nextjs",
    "vue developer",
    "vue.js",
    "vuejs",
    "angular developer",
    "node developer",
    "node.js",
    "nodejs",
    "python developer",
    "python engineer",
    "django",
    "fastapi",
    "php developer",
    "laravel",
    "data engineer",
    "data pipeline",
    "ai engineer",
    "platform engineer",
    "cloud engineer",
    "devops engineer",
    "api developer",
    "wordpress developer",
    "wordpress dev",
    "wordpress",
    "shopify",
    "shopify developer",
    "liquid",
    "woocommerce",
    "e-commerce",
    "ecommerce",
    "ai automation",
    "automation engineer",
    "workflow automation",
    "n8n",
    "make.com",
    "product engineer",
    "founding engineer",
    "ai solutions",
    "ai workflow",
    "ai agent",
    "llm engineer",
    "forward deployed",
    "forward-deployed",
    "solutions engineer",
    "internal tools",
    "revops",
    "cro engineer",
    "growth engineer",
    "integration engineer",
    "integrations engineer",
    "data automation",
    "applied ai",
]


def is_relevant_role(job: Job) -> bool:
    """Filtra por ofertas de desarrollo web/fullstack/frontend, descartando roles ajenos (legal, ventas, salud, etc.)."""
    haystack = f"{job.title} {' '.join(job.tags)} {job.description}".lower()
    return any(keyword in haystack for keyword in ROLE_KEYWORDS)


# Nicho dedicado: desarrollo e-commerce sobre Shopify y WordPress. Cubre el perfil
# híbrido técnico-comercial (Liquid, WooCommerce, CRO/SEO) pero con un filtro enfocado
# en la PLATAFORMA para no capturar roles puros de marketing/SEO.
ECOMMERCE_NICHE_KEYWORDS = [
    "shopify",
    "liquid",
    "wordpress",
    "woocommerce",
    "e-commerce",
    "ecommerce",
    "cro engineer",
]


def is_ecommerce_niche(job: Job) -> bool:
    """Detecta si una oferta pertenece al nicho Shopify/WordPress (desarrollo e-commerce)."""
    haystack = f"{job.title} {' '.join(job.tags)} {job.description}".lower()
    return any(keyword in haystack for keyword in ECOMMERCE_NICHE_KEYWORDS)




# Canal "Marketing" ENFOCADO al perfil tecnico real de Andres (E-Commerce, Shopify,
# WordPress/WooCommerce, CRO, Technical SEO, Google Ads/Analytics, Growth Engineering y
# AI Automation). Se eliminan terminos no tecnicos (social media, influencer, PR, video/foto)
# que saturaban el reporte con ruido de bajo fit.
MARKETING_NICHE_KEYWORDS = [
    "shopify",
    "shopify plus",
    "liquid",
    "wordpress",
    "woocommerce",
    "e-commerce",
    "ecommerce",
    "technical seo",
    "seo engineer",
    "seo specialist",
    "google search console",
    "google ads",
    "web analytics",
    "conversion optimization",
    "cro",
    "conversion rate",
    "growth engineer",
    "marketing engineer",
    "marketing automation",
    "martech",
    "klaviyo",
    "hubspot",
    "payment gateway",
    "checkout optimization",
    "n8n",
    "make.com",
    "ai automation",
    "workflow automation",
]


def is_marketing_niche(job: Job) -> bool:
    """Detecta si una oferta pertenece al canal Marketing (e-commerce o marketing digital).

    Es más amplia que `is_ecommerce_niche`: suma roles de marketing digital para que el
    canal Marketing capte empleo formal y freelance desde múltiples fuentes, no solo
    proyectos de Shopify/WordPress.
    """
    haystack = f"{job.title} {' '.join(job.tags)} {job.description}".lower()
    return any(keyword in haystack for keyword in MARKETING_NICHE_KEYWORDS)

HYBRID_ONSITE_KEYWORDS = [
    "hybrid",
    "híbrido",
    "hibrido",
    "híbrida",
    "hibrida",
    "on-site",
    "onsite",
    "on site",
    "in office",
    "in-office",
    "presencial",
    "not remote",
    "no remote",
]


def is_remote_job(job: Job) -> bool:
    """Descarta ofertas presenciales o híbridas: solo deben pasar ofertas 100% remotas."""
    if not job.remote:
        return False
    haystack = f"{job.title} {job.location} {job.description}".lower()
    return not any(keyword in haystack for keyword in HYBRID_ONSITE_KEYWORDS)


def is_latam_eligible(job: Job) -> bool:
    """Filtro estricto de elegibilidad real desde Colombia (evita trampas US/EU/pais-unico)."""
    loc = (job.location or "").strip().lower()
    tags_txt = " ".join(str(t) for t in (job.tags or [])).lower()
    desc = (job.description or "").lower()
    full = f"{job.title} {loc} {tags_txt} {desc}".lower()

    # 1) Exclusiones explícitas (US-only, EU-only, UK-only, Chile-only, etc.)
    if any(keyword in full for keyword in COLOMBIA_EXCLUSION_KEYWORDS):
        return False
    if is_us_only_trap(f"{job.title} {job.description}", job.location):
        return False

    # Si el TITULO explicita una restriccion de otro pais (ej. '(Remote, India)', '(UK Only)')
    if re.search(r"\((?:remote[,\s-]*)?(?:india|uk|united kingdom|usa|us only|germany|poland|brazil|mexico|argentina|chile|spain|france|canada|australia)\)", (job.title or "").lower()):
        return False

    # 2) Revisar primero job.location (sin dejar que una etiqueta genérica de búsqueda
    #    oculte un país restringido como 'Chile', 'Brazil', 'United States' o 'Thailand').
    loc_is_open = any(m in loc for m in _OPEN_LOCATION_MARKERS) or ("us-to-latam" in tags_txt)

    # Si job.location nombra un país/ciudad/región fuera de Colombia/LATAM/Worldwide
    # (ej. 'United States', 'France', 'Germany', 'Poland', 'New York', 'Brazil', 'Chile', 'India')
    # y NO declara apertura a Colombia/LATAM/Worldwide en su propia ubicación, se descarta.
    if loc and not loc_is_open and _RESTRICTED_LOCATION_RE.search(loc):
        return False

    # 3) Confirmación positiva: abierta en location O frase explícita de contratación en descripción.
    if loc_is_open:
        return True
    return any(phrase in desc for phrase in _EXPLICIT_DESC_ELIGIBILITY)


def classify_job_type(job: Job) -> str:
    haystack = f"{job.title} {job.description} {' '.join(job.tags)}".lower()
    if any(keyword in haystack for keyword in FREELANCE_KEYWORDS):
        return "freelance"
    return "empleo"


def is_bilingual(job: Job) -> bool:
    haystack = f"{job.description} {job.title}".lower()
    return any(keyword in haystack for keyword in BILINGUAL_KEYWORDS)


def load_curated_companies(path: str = "curated_companies.yaml") -> dict[str, float]:
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    result: dict[str, float] = {}
    for entry in data.get("companies", []):
        boost_weight = entry.get("boost_weight", 0.0)
        result[entry["name"].strip().lower()] = boost_weight
        for alias in entry.get("aliases", []):
            result[alias.strip().lower()] = boost_weight
    return result


def score_job(job: Job, history_db: Any, curated: dict[str, float]) -> dict[str, Any]:
    latam_ok = is_latam_eligible(job)
    latam_component = 1.0 if latam_ok else 0.0
    history_component = history_db.get_company_score(job.company)
    curated_component = curated.get(job.company.strip().lower(), 0.0)
    bilingual_ok = is_bilingual(job)
    bilingual_component = 1.0 if bilingual_ok else 0.0

    ai_eval = evaluate_job(
        job,
        curated_weight=curated_component,
        history_score=history_component,
        is_latam=latam_ok,
        is_bilingual_flag=bilingual_ok,
    )
    ai_component = ai_eval["ai_match_float"] / 100.0

    score_final = round(
        (
            ai_component * WEIGHT_AI_MATCH
            + latam_component * WEIGHT_LATAM_ELIGIBLE
            + history_component * WEIGHT_COMPANY_HISTORY
            + curated_component * WEIGHT_CURATED_BOOST
            + bilingual_component * WEIGHT_BILINGUAL
        )
        * 100,
        1,
    )

    return {
        "job": job,
        "score": score_final,
        "job_type": classify_job_type(job),
        "is_bilingual": bilingual_ok,
        "is_latam_eligible": latam_ok,
        "ai_match_score": ai_eval["ai_match_score"],
        "ai_match_tier": ai_eval["ai_match_tier"],
        "ai_match_badge": ai_eval["ai_match_badge"],
        "ai_match_reasons": ai_eval["ai_match_reasons"],
        "is_us_market": ai_eval["is_us_market"],
        "matched_skills": ai_eval["matched_skills"],
        "salary": ai_eval["salary"],
        "cv_track": ai_eval["cv_track"],
        "cv_track_label": ai_eval["cv_track_label"],
        "career_ops_grade": ai_eval["career_ops_grade"],
        "career_ops_verdict": ai_eval["career_ops_verdict"],
        "knockout_warning": ai_eval["knockout_warning"],
        "breakdown": {
            "ai_match": ai_component,
            "latam": latam_component,
            "history": history_component,
            "curated": curated_component,
            "bilingual": bilingual_component,
        },
    }
