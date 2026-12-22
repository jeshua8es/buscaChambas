"""Conector de oportunidades remotas mundiales de Remotive con aplicación directa."""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://remotive.com/api/remote-jobs"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
# Categorías consultadas: desarrollo, datos/IA, producto, devops y marketing.
CATEGORIES = ("software-dev", "data", "devops-sysadmin", "product", "marketing")


class RemotiveConnector(BaseConnector):
    """Obtiene roles globales de software, incluidos contratos y freelance, sin iniciar sesión."""

    name = "remotive"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        try:
            # La API pública gratuita de Remotive tiene un desfase de ~48-72h en su feed,
            # por eso ampliamos la ventana mínima a 120h para no devolver siempre 0 ofertas.
            effective_hours = max(hours, 120)
            cutoff = self.now_utc() - timedelta(hours=effective_hours)
            jobs_by_id: dict[str, Job] = {}

            for category in CATEGORIES:
                payload = self._request_payload(params={"category": category})
                # Fallback: Remotive a veces devuelve 0 en una categoria puntual aunque
                # el feed general si tenga resultados recientes.
                if not payload.get("jobs") and category == "software-dev":
                    payload = self._request_payload(params={})

                for item in payload.get("jobs", []):
                    posted_at = self._parse_date(item.get("publication_date"))
                    if posted_at is None or posted_at < cutoff:
                        continue
                    url = item.get("url") or ""
                    if not url:
                        continue
                    external_id = str(item.get("id", url))
                    if external_id in jobs_by_id:
                        continue
                    jobs_by_id[external_id] = Job(
                        source=self.name,
                        external_id=external_id,
                        title=item.get("title") or "Oportunidad sin título",
                        company=item.get("company_name") or "Empresa Remotive",
                        location=item.get("candidate_required_location") or "Worldwide",
                        tags=item.get("tags") or [],
                        posted_at=posted_at,
                        apply_url=url,
                        description=item.get("description") or "",
                        salary=item.get("salary") or None,
                        job_type=item.get("job_type") or "contract",
                    )
            return list(jobs_by_id.values())
        except Exception as error:
            print(f"[remotive] error: {error}")
            return []

    @staticmethod
    def _request_payload(params: dict) -> dict:
        response = httpx.get(
            API_URL,
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=15,
            follow_redirects=True,
        )
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _parse_date(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None