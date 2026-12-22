"""Conector para la API pública de Remote First Jobs (remotefirstjobs.com).

Fuente de alto volumen de empresas remote-first de EE. UU. y globales con salarios USD
y rangos claros, consultable por categoría y paginada en JSON sin login.
"""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://remotefirstjobs.com/api/search-jobs"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
CATEGORIES = ("software-development", "marketing", "data", "product")
MAX_PAGES = 2


class RemoteFirstJobsConnector(BaseConnector):
    """Consulta la API JSON pública de Remote First Jobs (EE. UU. y global remoto)."""

    name = "remotefirstjobs"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        effective_hours = max(hours, 72)
        cutoff = self.now_utc() - timedelta(hours=effective_hours)
        jobs_by_id: dict[str, Job] = {}

        with httpx.Client(timeout=15, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            for category in CATEGORIES:
                for page in range(1, MAX_PAGES + 1):
                    try:
                        response = client.get(
                            API_URL,
                            params={"category": category, "page": page},
                        )
                        if response.status_code != 200:
                            break
                        items = response.json().get("jobs") or []
                        if not items:
                            break

                        older_in_page = 0
                        for item in items:
                            posted_at = self._parse_date(item.get("published_at"))
                            if posted_at is None or posted_at < cutoff:
                                older_in_page += 1
                                continue

                            url = (item.get("url") or "").strip()
                            if not url:
                                continue
                            external_id = str(item.get("id") or url)
                            if external_id in jobs_by_id:
                                continue

                            locations = item.get("locations") or []
                            if isinstance(locations, list):
                                loc_text = ", ".join(str(x).strip() for x in locations if x) or "Worldwide"
                            else:
                                loc_text = str(locations).strip() or "Worldwide"

                            salary_min = item.get("salary_min")
                            salary_max = item.get("salary_max")
                            salary = None
                            if salary_min and salary_max:
                                salary = f"${int(salary_min):,}-${int(salary_max):,} USD"
                            elif salary_min:
                                salary = f"${int(salary_min):,}+ USD"

                            tags = [t for t in (item.get("category"), item.get("seniority")) if t]
                            if isinstance(locations, list):
                                tags.extend(str(loc) for loc in locations if loc)

                            jobs_by_id[external_id] = Job(
                                source=self.name,
                                external_id=external_id,
                                title=(item.get("title") or "").strip(),
                                company=(item.get("company_name") or "Empresa RemoteFirst").strip(),
                                location=loc_text,
                                tags=tags,
                                posted_at=posted_at,
                                apply_url=url,
                                description=item.get("description") or "",
                                salary=salary,
                                remote=True,
                            )

                        # Si la mayoría de la página ya es más antigua que cutoff, no seguir paginando.
                        if older_in_page >= len(items):
                            break
                    except Exception as error:
                        print(f"[remotefirstjobs] error en {category} p={page}: {str(error)[:90]}")
                        break

        return list(jobs_by_id.values())

    @staticmethod
    def _parse_date(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
