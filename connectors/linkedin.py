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

# Búsquedas de alta precisión elegibles desde Colombia/LATAM (evita roles con permiso local US/EU/UK/CA).
DEV_QUERIES = (
    # LATAM & Colombia Remoto (elegibilidad directa 100% para Colombia)
    ("senior full stack OR product engineer remote", "Latin America", False),
    ("software engineer remote", "Latin America", False),
    ("python OR django OR laravel remote", "Latin America", False),
    ("ai automation OR applied ai OR n8n remote", "Latin America", False),
    ("shopify OR ecommerce developer remote", "Latin America", False),
    ("react OR vue OR typescript remote", "Latin America", False),
    ("tech lead OR software architect remote", "Latin America", False),
    ("senior software engineer remote", "Colombia", False),
    ("full stack developer remote", "Colombia", False),
    ("python OR laravel OR react remote", "Colombia", False),
    ("desarrollador full stack OR backend remoto", "Colombia", False),
    ("ai OR automation engineer remote", "Colombia", False),
    # Empresas de EE. UU. / Europa / Canadá contratando EXPLICITAMENTE en LATAM / Worldwide
    ("software engineer OR product engineer LATAM", "United States", True),
    ("full stack developer LATAM", "United States", True),
    ("ai automation OR python LATAM", "United States", True),
    ("laravel OR shopify remote LATAM", "United States", True),
    ("software engineer remote LATAM OR worldwide", "European Union", True),
    ("full stack OR product engineer remote LATAM OR worldwide", "Canada", True),
    ("full stack OR ai engineer remote", "Worldwide", False),
)

# Búsquedas enfocadas al canal Marketing / E-Commerce (usadas en la segunda pasada amplia)
MARKETING_QUERIES = (
    ("ecommerce shopify OR cro remote", "Latin America", False),
    ("digital marketing remote LATAM", "United States", True),
    ("growth marketing OR seo remote", "European Union", False),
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
                if consecutive_429 >= 5:
                    print(
                        f"[linkedin] Rate-limit (429) persistente. Conservando {len(jobs)} ofertas recolectadas."
                    )
                    break

                for start in range(0, MAX_PAGES * 25, 25):
                    try:
                        # Pausa adaptativa para cosechar múltiples regiones sin disparar 429.
                        time.sleep(random.uniform(0.45, 0.85))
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
            loc_low = (location or "").strip().lower()
            title_low = title.lower()
            explicit_latam_title = any(
                k in title_low
                for k in ("latam", "latin america", "colombia", "south america", "americas", "spanish", "worldwide", "nearshore")
            )
            broad_country_loc = loc_low in {
                "united states", "latin america", "colombia", "worldwide", "americas", "remote", "",
            }
            if is_us_to_latam:
                if explicit_latam_title or broad_country_loc:
                    tags.extend(["United States", "LATAM", "US-to-LATAM"])
                    if "latam" not in loc_low:
                        location = f"{location} (USA -> LATAM)"
                else:
                    # Si la tarjeta especifica una ciudad de EE.UU. (ej. Santa Clara, CA) sin
                    # mencionar LATAM en el titulo, NO la forzamos como US-to-LATAM para evitar
                    # falsos positivos locales de EE.UU.
                    tags.append("United States")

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
