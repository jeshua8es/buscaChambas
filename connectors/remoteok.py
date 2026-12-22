"""Conector para la API pública de RemoteOK (remoteok.com/api)."""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://remoteok.com/api"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


class RemoteOKConnector(BaseConnector):
    """La API devuelve un array; el primer elemento es un aviso legal sin campo 'id' y se descarta."""

    name = "remoteok"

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

            effective_hours = max(hours, 48)
            cutoff = self.now_utc() - timedelta(hours=effective_hours)
            jobs: list[Job] = []

            for item in data:
                if "id" not in item or "position" not in item:
                    continue  # es el bloque de aviso legal u otra entrada sin oferta

                posted_at = self._parse_date(item.get("date"))
                if posted_at is None or posted_at < cutoff:
                    continue

                apply_url = item.get("apply_url") or item.get("url") or ""
                if not apply_url:
                    continue

                salary_min = item.get("salary_min") or 0
                salary_max = item.get("salary_max") or 0
                salary = f"${salary_min}-${salary_max}" if salary_min and salary_max else None

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=str(item.get("id")),
                        title=item.get("position", ""),
                        company=item.get("company", "Desconocido"),
                        location=item.get("location", "") or "Remoto",
                        tags=item.get("tags", []) or [],
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=item.get("description", "") or "",
                        salary=salary,
                    )
                )

            return jobs
        except Exception as e:
            print(f"[remoteok] error: {e}")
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
