"""Conector para la API pública de búsqueda de Torre.ai (search.torre.co).

Torre es una red profesional con fuerte presencia en LatAm. Su endpoint público
`POST /opportunities/_search/` no requiere autenticación.

IMPORTANTE - comportamiento observado de la API anónima:
- Devuelve un pool de resultados ordenado por relevancia, NO por fecha.
- El parámetro `offset` se ignora (siempre regresa el mismo primer lote), así que
  no es posible paginar hacia resultados más nuevos sin sesión/API key.
- Por eso este conector usa una VENTANA PROPIA AMPLIA (por defecto 30 días) en vez
  de las 24h de las demás fuentes: así aparecen las oportunidades LatAm realmente
  publicadas, aunque el usuario deba postular manualmente.
- Para enriquecer el pool se consulta varias veces con distintos filtros de skill;
  como la relevancia depende del filtro, cada consulta devuelve items diferentes.

No se inicia sesión, no se envían postulaciones y solo se lee el listado público.
"""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

SEARCH_URL = "https://search.torre.co/opportunities/_search/"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
PAGE_SIZE = 20  # Torre rechaza size>20 en su API de búsqueda pública
MAX_PAGES = 1  # el offset se ignora (siempre el mismo lote); pedir más páginas solo repite datos
PUBLIC_JOB_URL = "https://torre.ai/jobs/{job_id}"
REMOTE_FILTER = {"and": [{"remote": {"term": True}}]}
CLOSED_STATUSES = {"closed", "expired", "inactive", "archived", "filled"}

# Consultas por skill para enriquecer el pool fijo de Torre con oportunidades tech
# (el endpoint anónimo ordena por relevancia, así que variar el filtro trae otros items).
SKILL_QUERIES = (
    "javascript", "python", "react", "node.js", "php", "django",
    "typescript", "vue", "angular", "wordpress", "laravel", "java",
    # marketing digital (canal Marketing ampliado)
    "marketing", "seo", "content marketing", "social media",
    "digital marketing", "email marketing", "ppc", "google ads",
)

# Ventana propia y amplia SOLO para Torre (no afecta a las demás fuentes de 24h).
TORRE_WINDOW_DAYS = 30


"""Conector para la API de Torre.ai (torre.ai / search.torre.co).

Torre es una red profesional con fuerte presencia en LatAm.
Nota importante:
- El endpoint público anónimo legacy (`search.torre.co/opportunities/_search`) fue cerrado o requiere autenticación por parte de Torre.
- Si se dispone de un token personal (variable de entorno TORRE_AUTH_TOKEN), se consulta directamente la API oficial autenticada (`https://torre.ai/api/opportunities`).
- Además, este conector lee automáticamente oportunidades individuales desde `torre_sugerencias.txt` mediante extracción de JSON-LD público (schema.org/JobPosting).
"""
import os
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job
from torre_suggestions import DEFAULT_FILE, fetch_opportunity, read_urls

SEARCH_URL = "https://search.torre.co/opportunities/_search/"
AUTH_API_URL = "https://torre.ai/api/opportunities"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
PAGE_SIZE = 20
MAX_PAGES = 1
PUBLIC_JOB_URL = "https://torre.ai/jobs/{job_id}"
REMOTE_FILTER = {"and": [{"remote": {"term": True}}]}
CLOSED_STATUSES = {"closed", "expired", "inactive", "archived", "filled"}

SKILL_QUERIES = (
    "javascript", "python", "react", "node.js", "php", "django",
    "typescript", "vue", "angular", "wordpress", "laravel", "java",
    "marketing", "seo", "content marketing", "social media",
    "digital marketing", "email marketing", "ppc", "google ads",
)

TORRE_WINDOW_DAYS = 30


class TorreConnector(BaseConnector):
    """Lee oportunidades remotas abiertas desde Torre.ai (API o sugerencias directas)."""

    name = "torre"
    window_days = TORRE_WINDOW_DAYS

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        effective_hours = max(hours, self.window_days * 24)
        cutoff = self.now_utc() - timedelta(hours=effective_hours)
        jobs: list[Job] = []
        seen_ids: set[str] = set()

        # 1. Intentar consulta vía token autenticado si está configurado
        auth_token = os.environ.get("TORRE_AUTH_TOKEN", "").strip()
        if auth_token:
            try:
                auth_jobs = self._fetch_authenticated(auth_token, cutoff, seen_ids)
                jobs.extend(auth_jobs)
                print(f"[torre] {len(auth_jobs)} ofertas obtenidas con token autenticado.")
            except Exception as auth_err:
                print(f"[torre] error con token autenticado: {auth_err}")
        else:
            # 2. Intentar sondeo anónimolegacy con salvaguarda limpia
            try:
                anon_jobs = self._fetch_anonymous(cutoff, seen_ids)
                jobs.extend(anon_jobs)
            except httpx.HTTPStatusError as http_err:
                if http_err.response.status_code in (400, 401, 403, 404):
                    print(
                        "[torre] Nota: La búsqueda anónima pública de Torre.ai requiere login/token. "
                        "Para agregar ofertas de Torre, pega sus enlaces en torre_sugerencias.txt "
                        "o define la variable TORRE_AUTH_TOKEN."
                    )
                else:
                    print(f"[torre] aviso de conexión: {http_err}")
            except Exception as error:
                print(f"[torre] aviso: {error}")

        # 3. Importar sugerencias desde torre_sugerencias.txt automáticamente
        try:
            suggested_urls = read_urls(DEFAULT_FILE)
            for url in suggested_urls:
                if url in seen_ids:
                    continue
                seen_ids.add(url)
                row = fetch_opportunity(url)
                if not row:
                    continue
                posted_at = row.get("posted_at")
                if isinstance(posted_at, str):
                    posted_at = self._parse_date(posted_at)
                if posted_at and posted_at < cutoff:
                    continue
                jobs.append(
                    Job(
                        source=self.name,
                        external_id=url,
                        title=row.get("title", "Oportunidad Torre"),
                        company=row.get("company", "Empresa en Torre"),
                        location=row.get("location", "Remoto LatAm"),
                        tags=["Torre Sugerencia"],
                        posted_at=posted_at or self.now_utc(),
                        apply_url=row.get("apply_url", url),
                        description=row.get("description", ""),
                        salary=row.get("salary"),
                        remote=True,
                    )
                )
        except Exception as err:
            print(f"[torre] error leyendo sugerencias de archivo: {err}")

        return jobs

    def _fetch_authenticated(self, token: str, cutoff: datetime, seen_ids: set[str]) -> list[Job]:
        headers = {
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        res = httpx.get(AUTH_API_URL, headers=headers, params={"page": 0, "size": 20}, timeout=15)
        res.raise_for_status()
        data = res.json()
        items = data.get("results", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        jobs = []
        for item in items:
            self._append_job(item, cutoff, seen_ids, jobs)
        return jobs

    def _fetch_anonymous(self, cutoff: datetime, seen_ids: set[str]) -> list[Job]:
        jobs = []
        query_filters = [REMOTE_FILTER]
        query_filters += [
            {"and": [{"remote": {"term": True}}, {"skills": {"terms": [skill]}}]}
            for skill in SKILL_QUERIES[:4]
        ]
        for body in query_filters:
            response = httpx.post(
                SEARCH_URL,
                params={"size": PAGE_SIZE, "offset": 0},
                headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
                json=body,
                timeout=12,
            )
            response.raise_for_status()
            results = response.json().get("results", [])
            for item in results:
                self._append_job(item, cutoff, seen_ids, jobs)
            if len(results) < PAGE_SIZE:
                break
        return jobs

    def _append_job(self, item: dict, cutoff: datetime, seen_ids: set[str], jobs: list[Job]) -> None:
        external_id = str(item.get("id") or "")
        if external_id and external_id in seen_ids:
            return
        if external_id:
            seen_ids.add(external_id)

        posted_at = self._parse_date(item.get("created"))
        if posted_at is None or posted_at < cutoff:
            return

        if str(item.get("status") or "").lower() in CLOSED_STATUSES:
            return

        apply_url = self._build_url(item)
        if not apply_url:
            return

        organization = (item.get("organizations") or [{}])[0]
        company = organization.get("name") or "Empresa en Torre"
        locations = [loc for loc in (item.get("locations") or []) if loc]
        place = item.get("place") or {}
        if locations:
            location = ", ".join(locations)
        elif place.get("anywhere") or place.get("remote"):
            # Torre marca "remote anywhere": abierta a talento global, incluida Colombia/LatAm.
            location = "Worldwide / Remoto"
        else:
            location = "Remoto"

        tags = [skill.get("name", "") for skill in (item.get("skills") or []) if skill.get("name")]
        title = item.get("objective") or "Oportunidad sin título"

        jobs.append(
            Job(
                source=self.name,
                external_id=external_id or apply_url,
                title=title,
                company=company,
                location=location,
                tags=tags,
                posted_at=posted_at,
                apply_url=apply_url,
                description=item.get("tagline") or "",
                remote=bool(item.get("remote")),
            )
        )

    @staticmethod
    def _build_url(item: dict) -> str:
        # La URL publica correcta es /jobs/{id} (redirige a /post/{id}-{slug}).
        # El slug solo NO basta: /oportunidad/{slug} devuelve 404.
        job_id = item.get("id")
        if job_id:
            return PUBLIC_JOB_URL.format(job_id=job_id)
        external = item.get("external")
        if isinstance(external, str) and external.startswith("http"):
            return external
        return ""

    @staticmethod
    def _parse_date(value: str | int | float | None):
        if not value:
            return None
        try:
            if isinstance(value, (int, float)):
                return datetime.fromtimestamp(value, tz=timezone.utc)
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except (OSError, TypeError, ValueError):
            return None
