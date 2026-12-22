"""Conector paginado para la API pública de Himalayas (himalayas.app/jobs/api).

Himalayas devuelve 20 ofertas por página; paginando por offset obtenemos cientos de
vacantes remotas mundiales recientes (USA, Europa, UK, Canadá, LATAM, Worldwide) con
enlaces directos de postulación y salarios en USD/EUR.
"""
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

API_URL = "https://himalayas.app/jobs/api"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
MAX_PAGES = 12  # 12 * 20 = hasta 240 ofertas mas recientes


class HimalayasConnector(BaseConnector):
    """Cuando 'locationRestrictions' viene vacío, la oferta es apta para cualquier ubicación (worldwide)."""

    name = "himalayas"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        cutoff = self.now_utc() - timedelta(hours=hours)
        jobs: list[Job] = []
        seen_ids: set[str] = set()

        try:
            with httpx.Client(
                headers={"User-Agent": USER_AGENT},
                timeout=15,
                follow_redirects=True,
            ) as client:
                for page_idx in range(MAX_PAGES):
                    offset = page_idx * 20
                    response = client.get(API_URL, params={"limit": 20, "offset": offset})
                    response.raise_for_status()
                    batch = response.json().get("jobs", []) or []
                    if not batch:
                        break

                    reached_older = False
                    for item in batch:
                        posted_at = self._parse_epoch(item.get("pubDate"))
                        if posted_at is None:
                            continue
                        if posted_at < cutoff:
                            reached_older = True
                            continue

                        apply_url = item.get("applicationLink") or item.get("guid") or ""
                        if not apply_url:
                            continue
                        ext_id = str(item.get("guid", apply_url))
                        if ext_id in seen_ids:
                            continue
                        seen_ids.add(ext_id)

                        restrictions = item.get("locationRestrictions") or []
                        if restrictions:
                            joined_r = " ".join(str(r) for r in restrictions).lower()
                            allowed_markers = (
                                "colombia", "latam", "latin america", "south america",
                                "americas", "worldwide", "global", "anywhere", "all countries",
                            )
                            if not any(m in joined_r for m in allowed_markers):
                                continue
                            location = ", ".join(str(r) for r in restrictions)
                        else:
                            location = "Worldwide"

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
                    if reached_older and page_idx >= 1:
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
