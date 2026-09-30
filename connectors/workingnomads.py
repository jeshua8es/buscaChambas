"""Conector para la API pública de Working Nomads (workingnomads.com/api/exposed_jobs)."""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://www.workingnomads.com/api/exposed_jobs/"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"


class WorkingNomadsConnector(BaseConnector):
    """Listado público JSON de empleos remotos; no requiere login ni pago."""

    name = "workingnomads"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        try:
            response = httpx.get(
                API_URL,
                headers={"User-Agent": USER_AGENT},
                timeout=15,
                follow_redirects=True,
            )
            response.raise_for_status()
            listings = response.json()
            cutoff = self.now_utc() - timedelta(hours=hours)
            jobs: list[Job] = []

            for item in listings:
                posted_at = self._parse_date(item.get("pub_date"))
                if posted_at is None or posted_at < cutoff:
                    continue

                apply_url = item.get("url", "")
                if not apply_url:
                    continue

                raw_tags = item.get("tags") or ""
                if isinstance(raw_tags, str):
                    tags = [tag.strip() for tag in raw_tags.split(",") if tag.strip()]
                else:
                    tags = list(raw_tags)

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=str(apply_url),
                        title=item.get("title", "") or "Vacante sin título",
                        company=item.get("company_name", "") or "Desconocido",
                        location=item.get("location", "") or "Remoto",
                        tags=tags,
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=item.get("description", "") or "",
                    )
                )

            return jobs
        except Exception as error:
            print(f"[workingnomads] error: {error}")
            return []

    @staticmethod
    def _parse_date(value: str | None):
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
