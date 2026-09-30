"""Punto de entrada: ejecuta todos los conectores, aplica el scoring y genera el reporte HTML.

Uso:
    python run_daily.py [--hours 24] [--min-score 30]
"""
import argparse
import os
import re
from datetime import datetime, timezone

from connectors import (
    EMPLOYMENT_CONNECTOR_TYPES,
    FREELANCE_CONNECTOR_TYPES,
    build_connectors,
)
from db import CompanyHistoryDB
from platform_discovery import refresh_catalog
from report import generate_report, open_report
from run_freelance import (
    SEARCH_WINDOW_HOURS,
    SOURCE_ACCESS,
    is_freelance_open_eligible,
    is_relevant_project,
    project_priority,
)
from scoring import (
    classify_job_type,
    is_ecommerce_niche,
    is_latam_eligible,
    is_marketing_niche,
    is_relevant_role,
    is_remote_job,
    load_curated_companies,
    score_job,
)
from torre_suggestions import load_suggestions

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "company_history.db")
CURATED_PATH = os.path.join(BASE_DIR, "curated_companies.yaml")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")

CONNECTORS = build_connectors(EMPLOYMENT_CONNECTOR_TYPES)
FREELANCE_CONNECTORS = build_connectors(FREELANCE_CONNECTOR_TYPES)

DEFAULT_MIN_SCORE = 15.0
FALLBACK_TOP_N = 15  # si nada supera el score mínimo, mostrar igual las mejores disponibles

# Umbral de "muy fresca": una oferta publicada hace <= FRESH_HOURS se marca en violeta
# (prioridad máxima para postular primero). Configurable por env var MINILOAN_FRESH_HOURS.
FRESH_HOURS = float(os.environ.get("MINILOAN_FRESH_HOURS", "8"))

# Ventana AMPLIA para el canal Marketing: en toda la web hay muchas más vacantes de
# marketing de las que se publican en 24h exactas. Configurable por env var.
MARKETING_WINDOW_HOURS = int(os.environ.get("MINILOAN_MARKETING_WINDOW_HOURS", "72"))

# Workana usa Playwright (Chrome headless) y su listado es de "it-programming": no aporta
# marketing, y re-lanzarlo en la segunda pasada solo añade latencia. Se omite ahí.
_SKIP_MARKETING_CONNECTORS = {"workana"}


def _hours_since(posted_at) -> float | None:
    """Horas transcurridas desde la publicación (UTC-aware), o None si no es parseable."""
    if not isinstance(posted_at, datetime):
        return None
    momento = posted_at if posted_at.tzinfo else posted_at.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - momento).total_seconds() / 3600.0


def _apply_freshness(row: dict) -> None:
    """Marca la fila como recién publicada (<= FRESH_HOURS) o fresca (resto de la ventana).

    IMPORTANTE: la frescura NO debe borrar el color del canal. El fondo de la fila
    mantiene el semaforo por canal (amarillo=empleo, verde=freelance); lo recien publicado
    se muestra como MARCA adicional (borde lateral violeta + badge), no como fondo.
    """
    horas = _hours_since(row.get("posted_at"))
    if horas is None:
        row["freshness_label"] = ""
        row["is_very_fresh"] = False
        return
    horas = max(0.0, horas)
    if horas <= FRESH_HOURS:
        row["is_very_fresh"] = True
        # Conservamos row["priority"] (canal). Solo marcamos la frescura.
        row["freshness_label"] = f"🔥 Recién publicada: hace {horas:.1f} h"
    else:
        row["is_very_fresh"] = False
        row["freshness_label"] = f"Publicada hace {horas:.1f} h"


CACHE_PATH = os.path.join(REPORTS_DIR, "_cache_rows.json")


def _save_rows_cache(rows: list[dict], note: str | None) -> None:
    """Guarda las filas unificadas para re-render rapido (dev_render.py)."""
    import json

    serializable = []
    for row in rows:
        item = dict(row)
        posted_at = item.get("posted_at")
        if isinstance(posted_at, datetime):
            item["posted_at"] = posted_at.isoformat()
        serializable.append(item)
    try:
        os.makedirs(REPORTS_DIR, exist_ok=True)
        with open(CACHE_PATH, "w", encoding="utf-8") as handle:
            json.dump({"rows": serializable, "note": note}, handle, ensure_ascii=False)
        print(f"[cache] filas guardadas en {os.path.basename(CACHE_PATH)} (para re-render rapido)")
    except OSError as error:
        print(f"[cache] no se pudo guardar: {error}")


def _source_coverage(rows: list[dict], only_fresh: bool = False) -> list[str]:
    """Lista ordenada de fuentes presentes (opcionalmente restringido a las muy frescas)."""
    if only_fresh:
        rows = [row for row in rows if row.get("is_very_fresh")]
    return sorted({row["source"] for row in rows if row.get("source")})


def _order_by_freshness_and_source_diversity(rows: list[dict]) -> list[dict]:
    """Ordena para postular rapido y con varias fuentes, no monopolio de una.

    - Bloque 1: filas muy frescas (violeta), intercaladas por fuente (round-robin) por score.
    - Bloque 2: el resto, tambien intercalado por fuente (round-robin) por score.
    Asi el top del reporte alterna fuentes y no lo copa el conector que mas trae.
    """
    def _round_robin(group: list[dict]) -> list[dict]:
        buckets: dict[str, list[dict]] = {}
        for row in group:
            buckets.setdefault(row["source"], []).append(row)
        for bucket in buckets.values():
            bucket.sort(key=lambda row: row["score"], reverse=True)
        # Orden de fuentes por su mejor score, para que las fuentes mas fuertes abran cada ronda.
        order = sorted(buckets.keys(), key=lambda src: buckets[src][0]["score"], reverse=True)
        merged: list[dict] = []
        while order:
            next_order = []
            for src in order:
                if buckets[src]:
                    merged.append(buckets[src].pop(0))
                if buckets[src]:
                    next_order.append(src)
            order = next_order
        return merged

    fresh = [row for row in rows if row.get("is_very_fresh")]
    rest = [row for row in rows if not row.get("is_very_fresh")]
    return _round_robin(fresh) + _round_robin(rest)


def fetch_all_jobs(hours: int) -> list:
    jobs = []
    for connector in CONNECTORS:
        found = connector.fetch_jobs(hours=hours)
        print(f"[{connector.name}] {len(found)} ofertas encontradas en las últimas {hours}h")
        jobs.extend(found)
    return _prefer_direct_jobs(jobs)


def _prefer_direct_jobs(jobs: list) -> list:
    """Descarta copias de Jobicy cuando la misma vacante llega desde una fuente directa."""
    selected = []
    positions: dict[tuple[str, str], int] = {}

    for job in jobs:
        key = (
            re.sub(r"[^a-z0-9]+", "", job.company.casefold()),
            re.sub(r"[^a-z0-9]+", "", job.title.casefold()),
        )
        previous_index = positions.get(key)
        if previous_index is None:
            positions[key] = len(selected)
            selected.append(job)
            continue

        previous = selected[previous_index]
        if previous.source == "jobicy" and job.source != "jobicy":
            selected[previous_index] = job
        elif job.source != "jobicy":
            positions[key] = len(selected)
            selected.append(job)

    return selected


def fetch_freelance_projects(hours: int) -> tuple[list, int]:
    projects = []
    for connector in FREELANCE_CONNECTORS:
        found = connector.fetch_jobs(hours=hours)
        relevant = [job for job in found if is_relevant_project(job)]
        eligible = [job for job in relevant if is_freelance_open_eligible(job)]
        discarded = len(relevant) - len(eligible)
        print(
            f"[{connector.name}] {len(eligible)} freelance elegibles para Colombia"
            f" de {len(found)} encontrados ({discarded} descartados)"
        )
        projects.extend(eligible)
    return projects, hours


def fetch_marketing_jobs(hours: int) -> tuple[list, list]:
    """Segunda pasada con VENTANA AMPLIA para el canal Marketing (empleo formal + freelance).

    El canal Marketing usa una ventana más amplia que las 24h de las demás fuentes
    (MINILOAN_MARKETING_WINDOW_HOURS) porque en toda la web hay muchas más vacantes de
    marketing digital de las que se publican en un día exacto. Devuelve dos listas ya
    filtradas y sin duplicar las ofertas de desarrollo web que el pipeline principal
    (ventana 24h) ya recogió: (empleos_formales, proyectos_freelance).
    """
    marketing_employment: list = []
    for connector in CONNECTORS:
        found = connector.fetch_jobs(hours=hours)
        marketing_employment.extend(
            job for job in found
            if is_marketing_niche(job)
            and not is_relevant_role(job)  # evita duplicar vacantes web dev ya vistas
            and is_remote_job(job)
            and is_latam_eligible(job)
        )

    marketing_freelance: list = []
    for connector in FREELANCE_CONNECTORS:
        if connector.name in _SKIP_MARKETING_CONNECTORS:
            continue
        found = connector.fetch_jobs(hours=hours)
        marketing_freelance.extend(
            job for job in found
            if is_marketing_niche(job)
            and not is_relevant_project(job)  # evita duplicar proyectos web dev ya vistos
            and is_freelance_open_eligible(job)
        )

    return _prefer_direct_jobs(marketing_employment), marketing_freelance


def main() -> None:
    parser = argparse.ArgumentParser(description="Busca y rankea ofertas LatAm/Colombia de las últimas N horas.")
    parser.add_argument("--hours", type=int, choices=[SEARCH_WINDOW_HOURS], default=SEARCH_WINDOW_HOURS, help="Ventana fija de 24 horas")
    parser.add_argument("--min-score", type=float, default=DEFAULT_MIN_SCORE, help="Score mínimo para incluir la oferta")
    parser.add_argument(
        "--no-refresh-catalog",
            action="store_true",
            help="No buscar nuevas plataformas al iniciar",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="No abrir el navegador al terminar (usado por el refresco en vivo del servidor)",
    )
    args = parser.parse_args()

    if not args.no_refresh_catalog:
        refresh_catalog()

    history_db = CompanyHistoryDB(db_path=DB_PATH)
    curated = load_curated_companies(path=CURATED_PATH)

    used_hours = args.hours
    all_jobs = fetch_all_jobs(used_hours)
    relevant_jobs = [
        job for job in all_jobs
        if is_relevant_role(job) and is_remote_job(job) and is_latam_eligible(job)
        and classify_job_type(job) == "empleo"
    ]

    print(f"{len(relevant_jobs)} vacantes de empleo relevantes, aptas para Colombia y 100% remotas de {len(all_jobs)} totales (ventana fija: {used_hours}h)")

    scored_jobs = []
    for job in relevant_jobs:
        result = score_job(job, history_db, curated)
        history_db.record_sighting(
            company=job.company,
            source=job.source,
            is_latam_eligible=result["is_latam_eligible"],
            seen_at=job.posted_at,
        )
        scored_jobs.append(
            {
                "company": job.company,
                "source": job.source,
                "title": job.title,
                "apply_url": job.apply_url,
                "posted_at": job.posted_at,
                "score": result["score"],
                "is_bilingual": result["is_bilingual"],
                "is_latam_eligible": result["is_latam_eligible"],
                "is_ecommerce_niche": is_ecommerce_niche(job),
            }
        )

    scored_jobs.sort(key=lambda j: j["score"], reverse=True)
    qualifying_jobs = [j for j in scored_jobs if j["score"] >= args.min_score]

    note = None
    if qualifying_jobs:
        final_jobs = qualifying_jobs
        print(f"{len(final_jobs)} ofertas seleccionadas para el reporte (antes de verificar links)")
    elif scored_jobs:
        final_jobs = scored_jobs[:FALLBACK_TOP_N]
        note = (
            f"Ninguna oferta superó el score mínimo de {args.min_score}, mostrando las {len(final_jobs)} "
            "mejores disponibles igual (revisa el score y la ubicación elegible antes de postular)."
        )
        print(note)
    else:
        final_jobs = []
        note = "No se encontraron ofertas de desarrollo web/fullstack/frontend en la ventana consultada."
        print(note)

    freelance_projects, freelance_hours = fetch_freelance_projects(args.hours)
    print(
        f"{len(freelance_projects)} proyectos freelance elegibles desde"
        f" {len({p.source for p in freelance_projects})} fuentes (ventana final: {freelance_hours}h)"
    )

    marketing_employment, marketing_freelance = fetch_marketing_jobs(MARKETING_WINDOW_HOURS)
    print(
        f"{len(marketing_employment)} empleos de marketing + {len(marketing_freelance)} proyectos"
        f" de marketing desde la ventana amplia de {MARKETING_WINDOW_HOURS}h"
    )

    unified_rows = []
    for job in final_jobs:
        if job.get("is_ecommerce_niche"):
            row_priority = "cyan"
            row_priority_label = "Marketing"
            row_channel = "Marketing"
            row_filter_label = "Marketing (Shopify/WordPress) — 24 h"
        else:
            row_priority = "yellow"
            row_priority_label = "Empleo formal"
            row_channel = "Empleo"
            row_filter_label = "Filtro estricto (Colombia/LatAm)"
        unified_rows.append(
            {
                "priority": row_priority,
                "priority_label": row_priority_label,
                "channel": row_channel,
                "company": job["company"],
                "source": job["source"],
                "title": job["title"],
                "score": job["score"],
                "is_colombia_eligible": job["is_latam_eligible"],
                "is_bilingual": job["is_bilingual"],
                "language_label": "Inglés + Español" if job["is_bilingual"] else "No explícito",
                "filter_label": row_filter_label,
                "posted_at": job["posted_at"],
                "apply_url": job["apply_url"],
            }
        )

    for project in freelance_projects:
        priority = project_priority(project)
        if is_ecommerce_niche(project):
            row_priority = "cyan"
            row_priority_label = "Marketing"
            row_channel = "Marketing"
            row_filter_label = "Marketing (Shopify/WordPress) — 24 h"
        else:
            row_priority = "green"
            row_priority_label = "Freelance"
            row_channel = "Freelance"
            row_filter_label = "Freelance remoto apto para Colombia (24 h)"
        unified_rows.append(
            {
                "priority": row_priority,
                "priority_label": row_priority_label,
                "channel": row_channel,
                "company": project.company,
                "source": project.source.title(),
                "title": project.title,
                "score": priority["priority_score"],
                "is_colombia_eligible": priority["is_colombia_eligible"],
                "is_bilingual": priority["is_bilingual"],
                "language_label": "Inglés" if priority["has_english"] else "No detectado",
                "filter_label": row_filter_label,
                "posted_at": project.posted_at,
                "apply_url": project.apply_url,
                "access": SOURCE_ACCESS.get(project.source, "Revisar condiciones"),
            }
        )

    # Canal Marketing (ventana AMPLIA): empleo formal + freelance de marketing digital.
    # Amplía fuentes y volumen: aparecen vacantes de marketing en toda la web, no solo
    # los proyectos de Freelancer.com que llegaban antes por el keyword "shopify".
    for job in marketing_employment:
        result = score_job(job, history_db, curated)
        unified_rows.append(
            {
                "priority": "cyan",
                "priority_label": "Marketing (empleo formal)",
                "channel": "Marketing",
                "company": job.company,
                "source": job.source,
                "title": job.title,
                "score": result["score"],
                "is_colombia_eligible": result["is_latam_eligible"],
                "is_bilingual": result["is_bilingual"],
                "language_label": "Inglés + Español" if result["is_bilingual"] else "No explícito",
                "filter_label": f"Marketing digital — ventana amplia ({MARKETING_WINDOW_HOURS} h)",
                "posted_at": job.posted_at,
                "apply_url": job.apply_url,
            }
        )

    for project in marketing_freelance:
        priority = project_priority(project)
        unified_rows.append(
            {
                "priority": "cyan",
                "priority_label": "Marketing (freelance)",
                "channel": "Marketing",
                "company": project.company,
                "source": project.source.title(),
                "title": project.title,
                "score": priority["priority_score"],
                "is_colombia_eligible": priority["is_colombia_eligible"],
                "is_bilingual": priority["is_bilingual"],
                "language_label": "Inglés" if priority["has_english"] else "No detectado",
                "filter_label": f"Marketing digital — ventana amplia ({MARKETING_WINDOW_HOURS} h)",
                "posted_at": project.posted_at,
                "apply_url": project.apply_url,
                "access": SOURCE_ACCESS.get(project.source, "Revisar condiciones"),
            }
        )

    # Sugerencias personalizadas de Torre.ai: URLs que el usuario pega en
    # torre_sugerencias.txt y se resuelven desde la pagina publica (sin login).
    torre_rows = load_suggestions()
    if torre_rows:
        unified_rows.extend(torre_rows)
        print(f"{len(torre_rows)} sugerencias personalizadas de Torre.ai importadas")

                    # Marca de frescura: barra violeta (<= FRESH_HOURS) y popup "publicada hace X h".
    for row in unified_rows:
        _apply_freshness(row)

    # Orden pensado para el objetivo del software: postular RAPIDO y con DIVERSIDAD de fuentes.
    # 1) Primero lo mas fresco (violeta: <= FRESH_HOURS).
    # 2) Luego intercalamos por FUENTE (round-robin) para que el top no lo copen una sola fuente
    #    (el ATS trae cientos; sin esto, el reporte queda mono-fuente).
    # 3) Dentro de cada fuente, por score descendente.
    unified_rows = _order_by_freshness_and_source_diversity(unified_rows)
    # Fijamos el orden para que report.py NO lo pise con un sort por score.
    for index, row in enumerate(unified_rows):
        row["order"] = index

    very_fresh_count = sum(1 for row in unified_rows if row.get("is_very_fresh"))
    marketing_count = sum(1 for row in unified_rows if row.get("channel") == "Marketing")
    fresh_sources = _source_coverage(unified_rows, only_fresh=True)
    all_sources = _source_coverage(unified_rows)
    merged_note = (
        f"Ventana fija de 24 horas. Empleo remoto apto para Colombia/LatAm: {len(final_jobs)} resultados. "
        f"Freelance remoto apto para Colombia: {len(freelance_projects)} resultados. "
        f"Marketing digital/e-commerce (ventana amplia {MARKETING_WINDOW_HOURS} h): {marketing_count} resultados. "
        f"Publicadas en las ultimas {FRESH_HOURS:.0f} h (destacadas arriba): {very_fresh_count}, "
        f"desde {len(fresh_sources)} fuentes ({', '.join(fresh_sources) if fresh_sources else 'ninguna'}). "
        f"Total de fuentes con resultados: {len(all_sources)}."
        )
    if note:
        merged_note = f"{merged_note} {note}"

    history_db.close()

    report_path = generate_report(unified_rows, output_dir=REPORTS_DIR, note=merged_note)
    print(f"Reporte generado en: {report_path}")

    # Cache de filas crudas: permite re-renderizar el reporte en SEGUNDOS (sin re-consultar
    # fuentes) mientras se iteran cambios de UI. Ver dev_render.py.
    _save_rows_cache(unified_rows, merged_note)

    if not args.no_open:
        open_report(report_path)


if __name__ == "__main__":
    main()
