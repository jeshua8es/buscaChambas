"""Conector para la API pública de Arbeitnow (arbeitnow.com/api/job-board-api)."""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://www.arbeitnow.com/api/job-board-api"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


class ArbeitnowConnector(BaseConnector):
    name = "arbeitnow"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        try:
            response = httpx.get(
                API_URL,
                headers={"User-Agent": USER_AGENT},
                timeout=15,
                follow_redirects=True,
            )
            response.raise_for_status()
            data = response.json()

            cutoff = self.now_utc() - timedelta(hours=hours)
            jobs: list[Job] = []

            for item in data.get("data", []):
                posted_at = self._parse_epoch(item.get("created_at"))
                if posted_at is None or posted_at < cutoff:
                    continue

                apply_url = item.get("url", "")
                if not apply_url:
                    continue

                location = item.get("location") or ("Remote" if item.get("remote") else "")
                tags = list(item.get("tags", []) or []) + list(item.get("job_types", []) or [])

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=str(item.get("slug", apply_url)),
                        title=item.get("title", ""),
                        company=item.get("company_name", "Desconocido"),
                        location=location or "Remoto",
                        tags=tags,
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=item.get("description", "") or "",
                        remote=bool(item.get("remote")),
                    )
                )

            return jobs
        except Exception as e:
            print(f"[arbeitnow] error: {e}")
            return []

    @staticmethod
    def _parse_epoch(epoch_seconds):
        if not epoch_seconds:
            return None
        try:
            return datetime.fromtimestamp(int(epoch_seconds), tz=timezone.utc)
        except (ValueError, OSError):
            return None
