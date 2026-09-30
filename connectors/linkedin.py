"""Conector de la API guest (pública, sin login) de LinkedIn Jobs.

Usa el endpoint `jobs-guest/jobs/api/seeMoreJobPostings/search`, que devuelve HTML
con tarjetas de resultados sin requerir sesión. Cada búsqueda se filtra por las
últimas 24 horas (`f_TPR=r86400`) y se parsea con BeautifulSoup.

IMPORTANTE: no se inicia sesión ni se automatizan postulaciones; solo se lee el
listado público. Puede ser sensible a rate-limiting (429); ante error simplemente
se devuelven menos resultados y el resto del pipeline continúa.
"""
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup

from connectors.base import BaseConnector, Job

SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# Combinaciones (keyword, ubicación) orientadas a desarrollo web remoto en LatAm.
# Ubicación "Colombia" es reconocida por la guest API; "Latin America" no suele
# devolver resultados, por eso se usa el país donde publican las empresas LatAm.
SEARCH_QUERIES = (
    ("web developer", "Colombia"),
    ("software engineer", "Colombia"),
    ("fullstack developer", "Colombia"),
    ("frontend developer", "Colombia"),
    ("backend developer", "Colombia"),
    ("react developer", "Colombia"),
    # marketing digital / e-commerce (canal Marketing ampliado)
    ("marketing", "Colombia"),
    ("digital marketing", "Colombia"),
    ("seo", "Colombia"),
    ("content marketing", "Colombia"),
    ("social media", "Colombia"),
    ("email marketing", "Colombia"),
    ("ecommerce", "Colombia"),
)

MAX_PAGES = 2  # páginas de 25 resultados por query


class LinkedInConnector(BaseConnector):
    """Lee tarjetas de empleo públicas de LinkedIn sin iniciar sesión."""

    name = "linkedin"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        jobs: list[Job] = []
        seen: set[str] = set()

        with httpx.Client(timeout=15, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            for keyword, location in SEARCH_QUERIES:
                for start in range(0, MAX_PAGES * 25, 25):
                    try:
                        response = client.get(
                            SEARCH_URL,
                            params={
                                "keywords": keyword,
                                "location": location,
                                "f_TPR": "r86400",
                                "start": start,
                            },
                        )
                        if response.status_code != 200:
                            break
                        parsed = self._parse(response.text, location, seen)
                        jobs.extend(parsed)
                        if len(parsed) < 20:
                            break
                    except Exception as error:
                        print(f"[linkedin] error en '{keyword}/{location}' start={start}: {str(error)[:80]}")
                        break
        return jobs

    def _parse(self, html: str, fallback_location: str, seen: set[str]) -> list[Job]:
        soup = BeautifulSoup(html, "html.parser")
        now = datetime.now(timezone.utc)
        out: list[Job] = []

        # El atributo data-entity-urn vive en el <div class="job-search-card">, no en el <li>.
        for card in soup.select("div.job-search-card[data-entity-urn]"):
            urn = card.get("data-entity-urn", "")
            if not urn.startswith("urn:li:jobPosting:"):
                continue
            external_id = urn.rsplit(":", 1)[-1]
            if not external_id or external_id in seen:
                continue

            link = card.select_one("a.base-card__full-link")
            apply_url = link.get("href", "").strip() if link else ""
            if not apply_url:
                continue

            title_el = card.select_one("h3.base-search-card__title")
            title = title_el.get_text(" ", strip=True) if title_el else ""

            company_el = card.select_one("h4.base-search-card__subtitle")
            company = company_el.get_text(" ", strip=True) if company_el else "Empresa LinkedIn"

            location_el = card.select_one("span.job-search-card__location")
            location = location_el.get_text(" ", strip=True) if location_el else fallback_location

            posted_at = self._parse_card_date(card) or now

            if not title:
                continue

            seen.add(external_id)
            out.append(
                Job(
                    source=self.name,
                    external_id=external_id,
                    title=title,
                    company=company,
                    location=location or fallback_location,
                    tags=[fallback_location.strip()],
                    posted_at=posted_at,
                    apply_url=apply_url,
                    description="",  # la guest API no expone descripción en el listado
                    remote=True,
                )
            )
        return out

    @staticmethod
    def _parse_card_date(card) -> datetime | None:
        """Lee el atributo datetime del <time> ('YYYY-MM-DD') si existe."""
        time_el = card.select_one("time[datetime]")
        if not time_el:
            return None
        raw = time_el.get("datetime", "").strip()
        if not raw:
            return None
        try:
            # Solo fecha, sin hora -> asumir medianoche UTC del dia indicado.
            parsed = datetime.strptime(raw[:10], "%Y-%m-%d")
            return parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
