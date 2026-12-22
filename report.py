"""Generates a standalone HTML report of scored jobs, verifying links before including them."""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import quote

import httpx
from jinja2 import Environment, FileSystemLoader

from connectors.jobicy import resolve_jobicy_url
from db import application_key, completed_application_count, completed_application_keys
from platform_directory import report_platforms

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "company_history.db")

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# Algunos sitios (p.ej. Jobicy) bloquean requests no-navegador con 403/429 por proteccion
# anti-bot. Tratamos esos codigos como "no verificable" en vez de "muerto".
_INCONCLUSIVE_STATUS_CODES = {401, 403, 429}
_GETONBRD_CLOSED_MARKERS = (
    "closed job",
    "no longer accepting applications",
    "empleo cerrado",
    "ya no acepta postulaciones",
)
# Paginas de challenge anti-bot (Cloudflare et al.). NO son "link muerto": la oferta sigue
# siendo valida, solo abre en una verificacion. Las conservamos para que el proceso avance.
_BOT_CHALLENGE_MARKERS = (
    "just a moment",
    "verifying you are human",
    "verify you are human",
    "checking your browser",
    "no soy un robot",
    "no soy robot",
    "cf-challenge",
    "cf_chl",
    "challenge-platform",
    "attention required",
    "enable javascript and cookies to continue",
)
# Fuentes que protegen TODO el sitio con Cloudflare (challenge continuo): el autofill con
# Playwright NO puede pasar su captcha. Para esas, el boton "Autorrellenar" abre la oferta en
# el navegador NORMAL del usuario (que si pasa el captcha) en vez de lanzar Playwright.
_ANTIBOT_DOMAINS = (
    "jobicy.com",
    "himalayas.app",
    "workana.com",
    "linkedin.com",
    "torre.ai",
    "github.com",
    # We Work Remotely usa Cloudflare Turnstile (entra en bucle infinito en Playwright)
    # y exige iniciar sesion para ver el detalle completo de la oferta.
    "weworkremotely.com",
    # Bolsas USA/globales con Cloudflare o login obligatorio (abrir en navegador normal)
    "ziprecruiter.com",
    "jobright.ai",
    "haystackapp.io",
    "wellfound.com",
    "indeed.com",
    "glassdoor.com",
    "hiring.cafe",
    "builtin.com",
    "dice.com",
    # Plataformas freelance con Cloudflare challenge continuo: Playwright se queda
    # en about:blank dentro del bucle de autofill y deja el proceso colgado (y el
    # perfil bloqueado). Se abren en el navegador normal del usuario, que sí pasa.
    "freelancer.com",
    "freelancermap.com",
    "peopleperhour.com",
    "truelancer.com",
)


def verify_link(url: str, timeout: float = 5.0, client: httpx.Client | None = None) -> bool:
    try:
        if client is not None:
            response = client.get(url, timeout=timeout)
        else:
            response = httpx.get(
                url,
                timeout=timeout,
                follow_redirects=True,
                headers={"User-Agent": _USER_AGENT},
            )
        if response.status_code in _INCONCLUSIVE_STATUS_CODES:
            return True
        if 200 <= response.status_code <= 299:
            page_text = response.text.lower()
            if any(marker in page_text for marker in _BOT_CHALLENGE_MARKERS):
                return True
            if "getonbrd.com/" in url.lower():
                return not any(marker in page_text for marker in _GETONBRD_CLOSED_MARKERS)
            return True
        if response.status_code in {503, 520, 521, 526}:
            return True
        return False
    except Exception:
        return False


def generate_report(
    scored_jobs: list,
    output_dir: str = ".",
    note=None,
    verify_links: bool = True,
) -> str:
    autofill_script = os.path.join(BASE_DIR, "fase2_autofill", "autofill.py")
    completed_keys = completed_application_keys(DB_PATH)
    pending_jobs = [
        item for item in scored_jobs
        if application_key(item.get("company", ""), item.get("title", "")) not in completed_keys
    ]

    # verify_links=False es para desarrollo/pruebas de UI: evita HTTP a cada oferta.
    if verify_links:
        limits = httpx.Limits(max_connections=32, max_keepalive_connections=24)
        with httpx.Client(
            timeout=httpx.Timeout(5.0, connect=3.0),
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT},
            limits=limits,
        ) as shared_client:
            with ThreadPoolExecutor(max_workers=24) as executor:
                link_statuses = list(
                    executor.map(
                        lambda u: verify_link(u, timeout=5.0, client=shared_client),
                        (item["apply_url"] for item in pending_jobs),
                    )
                )
    else:
        link_statuses = [True] * len(pending_jobs)

    jobs = []
    for item, link_is_valid in zip(pending_jobs, link_statuses):
        job = dict(item)
        job["apply_url"] = resolve_jobicy_url(job["apply_url"])
        job["application_key"] = application_key(job.get("company", ""), job.get("title", ""))
        job.setdefault("cv_track", "ecommerce" if job.get("channel") == "Marketing" else "fullstack")
        job.setdefault(
            "cv_track_label",
            "🛒 CV E-Com & IA" if job["cv_track"] == "ecommerce" else ("⚡ CV Híbrido" if job["cv_track"] == "hybrid" else "💻 CV Full-Stack"),
        )
        job.setdefault("career_ops_grade", round(1.0 + (float(job.get("ai_match_score") or 50) / 100.0) * 4.0, 1))
        job.setdefault("knockout_warning", "")
        job.setdefault("attack_priority", float(job.get("ai_match_score") or 0))
        job.setdefault("is_focus_target", (float(job.get("ai_match_score") or 0) >= 50) and not job.get("knockout_warning"))
        posted_at = job.get("posted_at")
        if isinstance(posted_at, datetime):
            job["posted_at"] = posted_at.strftime("%Y-%m-%d %H:%M")
        if verify_links and not link_is_valid:
            continue
        escaped_url = job["apply_url"].replace('"', '\\"')
        job["autofill_command"] = f'python "{autofill_script}" "{escaped_url}"'
        job["autofill_url"] = f"/autofill?url={quote(job['apply_url'], safe='')}&pack_key={job['application_key']}"
        apply_url_lower = job["apply_url"].lower()
        job["opens_in_browser"] = any(domain in apply_url_lower for domain in _ANTIBOT_DOMAINS)
        jobs.append(job)

    # Respetar el orden de run_daily (clave 'order'); si no viene, ordenar por score.
    if any("order" in item for item in pending_jobs):
        jobs.sort(key=lambda j: j.get("order", 0))
    else:
        jobs.sort(key=lambda j: j["score"], reverse=True)

    env = Environment(loader=FileSystemLoader(os.path.dirname(__file__)), autoescape=True)
    template = env.get_template("report_template.html")
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    freelance_report_name = f"freelance_{datetime.now().strftime('%Y-%m-%d')}.html"
    employment_platforms, freelance_platforms, staffing_platforms = report_platforms()
    focus_count = sum(1 for j in jobs if j.get("is_focus_target"))
    html = template.render(
        jobs=jobs,
        focus_count=focus_count,
        completed_count=completed_application_count(DB_PATH),
        generated_at=generated_at,
        note=note,
        freelance_report_name=freelance_report_name,
        platforms=employment_platforms + freelance_platforms,
        staffing_platforms=staffing_platforms,
    )

    os.makedirs(output_dir, exist_ok=True)
    filename = f"report_{datetime.now().strftime('%Y-%m-%d')}.html"
    output_path = os.path.join(output_dir, filename)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    return os.path.abspath(output_path)


def open_report(path: str) -> None:
    try:
        import webbrowser

        server_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local_server.py")
        subprocess.Popen(
            [sys.executable, server_script, "--report", os.path.basename(path)],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        webbrowser.open(f"http://127.0.0.1:8765/{os.path.basename(path)}")
    except Exception:
        print(f"No se pudo abrir el navegador. Abre el reporte manualmente en: {os.path.abspath(path)}")
