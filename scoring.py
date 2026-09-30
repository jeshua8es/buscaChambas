"""Cálculo del score final de una oferta combinando elegibilidad LatAm, historial y catálogo curado."""
import os
from typing import Any

import yaml

from connectors.base import Job

WEIGHT_LATAM_ELIGIBLE = 0.40  # peso de si la oferta es apta para LatAm por ubicación/tags
WEIGHT_COMPANY_HISTORY = 0.25  # peso del historial de la empresa contratando LatAm
WEIGHT_CURATED_BOOST = 0.20  # peso del catálogo curado de empresas conocidas
WEIGHT_BILINGUAL = 0.15  # peso de si la oferta pide/permite inglés bilingüe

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
    "south america",
    "south-america",
    "sur america",
    "sudamerica",
    "sudamérica",
    "remote from latin america",
    "remoto desde latinoamérica",
    "worldwide",
    "anywhere",
    "remote (global)",
    "americas",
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
]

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
    "javascript developer",
    "react developer",
    "react.js",
    "reactjs",
    "vue developer",
    "vue.js",
    "angular developer",
    "node developer",
    "node.js",
    "php developer",
    "wordpress developer",
    "wordpress dev",
    "wordpress",
    "shopify",
    "shopify developer",
    "liquid",
    "woocommerce",
    "e-commerce",
    "ecommerce",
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
]


def is_ecommerce_niche(job: Job) -> bool:
    """Detecta si una oferta pertenece al nicho Shopify/WordPress (desarrollo e-commerce)."""
    haystack = f"{job.title} {' '.join(job.tags)} {job.description}".lower()
    return any(keyword in haystack for keyword in ECOMMERCE_NICHE_KEYWORDS)




# Canal "Marketing" AMPLIADO: además del nicho Shopify/WordPress/e-commerce, incluye roles
# de marketing digital (SEO, SEM, PPC, content, social media, email, growth, branding...).
# Esto permite que el canal Marketing aparezca desde MÁS fuentes y con empleo formal,
# no solo los proyectos de Freelancer.com que llegaban antes por el keyword "shopify".
MARKETING_NICHE_KEYWORDS = [
    "shopify",
    "liquid",
    "wordpress",
    "woocommerce",
    "e-commerce",
    "ecommerce",
    "digital marketing",
    "marketing",
    "seo",
    "sem",
    "ppc",
    "google ads",
    "google adwords",
    "facebook ads",
    "meta ads",
    "paid media",
    "paid social",
    "performance marketing",
    "content marketing",
    "content strategist",
    "content writer",
    "email marketing",
    "email marketer",
    "email campaign",
    "social media",
    "community manager",
    "social media manager",
    "growth marketing",
    "growth hacker",
    "growth hacking",
    "inbound marketing",
    "outbound marketing",
    "brand marketing",
    "brand manager",
    "copywriter",
    "copywriting",
    "marketing automation",
    "ads manager",
    "media buyer",
    "affiliate marketing",
    "influencer marketing",
    "lifecycle marketing",
    "product marketing",
    "marketing manager",
    "marketing specialist",
    "marketing coordinator",
    "marketing analyst",
    "marketing communications",
    "public relations",
    "advertising",
    "crm",
    "web analytics",
    "conversion optimization",
    "sales funnel",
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
    haystack = f"{job.location} {' '.join(job.tags)} {job.description}".lower()
    if any(keyword in haystack for keyword in COLOMBIA_EXCLUSION_KEYWORDS):
        return False
    return any(keyword in haystack for keyword in LATAM_LOCATION_KEYWORDS)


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
    latam_component = 1.0 if is_latam_eligible(job) else 0.0
    history_component = history_db.get_company_score(job.company)
    curated_component = curated.get(job.company.strip().lower(), 0.0)
    bilingual_component = 1.0 if is_bilingual(job) else 0.0

    score_final = round(
        (
            latam_component * WEIGHT_LATAM_ELIGIBLE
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
        "is_bilingual": bilingual_component == 1.0,
        "is_latam_eligible": latam_component == 1.0,
        "breakdown": {
            "latam": latam_component,
            "history": history_component,
            "curated": curated_component,
            "bilingual": bilingual_component,
        },
    }
