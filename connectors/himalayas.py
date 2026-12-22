"""Conector geo-filtrado para Himalayas Search API (himalayas.app/jobs/api/search).

Consulta directamente:
  1. Vacantes con permiso explícito para Colombia (`country=CO`).
  2. Vacantes `worldwide=true` filtradas por el stack real de Andres (Product/Full-Stack,
     Python, Laravel, React, AI Automation, Shopify/E-Commerce).
Elimina de raíz el 90% de ofertas US/EU-only que antes arrojaban 'Location not eligible'.
"""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

SEARCH_API_URL = "https://himalayas.app/jobs/api/search"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

SEARCH_SPECS = (
    ({"country": "CO"}, 4),
    ({"worldwide": "true", "q": "full stack"}, 2),
    ({"worldwide": "true", "q": "product engineer"}, 2),
    ({"worldwide": "true", "q": "python"}, 2),
    ({"worldwide": "true", "q": "laravel"}, 2),
    ({"worldwide": "true", "q": "ai automation"}, 2),
    ({"worldwide": "true", "q": "shopify"}, 2),
)

ALLOWED_MARKERS = (
    "colombia", "latam", "latin america", "south america",
    "americas", "worldwide", "global", "anywhere", "all countries",
)


class HimalayasConnector(BaseConnector):
    """Extrae únicamente vacantes de Himalayas elegibles para Colombia o Worldwide."""

    name = "himalayas"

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
                for base_params, max_pages in SEARCH_SPECS:
                    for page in range(1, max_pages + 1):
                        params = dict(base_params)
                        params["page"] = page
                        try:
                            response = client.get(SEARCH_API_URL, params=params)
                            if response.status_code != 200:
                                break
                            batch = response.json().get("jobs", []) or []
                        except Exception:
                            break
                        if not batch:
                            break

                        older_in_page = 0
                        for item in batch:
                            posted_at = self._parse_epoch(item.get("pubDate"))
                            if posted_at is None:
                                continue
                            if posted_at < cutoff:
                                older_in_page += 1
                                continue

                            apply_url = item.get("applicationLink") or item.get("guid") or ""
                            if not apply_url:
                                continue
                            ext_id = str(item.get("guid", apply_url))
                            if ext_id in seen_ids:
                                continue

                            restrictions = item.get("locationRestrictions") or []
                            if restrictions:
                                joined_r = " ".join(str(r) for r in restrictions).lower()
                                if not any(m in joined_r for m in ALLOWED_MARKERS):
                                    continue
                                location = ", ".join(str(r) for r in restrictions)
                            else:
                                location = "Worldwide"

                            seen_ids.add(ext_id)
                            salary_min = item.get("minSalary")
                            salary_max = item.get("maxSalary")
                            currency = item.get("currency") or ""
                            salary = (
                                f"{salary_min}-{salary_max} {currency}".strip()
                                if salary_min and salary_max
                                else None
                            )

                            jobs.append(
                                Job(
                                    source=self.name,
                                    external_id=ext_id,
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
                        if older_in_page >= len(batch):
                            break
            return jobs
        except Exception as e:
            print(f"[himalayas] error: {e}")
            return jobs

    @staticmethod
    def _parse_epoch(epoch_seconds):
        if not epoch_seconds:
            return None
        try:
            return datetime.fromtimestamp(int(epoch_seconds), tz=timezone.utc)
        except (ValueError, OSError):
            return None
