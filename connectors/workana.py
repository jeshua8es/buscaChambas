"""Conector para proyectos freelance públicos de Workana.

Workana está protegido por el desafío anti-bot de Cloudflare, que bloquea
peticiones HTTP simples (403 "Just a moment..."). Por eso la página se carga
con un navegador Chrome real y headless vía Playwright (ya es dependencia del
proyecto para el autofill), y luego se parsea el HTML resultante igual que antes.
"""
import os
import re
from datetime import timedelta

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from connectors.base import BaseConnector, Job

LISTING_URL = "https://www.workana.com/jobs?language=en&category=it-programming"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _chrome_executable() -> str | None:
    candidates = (
        os.path.join(os.environ.get("PROGRAMFILES", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
    )
    return next((path for path in candidates if os.path.isfile(path)), None)

_RELATIVE_UNITS = {
    "segundo": "seconds",
    "minuto": "minutes",
    "hora": "hours",
    "dia": "days",
    "día": "days",
    "semana": "weeks",
    "mes": "days",  # aproximado: 1 mes ~ 30 dias
    "año": "days",  # aproximado: 1 año ~ 365 dias
}
_UNIT_MULTIPLIER = {"mes": 30, "año": 365}


class WorkanaConnector(BaseConnector):
    """Scrapea el listado público de proyectos, ruta permitida por robots.txt (sin Disallow para /jobs)."""

    name = "workana"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        try:
            html = self._fetch_rendered_html()
            soup = BeautifulSoup(html, "html.parser")
            now = self.now_utc()
            cutoff = now - timedelta(hours=hours)

            jobs: list[Job] = []
            for card in soup.select("div.project-item"):
                posted_at = self._parse_relative_date(card, now)
                if posted_at is None or posted_at < cutoff:
                    continue

                title_el = card.select_one("h2.h3.project-title a, .project-title a")
                if title_el is None:
                    continue
                title = title_el.get_text(strip=True)
                apply_url = title_el.get("href", "")
                if apply_url and not apply_url.startswith("http"):
                    apply_url = f"https://www.workana.com{apply_url}"

                external_id = apply_url.rstrip("/").split("/")[-1] or title

                client_el = card.select_one(".client-name, .project-author")
                company = client_el.get_text(strip=True) if client_el else "Cliente Workana"
                if not company:
                    company = "Cliente Workana"

                tags = [
                    tag.get_text(strip=True)
                    for tag in card.select(".skills a, .project-skills a")
                    if tag.get_text(strip=True)
                ]

                budget_el = card.select_one(".budget, .project-budget")
                salary = budget_el.get_text(strip=True) if budget_el else None

                description_el = card.select_one(".project-details, .description")
                description = description_el.get_text(strip=True) if description_el else ""

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=external_id,
                        title=title,
                        company=company,
                        location="Remoto",
                        tags=tags,
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=description,
                        salary=salary,
                        job_type="freelance",
                    )
                )

            return jobs
        except Exception as e:
            print(f"[workana] error: {e}")
            return []

    @staticmethod
    def _fetch_rendered_html() -> str:
        """Renderiza el listado con un Chrome real headless para superar el desafío de Cloudflare."""
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=_chrome_executable(),
                headless=True,
            )
            try:
                page = browser.new_page(user_agent=USER_AGENT)
                page.goto(LISTING_URL, timeout=30000)
                page.wait_for_selector("div.project-item", timeout=15000)
                return page.content()
            finally:
                browser.close()

    @staticmethod
    def _parse_relative_date(card, now):
        date_el = card.select_one(".date, .project-date, time")
        if date_el is None:
            return None
        text = date_el.get_text(strip=True).lower()

        match = re.search(r"hace\s+(\d+)\s+(segundo|minuto|hora|d[ií]a|semana|mes|año)", text)
        if not match:
            return None

        amount = int(match.group(1))
        unit_key = match.group(2)

        multiplier = _UNIT_MULTIPLIER.get(unit_key, 1)
        unit_name = _RELATIVE_UNITS.get(unit_key)
        if unit_name is None:
            return None

        delta = timedelta(**{unit_name: amount * multiplier})
        return now - delta
