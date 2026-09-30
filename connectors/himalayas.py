"""Conector para la API pública de Himalayas (himalayas.app/jobs/api)."""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://himalayas.app/jobs/api"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


class HimalayasConnector(BaseConnector):
    """Cuando 'locationRestrictions' viene vacío, la oferta es apta para cualquier ubicación (worldwide)."""

    name = "himalayas"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        try:
            response = httpx.get(
                API_URL,
                params={"limit": 100},
                headers={"User-Agent": USER_AGENT},
                timeout=15,
                follow_redirects=True,
            )
            response.raise_for_status()
            data = response.json()

            cutoff = self.now_utc() - timedelta(hours=hours)
            jobs: list[Job] = []

            for item in data.get("jobs", []):
                posted_at = self._parse_epoch(item.get("pubDate"))
                if posted_at is None or posted_at < cutoff:
                    continue

                apply_url = item.get("applicationLink") or item.get("guid") or ""
                if not apply_url:
                    continue

                restrictions = item.get("locationRestrictions") or []
                location = ", ".join(restrictions) if restrictions else "Worldwide"

                salary_min = item.get("minSalary")
                salary_max = item.get("maxSalary")
                currency = item.get("currency") or ""
                salary = f"{salary_min}-{salary_max} {currency}".strip() if salary_min and salary_max else None

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=str(item.get("guid", item.get("applicationLink", ""))),
                        title=item.get("title", ""),
                        company=item.get("companyName", "Desconocido"),
                        location=location,
                        tags=item.get("categories", []) or [],
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=item.get("description", "") or item.get("excerpt", "") or "",
                        salary=salary,
                    )
                )

            return jobs
        except Exception as e:
            print(f"[himalayas] error: {e}")
            return []

    @staticmethod
    def _parse_epoch(epoch_seconds):
        if not epoch_seconds:
            return None
        try:
            return datetime.fromtimestamp(int(epoch_seconds), tz=timezone.utc)
        except (ValueError, OSError):
            return None
