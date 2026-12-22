"""Conector para la API publica de Get on Board, bolsa enfocada en talento latinoamericano."""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://www.getonbrd.com/api/v0/categories/programming/jobs"
# Categorías reales verificadas en la API v0 de Get on Board (LatAm + Global Remoto).
# Cada tupla: (slug_api, slug_ruta_web, url_endpoint).
CATEGORY_URLS = (
    ("programming", "programacion", API_URL),
    ("machine-learning-ai", "machine-learning-ai", "https://www.getonbrd.com/api/v0/categories/machine-learning-ai/jobs"),
    ("data-science-analytics", "data-science-analytics", "https://www.getonbrd.com/api/v0/categories/data-science-analytics/jobs"),
    ("sysadmin-devops-qa", "sysadmin-devops-qa", "https://www.getonbrd.com/api/v0/categories/sysadmin-devops-qa/jobs"),
    ("innovation-agile", "innovation-agile", "https://www.getonbrd.com/api/v0/categories/innovation-agile/jobs"),
    ("digital-marketing", "marketing-digital", "https://www.getonbrd.com/api/v0/categories/digital-marketing/jobs"),
)
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
CLOSED_STATUSES = {"closed", "expired", "inactive", "archived", "filled"}
# Modalidades de GetOnBoard: solo "fully_remote" y "remote_local" son remotas.
# "hybrid" (y remote=false) son hibridas/presenciales y se DESCARTAN.
REMOTE_MODALITIES = {"fully_remote", "remote_local"}


class GetOnBoardConnector(BaseConnector):
    name = "getonbrd"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        cutoff = self.now_utc() - timedelta(hours=hours)
        jobs: list[Job] = []
        seen_ids: set[str] = set()

        for category_slug, category_path, listing_url in CATEGORY_URLS:
            try:
                response = httpx.get(
                    listing_url,
                    params={"per_page": 100},
                    headers={"User-Agent": USER_AGENT},
                    timeout=10,
                    follow_redirects=True,
                )
                response.raise_for_status()
                payload = response.json()
                listings = payload.get("data", payload) if isinstance(payload, dict) else payload

                for item in listings:
                    attributes = item.get("attributes", item)
                    status = str(attributes.get("status") or attributes.get("state") or "").lower()
                    if status in CLOSED_STATUSES or attributes.get("active") is False:
                        continue
                    posted_at = self._parse_date(
                        attributes.get("published_at")
                        or attributes.get("created_at")
                        or attributes.get("publication_date")
                        or attributes.get("published_date")
                    )
                    if posted_at is None or posted_at < cutoff:
                        continue

                    apply_url = attributes.get("url") or attributes.get("application_url") or ""
                    if not apply_url:
                        apply_url = f"https://www.getonbrd.com/empleos/{category_path}/{item.get('id', '')}"
                    if not apply_url:
                        continue
                    if apply_url.startswith("/"):
                        apply_url = f"https://www.getonbrd.com{apply_url}"

                    external_id = str(item.get("id") or attributes.get("id") or apply_url)
                    if external_id in seen_ids:
                        continue
                    seen_ids.add(external_id)

                    # SOLO remotas: aceptamos si remote_modality es remoto O si remote=true con
                    # modalidad desconocida. Descartamos hibridas/presenciales (remote=false o
                    # remote_modality="hybrid"), que es lo que traia ofertas de Chile hibridas.
                    modality = str(attributes.get("remote_modality") or "").lower()
                    remote_flag = attributes.get("remote")
                    if modality in REMOTE_MODALITIES:
                        is_remote = True
                    elif modality == "hybrid" or remote_flag is False:
                        continue  # hibrida/presencial -> fuera
                    else:
                        is_remote = True  # sin dato de modalidad: el filtro global decide

                    company_data = attributes.get("company") or {}
                    company = attributes.get("company_name") or (
                        company_data.get("name") if isinstance(company_data, dict) else company_data
                    ) or "Empresa Get on Board"
                    tags = attributes.get("tags") or attributes.get("skills") or []
                    tags = [tag.get("name", "") if isinstance(tag, dict) else str(tag) for tag in tags]
                    location = attributes.get("location") or attributes.get("location_name") or "Latinoamerica / Remoto"
                    description = attributes.get("description") or attributes.get("description_html") or ""
                    jobs.append(
                        Job(
                            source=self.name,
                            external_id=external_id,
                            title=attributes.get("title") or attributes.get("name") or "Vacante sin titulo",
                            company=company,
                            location=location,
                            tags=tags,
                            posted_at=posted_at,
                            apply_url=apply_url,
                            description=description,
                            remote=is_remote,
                        )
                    )
            except Exception as error:
                print(f"[getonbrd] error en '{category_slug}': {error}")
        return jobs

    @staticmethod
    def _parse_date(value):
        if not value:
            return None
        try:
            if isinstance(value, (int, float)):
                return datetime.fromtimestamp(value, tz=timezone.utc)
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except (OSError, TypeError, ValueError):
            return None
