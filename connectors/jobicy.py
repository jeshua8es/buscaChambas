"""Conector geo-filtrado para la API pública de Jobicy (jobicy.com/api/v2/remote-jobs).

Consulta específicamente `geo=colombia`, `geo=latam` y `geo=anywhere` para obtener
exclusivamente ofertas 100% elegibles desde Colombia/LATAM sin ruido US/EU-only.
"""
import re
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://jobicy.com/api/v2/remote-jobs"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
GEO_SLUGS = ("colombia", "latam", "anywhere")

DIRECT_APPLY_URLS = {
    "153844": "https://job-boards.greenhouse.io/able/jobs/8538789002",
}


def resolve_jobicy_url(url: str) -> str:
    match = re.search(r"jobicy\.com/jobs/(\d+)", url)
    return DIRECT_APPLY_URLS.get(match.group(1), url) if match else url


class JobicyConnector(BaseConnector):
    name = "jobicy"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        effective_hours = max(hours, 72)
        cutoff = self.now_utc() - timedelta(hours=effective_hours)
        jobs: list[Job] = []
        seen_ids: set[str] = set()

        try:
            with httpx.Client(
                headers={"User-Agent": USER_AGENT},
                timeout=15,
                follow_redirects=True,
            ) as client:
                for geo in GEO_SLUGS:
                    try:
                        response = client.get(API_URL, params={"count": 50, "geo": geo})
                        if response.status_code != 200:
                            continue
                        data = response.json()
                    except Exception:
                        continue

                    for item in data.get("jobs", []):
                        external_id = str(item.get("id") or "")
                        if not external_id or external_id in seen_ids:
                            continue
                        posted_at = self._parse_date(item.get("pubDate"))
                        if posted_at is None or posted_at < cutoff:
                            continue

                        apply_url = resolve_jobicy_url(item.get("url", ""))
                        if not apply_url:
                            continue

                        seen_ids.add(external_id)
                        salary_min = item.get("salaryMin")
                        salary_max = item.get("salaryMax")
                        currency = item.get("salaryCurrency", "")
                        salary = (
                            f"{salary_min}-{salary_max} {currency}".strip()
                            if salary_min and salary_max
                            else None
                        )

                        raw_geo = (item.get("jobGeo") or "").strip()
                        fallback_loc = "Colombia" if geo == "colombia" else ("Latin America" if geo == "latam" else "Worldwide")
                        location = raw_geo if raw_geo and raw_geo.lower() != "anywhere" else fallback_loc
                        if geo == "anywhere" and "worldwide" not in location.lower() and "anywhere" not in location.lower():
                            location = f"{location} / Worldwide"

                        tags = list(item.get("jobIndustry", []) or []) + list(item.get("jobType", []) or [])
                        jobs.append(
                            Job(
                                source=self.name,
                                external_id=external_id,
                                title=item.get("jobTitle", ""),
                                company=item.get("companyName", "Desconocido"),
                                location=location,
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
            return jobs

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
