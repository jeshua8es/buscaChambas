"""Punto de entrada: ejecuta todos los conectores, aplica el scoring y genera el reporte HTML.

Uso:
    python run_daily.py [--hours 24] [--min-score 30]
"""
import argparse
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from ai_matcher import compute_attack_priority, evaluate_job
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

# Conectores que no aportan vacantes de marketing (evita trabajo redundante en la segunda pasada).
_SKIP_MARKETING_CONNECTORS = {"workana", "github", "aidevboard", "hn_hiring", "europe_tech"}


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


# Conectores de alta conversion directa para Modo Radar Rapido (--fast, ~20-30s).
_FAST_RADAR_CONNECTORS = {
    "ats",
    "linkedin",
    "hn_hiring",
    "europe_tech",
    "remoteok",
    "himalayas",
    "getonbrd",
    "remotive",
    "arbeitnow",
    "workingnomads",
    "jobspresso",
    "jobicy",
}


def _notify_windows_gold_jobs(rows: list[dict]) -> None:
    """Envia alerta discreta de escritorio en Windows si aparecen vacantes Oro (<=3h y >=72%)."""
    gold = [
        r for r in rows
        if r.get("is_focus_target")
        and (r.get("ai_match_score") or 0) >= 72
        and (_hours_since(r.get("posted_at")) or 999) <= 3.0
    ]
    if not gold:
        return
    try:
        import subprocess
        top = gold[0]
        title = f"buscaChambas: {len(gold)} vacante(s) ORO recién publicadas"
        msg = f"{top.get('company')} — {top.get('title')} ({top.get('ai_match_score')}%)".replace("'", "")[:180]
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$n=New-Object System.Windows.Forms.NotifyIcon;"
            "$n.Icon=[System.Drawing.SystemIcons]::Information;"
            "$n.Visible=$true;"
            f"$n.ShowBalloonTip(7000,'{title}','{msg}',[System.Windows.Forms.ToolTipIcon]::Info);"
            "Start-Sleep -Seconds 2;$n.Dispose()"
        )
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass


def _order_by_recency(rows: list[dict]) -> list[dict]:
    """Orden maestro 'Fit x Velocidad + Postulacion Directa'.

    Prioriza primero las vacantes 'Para Atacar Hoy' (is_focus_target=True) ordenadas por
    `attack_priority = AI Match + Bono Frescura + Bono Directo`, de modo que una oferta
    real >=75% publicada hace 1-3h en ATS/LinkedIn SIEMPRE quede #1 por encima de gigs de
    bajo fit o ruido de Freelancer.com.
    """
    for row in rows:
        horas = _hours_since(row.get("posted_at"))
        prio, is_focus = compute_attack_priority(
            ai_match_score=float(row.get("ai_match_score") or 0.0),
            hours_ago=horas,
            source=str(row.get("source") or ""),
            knockout_warning=str(row.get("knockout_warning") or ""),
            channel=str(row.get("channel") or ""),
            is_colombia_eligible=bool(row.get("is_colombia_eligible", True)),
        )
        row["attack_priority"] = prio
        row["is_focus_target"] = is_focus

    def _sort_key(row: dict) -> tuple[int, float, float]:
        horas = _hours_since(row.get("posted_at"))
        horas_val = max(0.0, horas) if horas is not None else 9999.0
        return (
            0 if row.get("is_focus_target") else 1,
            -float(row.get("attack_priority") or 0.0),
            horas_val,
        )

    ordered = sorted(rows, key=_sort_key)

    # Evitar spam de una sola empresa (p.ej. 20 vacantes idénticas por ciudad):
    # máximo 3 filas por empresa dentro de 'Para Atacar Hoy'.
    company_focus_counts: dict[str, int] = {}
    for row in ordered:
        if row.get("is_focus_target"):
            comp = str(row.get("company") or "").strip().lower()
            if comp and comp not in {"freelancer.com", "workana", "peopleperhour", "truelancer"}:
                cnt = company_focus_counts.get(comp, 0)
                if cnt >= 3:
                    row["is_focus_target"] = False
                else:
                    company_focus_counts[comp] = cnt + 1
    return ordered


def fetch_all_jobs(hours: int, fast_only: bool = False) -> list:
    jobs = []
    selected_connectors = (
        [c for c in CONNECTORS if c.name.lower() in _FAST_RADAR_CONNECTORS]
        if fast_only
        else CONNECTORS
    )

    def _run(connector):
        found = connector.fetch_jobs(hours=hours)
        print(f"[{connector.name}] {len(found)} ofertas encontradas en las últimas {hours}h", flush=True)
        return found

    with ThreadPoolExecutor(max_workers=10) as executor:
        for found in executor.map(_run, selected_connectors):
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
    emp_connectors = [c for c in CONNECTORS if c.name not in _SKIP_MARKETING_CONNECTORS]
    free_connectors = [c for c in FREELANCE_CONNECTORS if c.name not in _SKIP_MARKETING_CONNECTORS]

    def _run_emp(connector):
        found = connector.fetch_jobs(hours=hours)
        return [
            job for job in found
            if is_marketing_niche(job)
            and not is_relevant_role(job)  # evita duplicar vacantes web dev ya vistas
            and is_remote_job(job)
            and is_latam_eligible(job)
        ]

    def _run_free(connector):
        found = connector.fetch_jobs(hours=hours)
        return [
            job for job in found
            if is_marketing_niche(job)
            and not is_relevant_project(job)  # evita duplicar proyectos web dev ya vistos
            and is_freelance_open_eligible(job)
        ]

    marketing_employment: list = []
    marketing_freelance: list = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        for batch in executor.map(_run_emp, emp_connectors):
            marketing_employment.extend(batch)
        for batch in executor.map(_run_free, free_connectors):
            marketing_freelance.extend(batch)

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
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Modo Radar Rapido: consulta solo fuentes directas de alta conversion (ATS, LinkedIn, RemoteOK, WWR, Himalayas, GetOnBoard).",
    )
    args = parser.parse_args()

    if not args.no_refresh_catalog and not args.fast:
        refresh_catalog()

    history_db = CompanyHistoryDB(db_path=DB_PATH)
    curated = load_curated_companies(path=CURATED_PATH)

    used_hours = args.hours
    all_jobs = fetch_all_jobs(used_hours, fast_only=args.fast)
    relevant_jobs = [
        job for job in all_jobs
        if is_relevant_role(job) and is_remote_job(job) and is_latam_eligible(job)
        and classify_job_type(job) == "empleo"
    ]
    contract_jobs = [
        job for job in all_jobs
        if is_relevant_role(job) and is_remote_job(job) and is_latam_eligible(job)
        and classify_job_type(job) == "freelance"
    ]

    print(f"{len(relevant_jobs)} vacantes de empleo + {len(contract_jobs)} contratos freelance relevantes, aptas para Colombia y 100% remotas de {len(all_jobs)} totales (ventana fija: {used_hours}h)")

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
                "ai_match_score": result["ai_match_score"],
                "ai_match_tier": result["ai_match_tier"],
                "ai_match_badge": result["ai_match_badge"],
                "ai_match_reasons": result["ai_match_reasons"],
                "is_us_market": result["is_us_market"],
                "is_bilingual": result["is_bilingual"],
                "is_latam_eligible": result["is_latam_eligible"],
                "is_ecommerce_niche": is_ecommerce_niche(job),
                "cv_track": result.get("cv_track", "fullstack"),
                "cv_track_label": result.get("cv_track_label", "💻 CV Full-Stack"),
                "career_ops_grade": result.get("career_ops_grade", 3.5),
                "career_ops_verdict": result.get("career_ops_verdict", ""),
                "knockout_warning": result.get("knockout_warning", ""),
                "description": (job.description or "")[:4000],
                "location": job.location or "",
                "salary": job.salary or "",
                "tags": list(job.tags or [])[:12],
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

    if args.fast:
        freelance_projects, freelance_hours = [], args.hours
        marketing_employment, marketing_freelance = [], []
        print("[radar rapido] omitiendo barrido lento de Freelancer/Marketing para refresco veloz.")
    else:
        freelance_projects, freelance_hours = fetch_freelance_projects(args.hours)
        # Integrar contratos y roles freelance recogidos desde GitHub/Remotive/etc.
        for c_job in contract_jobs:
            if is_freelance_open_eligible(c_job):
                freelance_projects.append(c_job)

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
                "ai_match_score": job.get("ai_match_score", 0),
                "ai_match_tier": job.get("ai_match_tier", "explore"),
                "ai_match_badge": job.get("ai_match_badge", ""),
                "ai_match_reasons": job.get("ai_match_reasons", ""),
                "is_us_market": job.get("is_us_market", False),
                "is_colombia_eligible": job["is_latam_eligible"],
                "is_bilingual": job["is_bilingual"],
                "language_label": "Inglés + Español" if job["is_bilingual"] else "No explícito",
                "filter_label": row_filter_label,
                "posted_at": job["posted_at"],
                "apply_url": job["apply_url"],
                "cv_track": job.get("cv_track", "fullstack"),
                "cv_track_label": job.get("cv_track_label", "💻 CV Full-Stack"),
                "career_ops_grade": job.get("career_ops_grade", 3.5),
                "career_ops_verdict": job.get("career_ops_verdict", ""),
                "knockout_warning": job.get("knockout_warning", ""),
                "description": job.get("description", ""),
                "location": job.get("location", ""),
                "salary": job.get("salary", ""),
                "tags": job.get("tags", []),
            }
        )

    for project in freelance_projects:
        priority = project_priority(project)
        ai_eval = evaluate_job(
            project,
            curated_weight=curated.get(project.company.strip().lower(), 0.0),
            is_latam=priority["is_colombia_eligible"],
            is_bilingual_flag=priority["is_bilingual"] or priority["has_english"],
        )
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
                "ai_match_score": ai_eval["ai_match_score"],
                "ai_match_tier": ai_eval["ai_match_tier"],
                "ai_match_badge": ai_eval["ai_match_badge"],
                "ai_match_reasons": ai_eval["ai_match_reasons"],
                "is_us_market": ai_eval["is_us_market"],
                "is_colombia_eligible": priority["is_colombia_eligible"],
                "is_bilingual": priority["is_bilingual"],
                "language_label": "Inglés" if priority["has_english"] else "No detectado",
                "filter_label": row_filter_label,
                "posted_at": project.posted_at,
                "apply_url": project.apply_url,
                "access": SOURCE_ACCESS.get(project.source, "Revisar condiciones"),
                "cv_track": ai_eval.get("cv_track", "fullstack"),
                "cv_track_label": ai_eval.get("cv_track_label", "💻 CV Full-Stack"),
                "career_ops_grade": ai_eval.get("career_ops_grade", 3.5),
                "career_ops_verdict": ai_eval.get("career_ops_verdict", ""),
                "knockout_warning": ai_eval.get("knockout_warning", ""),
                "description": (project.description or "")[:4000],
                "location": project.location or "",
                "salary": project.salary or "",
                "tags": list(project.tags or [])[:12],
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
                "ai_match_score": result["ai_match_score"],
                "ai_match_tier": result["ai_match_tier"],
                "ai_match_badge": result["ai_match_badge"],
                "ai_match_reasons": result["ai_match_reasons"],
                "is_us_market": result["is_us_market"],
                "is_colombia_eligible": result["is_latam_eligible"],
                "is_bilingual": result["is_bilingual"],
                "language_label": "Inglés + Español" if result["is_bilingual"] else "No explícito",
                "filter_label": f"Marketing digital — ventana amplia ({MARKETING_WINDOW_HOURS} h)",
                "posted_at": job.posted_at,
                "apply_url": job.apply_url,
                "cv_track": result.get("cv_track", "ecommerce"),
                "cv_track_label": result.get("cv_track_label", "🛒 CV E-Com & IA"),
                "career_ops_grade": result.get("career_ops_grade", 3.5),
                "career_ops_verdict": result.get("career_ops_verdict", ""),
                "knockout_warning": result.get("knockout_warning", ""),
                "description": (job.description or "")[:4000],
                "location": job.location or "",
                "salary": job.salary or "",
                "tags": list(job.tags or [])[:12],
            }
        )

    for project in marketing_freelance:
        priority = project_priority(project)
        ai_eval = evaluate_job(
            project,
            curated_weight=curated.get(project.company.strip().lower(), 0.0),
            is_latam=priority["is_colombia_eligible"],
            is_bilingual_flag=priority["is_bilingual"] or priority["has_english"],
        )
        unified_rows.append(
            {
                "priority": "cyan",
                "priority_label": "Marketing (freelance)",
                "channel": "Marketing",
                "company": project.company,
                "source": project.source.title(),
                "title": project.title,
                "score": priority["priority_score"],
                "ai_match_score": ai_eval["ai_match_score"],
                "ai_match_tier": ai_eval["ai_match_tier"],
                "ai_match_badge": ai_eval["ai_match_badge"],
                "ai_match_reasons": ai_eval["ai_match_reasons"],
                "is_us_market": ai_eval["is_us_market"],
                "is_colombia_eligible": priority["is_colombia_eligible"],
                "is_bilingual": priority["is_bilingual"],
                "language_label": "Inglés" if priority["has_english"] else "No detectado",
                "filter_label": f"Marketing digital — ventana amplia ({MARKETING_WINDOW_HOURS} h)",
                "posted_at": project.posted_at,
                "apply_url": project.apply_url,
                "access": SOURCE_ACCESS.get(project.source, "Revisar condiciones"),
                "cv_track": ai_eval.get("cv_track", "fullstack"),
                "cv_track_label": ai_eval.get("cv_track_label", "💻 CV Full-Stack"),
                "career_ops_grade": ai_eval.get("career_ops_grade", 3.5),
                "career_ops_verdict": ai_eval.get("career_ops_verdict", ""),
                "knockout_warning": ai_eval.get("knockout_warning", ""),
                "description": (project.description or "")[:4000],
                "location": project.location or "",
                "salary": project.salary or "",
                "tags": list(project.tags or [])[:12],
            }
        )

    # Sugerencias personalizadas de Torre.ai: URLs que el usuario pega en
    # torre_sugerencias.txt y se resuelven desde la pagina publica (sin login).
    torre_rows = load_suggestions()
    if torre_rows:
        for t_row in torre_rows:
            t_row.setdefault("ai_match_score", 75)
            t_row.setdefault("ai_match_tier", "top")
            t_row.setdefault("ai_match_badge", "🔥 75% Top Match")
            t_row.setdefault("ai_match_reasons", "Sugerencia personalizada Torre.ai")
            t_row.setdefault("is_us_market", True)
        unified_rows.extend(torre_rows)
        print(f"{len(torre_rows)} sugerencias personalizadas de Torre.ai importadas")

    # Marca de frescura: barra violeta (<= FRESH_HOURS) y popup "publicada hace X h".
    for row in unified_rows:
        _apply_freshness(row)

    # Orden pensado para el objetivo del software: postular RAPIDO. Las primeras filas
    # son las publicadas hace MENOS horas (mas recientes) para atacarlas primero:
    # 1) Primero lo mas fresco (violeta: <= FRESH_HOURS), de mas nueva a mas antigua.
    # 2) Luego el resto, tambien de mas nueva a mas antigua.
    # 3) A igual antiguedad, gana el score mas alto.
    unified_rows = _order_by_recency(unified_rows)
    # Fijamos el orden para que report.py NO lo pise con un sort por score.
    for index, row in enumerate(unified_rows):
        row["order"] = index

    very_fresh_count = sum(1 for row in unified_rows if row.get("is_very_fresh"))
    marketing_count = sum(1 for row in unified_rows if row.get("channel") == "Marketing")
    top_ai_count = sum(1 for row in unified_rows if (row.get("ai_match_score") or 0) >= 72)
    us_market_count = sum(1 for row in unified_rows if row.get("is_us_market"))
    fresh_sources = _source_coverage(unified_rows, only_fresh=True)
    all_sources = _source_coverage(unified_rows)
    merged_note = (
        f"Ventana fija de 24 horas. Empleo remoto apto para Colombia/LatAm: {len(final_jobs)} resultados. "
        f"Freelance remoto apto para Colombia: {len(freelance_projects)} resultados. "
        f"Marketing digital/e-commerce (ventana amplia {MARKETING_WINDOW_HOURS} h): {marketing_count} resultados. "
        f"Mercado USA/Global detectado: {us_market_count} · Top Match IA (>=72%): {top_ai_count}. "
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
    _notify_windows_gold_jobs(unified_rows)

    if not args.no_open:
        open_report(report_path)


if __name__ == "__main__":
    main()
