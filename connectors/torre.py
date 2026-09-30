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


class TorreConnector(BaseConnector):
    """Lee oportunidades remotas abiertas desde la API pública de búsqueda de Torre."""

    name = "torre"
    window_days = TORRE_WINDOW_DAYS

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        # Torre usa su propia ventana amplia, ignorando las 24h de las demás fuentes.
        effective_hours = max(hours, self.window_days * 24)
        cutoff = self.now_utc() - timedelta(hours=effective_hours)
        jobs: list[Job] = []
        seen_ids: set[str] = set()

        query_filters = [REMOTE_FILTER]
        query_filters += [
            {"and": [{"remote": {"term": True}}, {"skills": {"terms": [skill]}}]}
            for skill in SKILL_QUERIES
        ]

        try:
            for body in query_filters:
                for page in range(MAX_PAGES):
                    response = httpx.post(
                        SEARCH_URL,
                        params={"size": PAGE_SIZE, "offset": page * PAGE_SIZE},
                        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
                        json=body,
                        timeout=15,
                    )
                    response.raise_for_status()
                    results = response.json().get("results", [])
                    if not results:
                        break

                    for item in results:
                        self._append_job(item, cutoff, seen_ids, jobs)

                    # El offset suele ignorarse (devuelve el mismo lote); cortamos si no hay avance.
                    if len(results) < PAGE_SIZE:
                        break

            return jobs
        except Exception as error:
            print(f"[torre] error: {error}")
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
