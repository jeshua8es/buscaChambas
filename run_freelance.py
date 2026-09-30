"""Busca proyectos freelance web en Freelancer.com y Workana, sin automatizar propuestas."""
import argparse
import os
import re

from connectors import FREELANCE_CONNECTOR_TYPES, build_connectors
from freelance_report import generate_freelance_report
from platform_discovery import refresh_catalog
from report import open_report

ROLE_KEYWORDS = (
    "web development", "web developer", "full stack", "fullstack", "frontend", "front-end",
    "backend", "back-end", "react", "vue", "angular", "javascript", "node", "node.js",
    "python", "django", "php", "wordpress", "woocommerce", "shopify", "e-commerce", "ecommerce",
)

SOURCE_ACCESS = {
    "freelancer": "Puede requerir créditos",
    "freelancermap": "Aplicación en plataforma",
    "workana": "Aplicación en plataforma",
    "peoplehour": "Cuota de propuestas gratis limitada",
    "truelancer": "Cuota de propuestas gratis limitada",
}

SEARCH_WINDOW_HOURS = 24

IN_PERSON_KEYWORDS = (
    "hybrid", "híbrido", "hibrido", "híbrida", "hibrida", "on-site", "onsite", "on site", "in-office", "in office",
    "presencial", "relocation required", "must relocate",
)

COLOMBIA_BLOCK_KEYWORDS = (
    "us only", "usa only", "united states only", "u.s. only", "only us",
    "canada only", "uk only", "europe only", "eu only", "chile only", "solo chile", "sólo chile",
    "residentes en chile", "residencia en chile", "residir en chile", "citizen required",
    "work authorization in us", "must be based in chile", "based in chile",
)

ENGLISH_KEYWORDS = ("english", "fluent english", "english required", "c1", "b2")
SPANISH_KEYWORDS = ("spanish", "español", "bilingual", "bilingüe")


def is_relevant_project(job) -> bool:
    haystack = f"{job.title} {' '.join(job.tags)} {job.description}".lower()
    return any(keyword in haystack for keyword in ROLE_KEYWORDS)


def is_remote_eligible_for_colombia(job) -> bool:
    """Descarta solo trabajo presencial, híbrido o que exija reubicación."""
    location = (job.location or "").lower()
    description = (job.description or "").lower()
    haystack = f"{job.title} {location} {description}".lower()
    return job.remote and not any(keyword in haystack for keyword in IN_PERSON_KEYWORDS)


def has_english_context(job) -> bool:
    haystack = f"{job.title} {' '.join(job.tags)} {job.description}".lower()
    return any(keyword in haystack for keyword in ENGLISH_KEYWORDS)


def is_freelance_open_eligible(job) -> bool:
    """Conserva proyectos remotos abiertos a una persona ubicada en Colombia."""
    return is_remote_eligible_for_colombia(job) and is_colombia_eligible(job)


def is_colombia_eligible(job) -> bool:
    haystack = f"{job.title} {job.location} {job.description}".lower()
    return not any(keyword in haystack for keyword in COLOMBIA_BLOCK_KEYWORDS)


def is_bilingual_context(job) -> bool:
    haystack = f"{job.title} {job.description}".lower()
    has_english = any(keyword in haystack for keyword in ENGLISH_KEYWORDS)
    has_spanish = any(keyword in haystack for keyword in SPANISH_KEYWORDS)
    return has_english and has_spanish


def project_priority(job) -> dict:
    haystack = f"{job.title} {' '.join(job.tags)} {job.description}".lower()
    matches = sum(keyword in haystack for keyword in ROLE_KEYWORDS)
    bid_match = re.search(r"Propuestas actuales: (\d+)", job.description)
    bid_count = int(bid_match.group(1)) if bid_match else None
    score = min(matches, 4) * 20
    if bid_count is not None:
        score += 20 if bid_count <= 5 else 10 if bid_count <= 15 else 0
    if job.salary:
        score += 5
    if is_colombia_eligible(job):
        score += 10
    if is_bilingual_context(job):
        score += 10

    priority = "green" if score >= 60 else "yellow" if score >= 35 else "red"
    label = {"green": "Alta afinidad", "yellow": "Revisar", "red": "Baja afinidad"}[priority]
    return {
        "priority": priority,
        "priority_label": label,
        "priority_score": score,
        "bid_count": bid_count,
        "is_colombia_eligible": is_colombia_eligible(job),
        "is_bilingual": is_bilingual_context(job),
        "has_english": has_english_context(job),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Busca proyectos freelance de desarrollo web.")
    parser.add_argument("--hours", type=int, choices=[SEARCH_WINDOW_HOURS], default=SEARCH_WINDOW_HOURS, help="Ventana fija de 24 horas")
    parser.add_argument(
        "--no-refresh-catalog",
        action="store_true",
        help="No buscar nuevas plataformas al iniciar",
    )
    args = parser.parse_args()

    if not args.no_refresh_catalog:
        refresh_catalog()

    connectors = build_connectors(FREELANCE_CONNECTOR_TYPES)
    projects = []
    for connector in connectors:
        found = connector.fetch_jobs(hours=SEARCH_WINDOW_HOURS)
        relevant = [job for job in found if is_relevant_project(job)]
        eligible = [job for job in relevant if is_freelance_open_eligible(job)]
        discarded = len(relevant) - len(eligible)
        print(
            f"[{connector.name}] {len(eligible)} proyectos web remotos elegibles para Colombia de {len(found)} encontrados"
            f" ({discarded} descartados por ubicación/modalidad)"
        )
        projects.extend(eligible)

    print(
        f"Total final freelance: {len(projects)} proyectos elegibles desde {len({project.source for project in projects})} fuentes"
        f" (ventana fija: {SEARCH_WINDOW_HOURS}h)"
    )

    scored_projects = []
    for project in projects:
        item = {
            "title": project.title, "source": project.source.title(), "tags": project.tags,
            "salary": project.salary, "posted_at": project.posted_at.strftime("%Y-%m-%d %H:%M"),
            "apply_url": project.apply_url, "access": SOURCE_ACCESS.get(project.source, "Revisar condiciones"),
        }
        item.update(project_priority(project))
        scored_projects.append(item)

    reports_dir = os.path.join(os.path.dirname(__file__), "reports")
    report_path = generate_freelance_report(scored_projects, output_dir=reports_dir)
    print(f"Reporte freelance generado en: {report_path}")
    open_report(report_path)


if __name__ == "__main__":
    main()