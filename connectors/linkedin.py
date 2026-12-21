"""Conector de la API guest (pública, sin login) de LinkedIn Jobs optimizado para USA -> LATAM.

Usa el endpoint público `jobs-guest/jobs/api/seeMoreJobPostings/search`, ordenado por
más recientes (`sortBy=DD`), estrictamente remoto (`f_WT=2`) y con ventana temporal real
(`f_TPR`). Incluye:
  - Búsquedas directas en "United States" orientadas a vacantes LATAM/nearshore/Americas
    (la forma en que muchas empresas de EE. UU. publican roles para Colombia/LatAm).
  - Búsquedas por stack real del perfil (Full-Stack, Laravel, Django, Python, React,
    Software Architect, Tech Lead, Shopify/Ecommerce y Marketing Digital) en LATAM y Colombia.
  - Pausa adaptativa (jitter) y reintento suave ante 429 para maximizar cobertura sin bloqueos.
"""
import random
import time
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup

from connectors.base import BaseConnector, Job

SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Búsquedas de desarrollo / ingeniería / arquitectura (ventana 24h)
DEV_QUERIES = (
    # Empresas de EE. UU. buscando talento LATAM / Americas (alto salario USD)
    ("software engineer LATAM", "United States", True),
    ("full stack developer LATAM", "United States", True),
    ("senior software engineer Latin America", "United States", True),
    ("react OR typescript LATAM", "United States", True),
    ("python OR django LATAM", "United States", True),
    ("laravel OR php remote LATAM", "United States", True),
    ("software architect remote LATAM", "United States", True),
    # LATAM Remoto (posiciones globales abiertas a América Latina)
    ("senior full stack developer remote", "Latin America", False),
    ("software engineer remote", "Latin America", False),
    ("software architect OR tech lead remote", "Latin America", False),
    ("python django developer remote", "Latin America", False),
    ("laravel php developer remote", "Latin America", False),
    ("react typescript developer remote", "Latin America", False),
    ("shopify developer remote", "Latin America", False),
    ("ecommerce developer OR shopify api remote", "United States", True),
    ("ai automation OR n8n engineer remote", "Latin America", False),
    ("ai automation engineer remote LATAM", "United States", True),
    ("vue OR laravel developer remote", "Latin America", False),
    # Colombia Remoto (empresas USA/globales con contratación directa en Colombia)
    ("senior software engineer remote", "Colombia", False),
    ("full stack developer remote", "Colombia", False),
    ("desarrollador full stack remoto", "Colombia", False),
    ("python OR laravel remoto", "Colombia", False),
)

# Búsquedas enfocadas al canal Marketing (usadas en la segunda pasada de ventana amplia)
MARKETING_QUERIES = (
    ("digital marketing remote LATAM", "United States", True),
    ("growth marketing remote", "Latin America", False),
    ("ecommerce shopify remote", "Latin America", False),
    ("marketing digital remoto", "Colombia", False),
)

MAX_PAGES = 2  # páginas de 25 resultados por query


class LinkedInConnector(BaseConnector):
    """Lee tarjetas de empleo públicas de LinkedIn sin iniciar sesión."""

    name = "linkedin"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        # Cuando run_daily invoca la segunda pasada amplia (72h) para Marketing,
        # consultamos solo queries de marketing para no disparar 429 repitiendo dev.
        queries = MARKETING_QUERIES if hours > 24 else DEV_QUERIES
        tpr_seconds = max(86400, int(hours) * 3600)

        jobs: list[Job] = []
        seen: set[str] = set()

        with httpx.Client(
            timeout=15,
            headers={
                "User-Agent": USER_AGENT,
                "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
            },
            follow_redirects=True,
        ) as client:
            consecutive_429 = 0
            for keyword, location, is_us_to_latam in queries:
                if consecutive_429 >= 3:
                    print(
                        f"[linkedin] Rate-limit (429) persistente. Conservando {len(jobs)} ofertas recolectadas."
                    )
                    break

                for start in range(0, MAX_PAGES * 25, 25):
                    try:
                        # Pausa breve para reducir 429 y cosechar más páginas limpiamente.
                        time.sleep(random.uniform(0.25, 0.55))
                        response = client.get(
                            SEARCH_URL,
                            params={
                                "keywords": keyword,
                                "location": location,
                                "f_TPR": f"r{tpr_seconds}",
                                "f_WT": "2",      # estrictamente REMOTO
                                "sortBy": "DD",   # más recientes primero
                                "start": start,
                            },
                        )
                        if response.status_code == 429:
                            consecutive_429 += 1
                            time.sleep(1.5 * consecutive_429)
                            break
                        if response.status_code != 200:
                            break
                        consecutive_429 = 0
                        parsed = self._parse(response.text, location, is_us_to_latam, seen)
                        jobs.extend(parsed)
                        if len(parsed) < 10:
                            break
                    except Exception as error:
                        print(f"[linkedin] error en '{keyword}/{location}' start={start}: {str(error)[:80]}")
                        break
        return jobs

    def _parse(
        self,
        html: str,
        fallback_location: str,
        is_us_to_latam: bool,
        seen: set[str],
    ) -> list[Job]:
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

            tags = [fallback_location.strip()]
            if is_us_to_latam:
                tags.extend(["United States", "LATAM", "US-to-LATAM"])
                if "latam" not in location.lower():
                    location = f"{location} (USA -> LATAM)"

            seen.add(external_id)
            out.append(
                Job(
                    source=self.name,
                    external_id=external_id,
                    title=title,
                    company=company,
                    location=location or fallback_location,
                    tags=tags,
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
            # Si viene fecha ISO completa con hora, conservarla; si solo fecha, asumir mediodía UTC
            # para evitar distorsiones por zona horaria en la ventana de 24h.
            if "T" in raw:
                dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            parsed = datetime.strptime(raw[:10], "%Y-%m-%d")
            return parsed.replace(hour=12, tzinfo=timezone.utc)
        except ValueError:
            return None
