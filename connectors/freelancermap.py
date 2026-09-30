"""Conector para proyectos publicos y totalmente remotos de Freelancermap."""
import re
from datetime import datetime, timedelta
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

from connectors.base import BaseConnector, Job

LISTING_URL = "https://www.freelancermap.com/projects/remote"
BASE_URL = "https://www.freelancermap.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
SITE_TIMEZONE = ZoneInfo("Europe/Berlin")


class FreelancermapConnector(BaseConnector):
    """Obtiene solo proyectos cuya hora permite verificar una antiguedad menor a la ventana."""

    name = "freelancermap"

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
            cutoff = self.now_utc() - timedelta(hours=hours)
            jobs: list[Job] = []

            for card in soup.select("div.project-card"):
                posted_at = self._parse_posted_at(card)
                if posted_at is None or posted_at < cutoff:
                    continue

                remote_text = self._text(card.select_one('[data-testid="remoteInPercent"]'))
                if not re.search(r"\b100\s*%\s*remote\b", remote_text, re.IGNORECASE):
                    continue

                title_el = card.select_one('a[data-testid="title"]')
                if title_el is None:
                    continue
                apply_url = urljoin(BASE_URL, title_el.get("href", ""))
                if not apply_url:
                    continue

                title = title_el.get_text(" ", strip=True)
                location = self._text(card.select_one('[data-testid="city"]')) or "Remoto"
                company = self._parse_company(card, title)

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=apply_url.rstrip("/").rsplit("/", 1)[-1],
                        title=title,
                        company=company,
                        location=f"{location} / 100% remoto",
                        tags=[],
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=card.get_text(" ", strip=True),
                        job_type="freelance",
                    )
                )

            return jobs
        except Exception as error:
            print(f"[freelancermap] error: {error}")
            return []

    def _parse_posted_at(self, card) -> datetime | None:
        value = self._text(card.select_one('[data-testid="created"]'))
        if not re.fullmatch(r"\d{1,2}:\d{2}", value):
            return None
        local_now = self.now_utc().astimezone(SITE_TIMEZONE)
        hour, minute = (int(part) for part in value.split(":"))
        local_posted = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if local_posted > local_now + timedelta(minutes=5):
            local_posted -= timedelta(days=1)
        return local_posted.astimezone(self.now_utc().tzinfo)

    @staticmethod
    def _parse_company(card, title: str) -> str:
        info = card.select_one(".project-info")
        if info is None:
            return "Cliente Freelancermap"
        text = info.get_text(" ", strip=True)
        company = text.split(title, 1)[0].strip()
        return company or "Cliente Freelancermap"

    @staticmethod
    def _text(element) -> str:
        return element.get_text(" ", strip=True) if element else ""