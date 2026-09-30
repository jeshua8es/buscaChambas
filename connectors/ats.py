"""Conector generico de ATS publicos (Greenhouse, Lever, Ashby).

Estas APIs NO requieren login y exponen las vacantes de empresas remote-first
(la mayoria contrata a nivel global/LatAm). A diferencia de Torre, que ordena
por relevancia e ignora la paginacion, aqui SI se puede filtrar por fecha con
`updated_at`/`createdAt`, por lo que sirven como fuente fresca de empleo formal.

El catalogo de empresas vive en `ats_companies.yaml` (slug -> ATS). Es facil
ampliarlo: solo hay que anadir empresas con su slug de ATS.
"""
import os
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

try:
    import yaml
except ImportError:  # PyYAML es dependencia; si falta, se degrada sin romper el pipeline.
    yaml = None

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG_PATH = os.path.join(BASE_DIR, "ats_companies.yaml")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

GREENHOUSE_URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
LEVER_URL = "https://api.lever.co/v0/postings/{slug}?mode=json"
ASHBY_URL = "https://api.ashbyhq.com/posting-api/job-board/{slug}"


def load_ats_companies(path: str = CATALOG_PATH) -> list[dict]:
    """Carga la lista de empresas ATS desde el YAML (lista de {ats, slug, name})."""
    if yaml is None or not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception as e:
        print(f"[ats] no se pudo leer {path}: {e}")
        return []
    companies = data.get("companies", [])
    return [c for c in companies if c.get("ats") in {"greenhouse", "lever", "ashby"} and c.get("slug")]


def _to_dt(value) -> datetime | None:
    """Convierte timestamps (ISO o epoch ms) a datetime UTC-aware."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=timezone.utc)
        except (ValueError, OSError):
            return None
    if isinstance(value, str):
        try:
            text = value.replace("Z", "+00:00")
            dt = datetime.fromisoformat(text)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


class ATSConnector(BaseConnector):
    """Consulta Greenhouse/Lever/Ashby para todas las empresas del catalogo."""

    name = "ats"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        cutoff = self.now_utc() - timedelta(hours=hours)
        jobs: list[Job] = []
        companies = load_ats_companies()
        if not companies:
            return []

        with httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            for company in companies:
                ats = company["ats"]
                slug = company["slug"]
                display = company.get("name", slug)
                try:
                    if ats == "greenhouse":
                        jobs.extend(self._fetch_greenhouse(client, slug, display, cutoff))
                    elif ats == "lever":
                        jobs.extend(self._fetch_lever(client, slug, display, cutoff))
                    elif ats == "ashby":
                        jobs.extend(self._fetch_ashby(client, slug, display, cutoff))
                except Exception as e:  # una empresa que falle no debe tumbar el resto
                    print(f"[ats:{ats}] {slug} error: {str(e)[:80]}")
        return jobs

    # --- Greenhouse: /boards/{slug}/jobs -> {jobs: [{id,title,updated_at,absolute_url,location,content}]}
    def _fetch_greenhouse(self, client, slug, display, cutoff) -> list[Job]:
        r = client.get(GREENHOUSE_URL.format(slug=slug))
        if r.status_code != 200:
            return []
        out: list[Job] = []
        for item in r.json().get("jobs", []):
            posted = _to_dt(item.get("updated_at") or item.get("created_at"))
            if posted is None or posted < cutoff:
                continue
            url = item.get("absolute_url", "")
            if not url:
                continue
            location = (item.get("location") or {}).get("name", "") or "Remoto"
            out.append(
                Job(
                    source=self.name,
                    external_id=f"gh-{slug}-{item.get('id')}",
                    title=item.get("title", ""),
                    company=display,
                    location=location,
                    tags=[m.get("name", "") for m in (item.get("metadata") or []) if isinstance(m, dict)],
                    posted_at=posted,
                    apply_url=url,
                    description=item.get("content", "") or "",
                    remote=True,
                )
            )
        return out

    # --- Lever: [{id,text,createdAt,hostedUrl,applyUrl,categories,description}]
    def _fetch_lever(self, client, slug, display, cutoff) -> list[Job]:
        r = client.get(LEVER_URL.format(slug=slug))
        if r.status_code != 200:
            return []
        out: list[Job] = []
        for item in r.json() or []:
            posted = _to_dt(item.get("createdAt"))
            if posted is None or posted < cutoff:
                continue
            url = item.get("hostedUrl") or item.get("applyUrl") or ""
            if not url:
                continue
            cats = item.get("categories") or {}
            location = cats.get("location", "") or "Remoto"
            out.append(
                Job(
                    source=self.name,
                    external_id=f"lever-{slug}-{item.get('id')}",
                    title=item.get("text", ""),
                    company=display,
                    location=location,
                    tags=[cats.get("team", ""), cats.get("commitment", "")],
                    posted_at=posted,
                    apply_url=url,
                    description=item.get("descriptionPlain", "") or "",
                    remote="remote" in location.lower(),
                )
            )
        return out

    # --- Ashby: {jobs: [{id,title,location,publishedAt,updatedAt,jobUrl,descriptionPlain}]}
    def _fetch_ashby(self, client, slug, display, cutoff) -> list[Job]:
        r = client.get(ASHBY_URL.format(slug=slug))
        if r.status_code != 200:
            return []
        out: list[Job] = []
        for item in (r.json().get("jobs") or []):
            posted = _to_dt(item.get("publishedAt") or item.get("updatedAt"))
            if posted is None or posted < cutoff:
                continue
            url = item.get("jobUrl") or item.get("applyUrl") or ""
            if not url:
                continue
            location = item.get("location", "") or "Remoto"
            out.append(
                Job(
                    source=self.name,
                    external_id=f"ashby-{slug}-{item.get('id')}",
                    title=item.get("title", ""),
                    company=display,
                    location=location,
                    tags=[item.get("department", ""), item.get("team", "")],
                    posted_at=posted,
                    apply_url=url,
                    description=item.get("descriptionPlain", "") or "",
                    remote=item.get("isRemote", True) or "remote" in location.lower(),
                )
            )
        return out
