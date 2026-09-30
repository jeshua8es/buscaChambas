"""Conector de proyectos freelance públicos de Guru.com (categoría Programación y Desarrollo)."""
import re
from datetime import datetime, timedelta

import httpx
from bs4 import BeautifulSoup

from connectors.base import BaseConnector, Job

LISTING_URL = "https://www.guru.com/d/jobs/c/programming-development/"
BASE_URL = "https://www.guru.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_RELATIVE_UNITS = {"min": "minutes", "hr": "hours", "day": "days"}


class GuruConnector(BaseConnector):
    """Scrapea el listado público de la categoría Programming & Development (permitido por robots.txt).

    Enviar una cotización ("Send Quote") requiere cuenta gratuita de Guru, sin costo por navegar
    ni por postular con el plan Basic (cuota mensual de cotizaciones incluida sin pago).
    """

    name = "guru"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        try:
            response = httpx.get(
                LISTING_URL,
                headers={"User-Agent": USER_AGENT},
                timeout=15,
                follow_redirects=True,
            )
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "html.parser")
            now = self.now_utc()
            cutoff = now - timedelta(hours=hours)

            jobs: list[Job] = []
            for card in soup.select("div.record.jobRecord"):
                posted_at = self._parse_posted_date(card, now)
                if posted_at is None or posted_at < cutoff:
                    continue

                title_el = card.select_one("h2.jobRecord__title a")
                if title_el is None:
                    continue
                title = title_el.get_text(strip=True)
                href = title_el.get("href", "")
                apply_url = href if href.startswith("http") else f"{BASE_URL}{href}"

                external_id = card.get("data-gid") or apply_url

                budget_el = card.select_one("div.jobRecord__budget")
                salary = budget_el.get_text(" ", strip=True) if budget_el else None

                desc_el = card.select_one("p.jobRecord__desc")
                description = desc_el.get_text(strip=True) if desc_el else ""
                quotes = self._extract_quotes(card)
                description = f"{description}\nPropuestas actuales: {quotes}."

                tags = [
                    tag.get_text(strip=True)
                    for tag in card.select("div.skillsList a")
                    if tag.get_text(strip=True)
                ]

                client_el = card.select_one("h3.identityName")
                company = client_el.get_text(strip=True) if client_el else "Cliente Guru"

                location_el = card.select_one("p.freelancerAvatar__subText strong")
                location = location_el.get_text(strip=True) if location_el else "Remoto / global"

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=str(external_id),
                        title=title,
                        company=company,
                        location=location,
                        tags=tags,
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=description,
                        salary=salary,
                        job_type="freelance",
                    )
                )
            return jobs
        except Exception as error:
            print(f"[guru] error: {error}")
            return []

    @staticmethod
    def _extract_quotes(card) -> int:
        meta_el = card.select_one("div.jobRecord__meta")
        if meta_el is None:
            return 0
        text = meta_el.get_text(" ", strip=True)
        match = re.search(r"(\d+)\s+Quotes? Received", text)
        return int(match.group(1)) if match else 0

    @staticmethod
    def _parse_posted_date(card, now: datetime):
        meta_el = card.select_one("div.jobRecord__meta")
        if meta_el is None:
            return None
        text = meta_el.get_text(" ", strip=True)

        relative_match = re.search(r"Posted\s+(\d+)\s+(min|hr|day)s?\s+ago", text)
        if relative_match:
            amount = int(relative_match.group(1))
            unit = _RELATIVE_UNITS[relative_match.group(2)]
            return now - timedelta(**{unit: amount})

        absolute_match = re.search(r"Posted on ([A-Za-z]{3} \d{1,2}, \d{4})", text)
        if absolute_match:
            try:
                return datetime.strptime(absolute_match.group(1), "%b %d, %Y").replace(
                    tzinfo=now.tzinfo
                )
            except ValueError:
                return None
        return None
