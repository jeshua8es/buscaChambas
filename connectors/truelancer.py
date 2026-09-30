"""Conector de proyectos freelance públicos de Truelancer.com vía su API pública JSON."""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://api.truelancer.com/api/v1/projects"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
MAX_PAGES = 4


class TruelancerConnector(BaseConnector):
    """Obtiene proyectos públicos vía el endpoint JSON que alimenta la web, sin iniciar sesión."""

    name = "truelancer"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        cutoff = self.now_utc() - timedelta(hours=hours)
        jobs: list[Job] = []
        try:
            for page in range(1, MAX_PAGES + 1):
                response = httpx.get(
                    API_URL,
                    params={"page": page},
                    headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                    timeout=15,
                )
                response.raise_for_status()
                projects = response.json().get("projects", {}).get("data", [])
                if not projects:
                    break

                for project in projects:
                    posted_at = self._parse_date(project.get("created_at"))
                    if posted_at is None or posted_at < cutoff:
                        continue

                    skills = project.get("skills") or []
                    tags = [skill.get("tagName") or skill.get("name") for skill in skills if skill.get("tagName") or skill.get("name")]
                    budget = project.get("budget")
                    currency = project.get("currency") or "USD"
                    salary = self._format_budget(project.get("jobTypeName"), budget, currency)
                    proposals = project.get("total_proposals") or 0
                    description = f"{project.get('description') or ''}\nPropuestas actuales: {proposals}."

                    jobs.append(
                        Job(
                            source=self.name,
                            external_id=str(project.get("id")),
                            title=project.get("title") or "Proyecto sin título",
                            company="Cliente Truelancer",
                            location="Remoto / global",
                            tags=tags,
                            posted_at=posted_at,
                            apply_url=project.get("link") or "",
                            description=description,
                            salary=salary,
                            job_type="freelance",
                        )
                    )
            return jobs
        except Exception as error:
            print(f"[truelancer] error: {error}")
            return jobs

    @staticmethod
    def _format_budget(job_type_name: str | None, budget, currency: str) -> str | None:
        if not budget:
            return None
        period = "/hora" if job_type_name == "Hourly" else " fijo"
        return f"{currency} {budget:g}{period}"

    @staticmethod
    def _parse_date(value: str | None):
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
