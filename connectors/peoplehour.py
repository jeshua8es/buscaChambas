"""Conector de proyectos freelance públicos de PeoplePerHour (categoría Website Development)."""
import re
from datetime import timedelta

import httpx
from bs4 import BeautifulSoup

from connectors.base import BaseConnector, Job

LISTING_URL = "https://www.peopleperhour.com/freelance-jobs/technology-programming/website-development"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_RELATIVE_UNITS = {"minute": "minutes", "hour": "hours", "day": "days", "week": "weeks"}


class PeopleHourConnector(BaseConnector):
    """Scrapea el listado público de la categoría Website Development (permitido por robots.txt).

    Navegar y ver proyectos es gratis sin cuenta; enviar propuestas usa una cuota mensual gratuita
    de PeoplePerHour (créditos adicionales son de pago, igual que Freelancer.com).
    """

    name = "peoplehour"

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
            for card in soup.select('div[class*="item--container⤍ListItem"]'):
                posted_at = self._parse_relative_date(card, now)
                if posted_at is None or posted_at < cutoff:
                    continue

                title_el = card.select_one('a[class*="item__url⤍ListItem"]')
                if title_el is None:
                    continue
                title = title_el.get_text(strip=True)
                apply_url = title_el.get("href", "")
                if not apply_url:
                    continue

                external_id = apply_url.rstrip("/").split("-")[-1] or title

                desc_el = card.select_one('p[class*="item__desc⤍ListItem"]')
                description = desc_el.get_text(strip=True) if desc_el else ""
                proposals = self._extract_proposals(card)
                description = f"{description}\nPropuestas actuales: {proposals}."

                price_el = card.select_one('div[class*="card__price⤍ListItem"]')
                salary = price_el.get_text(strip=True) if price_el else None

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=external_id,
                        title=title,
                        company="Cliente PeoplePerHour",
                        location="Remoto",
                        tags=[],
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=description,
                        salary=salary,
                        job_type="freelance",
                    )
                )
            return jobs
        except Exception as error:
            print(f"[peoplehour] error: {error}")
            return []

    @staticmethod
    def _extract_proposals(card) -> int:
        footer_el = card.select_one('div[class*="card__footer-left⤍ListItem"]')
        if footer_el is None:
            return 0
        text = footer_el.get_text(" ", strip=True)
        match = re.search(r"(\d+)\s+proposals?", text)
        return int(match.group(1)) if match else 0

    @staticmethod
    def _parse_relative_date(card, now):
        footer_el = card.select_one('div[class*="card__footer-left⤍ListItem"]')
        if footer_el is None:
            return None
        text = footer_el.get_text(" ", strip=True).lower()

        match = re.search(r"(\d+)\s+(minute|hour|day|week)s?\s+ago", text)
        if not match:
            return None

        amount = int(match.group(1))
        unit = _RELATIVE_UNITS[match.group(2)]
        return now - timedelta(**{unit: amount})
