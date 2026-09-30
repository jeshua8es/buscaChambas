"""Conector para la API pública de Jobicy (jobicy.com/api/v2/remote-jobs)."""
import re
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://jobicy.com/api/v2/remote-jobs"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# Jobicy no publica el destino externo en su API y algunas ofertas quedan atrapadas
# en su compuerta de registro/anuncio. Conservamos destinos originales verificados.
DIRECT_APPLY_URLS = {
    "153844": "https://job-boards.greenhouse.io/able/jobs/8538789002",
}


def resolve_jobicy_url(url: str) -> str:
    match = re.search(r"jobicy\.com/jobs/(\d+)", url)
    return DIRECT_APPLY_URLS.get(match.group(1), url) if match else url


class JobicyConnector(BaseConnector):
    name = "jobicy"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        try:
            response = httpx.get(
                API_URL,
                params={"count": 100},
                headers={"User-Agent": USER_AGENT},
                timeout=15,
                follow_redirects=True,
            )
            response.raise_for_status()
            data = response.json()

            cutoff = self.now_utc() - timedelta(hours=hours)
            jobs: list[Job] = []

            for item in data.get("jobs", []):
                posted_at = self._parse_date(item.get("pubDate"))
                if posted_at is None or posted_at < cutoff:
                    continue

                external_id = str(item.get("id"))
                apply_url = resolve_jobicy_url(item.get("url", ""))
                if not apply_url:
                    continue

                salary_min = item.get("salaryMin")
                salary_max = item.get("salaryMax")
                currency = item.get("salaryCurrency", "")
                salary = f"{salary_min}-{salary_max} {currency}".strip() if salary_min and salary_max else None

                tags = list(item.get("jobIndustry", []) or []) + list(item.get("jobType", []) or [])

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=external_id,
                        title=item.get("jobTitle", ""),
                        company=item.get("companyName", "Desconocido"),
                        location=item.get("jobGeo", "") or "Remoto",
                        tags=tags,
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=item.get("jobDescription", "") or item.get("jobExcerpt", "") or "",
                        salary=salary,
                    )
                )

            return jobs
        except Exception as e:
            print(f"[jobicy] error: {e}")
            return []

    @staticmethod
    def _parse_date(date_str):
        if not date_str:
            return None
        try:
            dt = datetime.fromisoformat(date_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            return None
