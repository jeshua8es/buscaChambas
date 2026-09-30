"""Conector de proyectos públicos de Freelancer.com orientado a desarrollo web."""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://www.freelancer.com/api/projects/0.1/projects/active/"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"

# Varias consultas por palabras clave: la API publica devuelve hasta ~100 por consulta,
# asi que barrer varios terminos multiplica el volumen y la diversidad de clientes
# sin depender de una sola llamada generica.
SEARCH_QUERIES = (
    "web development",
    "wordpress",
    "react",
    "node",
    "python",
    "php",
    "frontend",
    "backend",
    "full stack",
    "shopify",
    # marketing digital / e-commerce (canal Marketing ampliado)
    "seo",
    "digital marketing",
    "social media",
    "email marketing",
    "content marketing",
    "marketing",
    "google ads",
    "ppc",
    "ecommerce",
)


class FreelancerConnector(BaseConnector):
    """Obtiene proyectos activos públicos sin iniciar sesión ni automatizar propuestas."""

    name = "freelancer"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        cutoff = self.now_utc() - timedelta(hours=hours)
        jobs: list[Job] = []
        seen_ids: set[str] = set()

        for query in SEARCH_QUERIES:
            try:
                for project in self._request_projects(query):
                    project_id = str(project.get("id"))
                    if not project_id or project_id in seen_ids:
                        continue
                    posted_at = datetime.fromtimestamp(project.get("time_submitted"), tz=timezone.utc)
                    if posted_at < cutoff:
                        continue
                    seen_ids.add(project_id)
                    jobs.append(self._to_job(project, posted_at))
            except Exception as error:
                print(f"[freelancer] error en '{query}': {str(error)[:90]}")
        return jobs

    def _request_projects(self, query: str) -> list[dict]:
        response = httpx.get(
            API_URL,
            params={
                "limit": 100,
                "job_details": "true",
                "local_details": "true",
                "query": query,
                "sort_field": "time_submitted",
                "sort_direction": "desc",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=20,
        )
        response.raise_for_status()
        return response.json().get("result", {}).get("projects", [])

    def _to_job(self, project: dict, posted_at: datetime) -> Job:
        tags = [item["name"] for item in project.get("jobs", []) if item.get("name")]
        budget = project.get("budget") or {}
        currency = (project.get("currency") or {}).get("code", "USD")
        budget_text = self._format_budget(project.get("type"), budget, currency)
        bid_count = (project.get("bid_stats") or {}).get("bid_count", 0)
        description = project.get("preview_description") or ""
        description = f"{description}\nPropuestas actuales: {bid_count}."

        return Job(
            source=self.name,
            external_id=str(project.get("id")),
            title=project.get("title", "Proyecto sin título"),
            company="Cliente Freelancer",
            location="Remoto / global",
            tags=tags,
            posted_at=posted_at,
            apply_url=f"https://www.freelancer.com/projects/{project.get('seo_url', '')}",
            description=description,
            salary=budget_text,
            job_type="freelance",
        )

    @staticmethod
    def _format_budget(project_type: str | None, budget: dict, currency: str) -> str | None:
        minimum = budget.get("minimum")
        maximum = budget.get("maximum")
        if minimum is None and maximum is None:
            return None
        period = "/hora" if project_type == "hourly" else " fijo"
        if minimum is None:
            return f"Hasta {currency} {maximum:g}{period}"
        if maximum is None:
            return f"Desde {currency} {minimum:g}{period}"
        return f"{currency} {minimum:g}-{maximum:g}{period}"
