"""Conector generico y concurrente de ATS publicos (Greenhouse, Lever, Ashby, Workable, SmartRecruiters).

Estas APIs NO requieren login y exponen las vacantes directas de empresas remote-first de
EE. UU. y agencias nearshore que contratan en Colombia/LatAm. Se consultan en paralelo con
ThreadPoolExecutor para cubrir ~180 empresas en pocos segundos.
"""
import html as html_lib
import os
import re
from concurrent.futures import ThreadPoolExecutor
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
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

GREENHOUSE_URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
GREENHOUSE_JOB_URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{job_id}"
LEVER_URL = "https://api.lever.co/v0/postings/{slug}?mode=json"
ASHBY_URL = "https://api.ashbyhq.com/posting-api/job-board/{slug}"
WORKABLE_URL = "https://apply.workable.com/api/v1/widget/accounts/{slug}"
SMARTRECRUITERS_URL = "https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100"
RECRUITEE_URL = "https://{slug}.recruitee.com/api/offers/"

SUPPORTED_ATS = {"greenhouse", "lever", "ashby", "workable", "smartrecruiters", "recruitee"}


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _clean_html(raw: str) -> str:
    if not raw:
        return ""
    if "<" not in raw:
        return raw[:4500]
    text = html_lib.unescape(raw)
    return _WS_RE.sub(" ", _TAG_RE.sub(" ", text)).strip()[:4500]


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
    return [c for c in companies if c.get("ats") in SUPPORTED_ATS and c.get("slug")]


def _to_dt(value) -> datetime | None:
    """Convierte timestamps (ISO, YYYY-MM-DD o epoch ms) a datetime UTC-aware."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=timezone.utc)
        except (ValueError, OSError):
            return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            if len(text) == 10 and text[4] == "-" and text[7] == "-":
                # Fecha sin hora (p.ej. Workable published_on='2026-11-26'):
                # interpretarla como mediodia UTC del dia publicado para que no quede
                # prematuramente fuera de la ventana de 24h.
                return datetime.strptime(text, "%Y-%m-%d").replace(hour=12, tzinfo=timezone.utc)
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


class ATSConnector(BaseConnector):
    """Consulta Greenhouse/Lever/Ashby/Workable/SmartRecruiters en paralelo."""

    name = "ats"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        # Respetamos estrictamente la ventana solicitada (24h por defecto) para priorizar
        # vacantes recien publicadas con pocos candidatos y mantener el Radar Rapido agil.
        cutoff = self.now_utc() - timedelta(hours=hours)
        companies = load_ats_companies()
        if not companies:
            return []

        def _fetch_one(client: httpx.Client, company: dict) -> list[Job]:
            ats = company["ats"]
            slug = company["slug"]
            display = company.get("name", slug)
            try:
                if ats == "greenhouse":
                    return self._fetch_greenhouse(client, slug, display, cutoff)
                if ats == "lever":
                    return self._fetch_lever(client, slug, display, cutoff)
                if ats == "ashby":
                    return self._fetch_ashby(client, slug, display, cutoff)
                if ats == "workable":
                    return self._fetch_workable(client, slug, display, cutoff)
                if ats == "smartrecruiters":
                    return self._fetch_smartrecruiters(client, slug, display, cutoff)
                if ats == "recruitee":
                    return self._fetch_recruitee(client, slug, display, cutoff)
            except Exception as e:
                print(f"[ats:{ats}] {slug} error: {str(e)[:80]}")
            return []

        jobs: list[Job] = []
        # Un solo httpx.Client compartido reutiliza el contexto SSL y conexiones HTTP keep-alive
        # (en Windows evita recargar el almacen de certificados 200+ veces, bajando de >90s a ~8s).
        limits = httpx.Limits(max_connections=32, max_keepalive_connections=24)
        with httpx.Client(
            timeout=httpx.Timeout(8.0, connect=4.0),
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            limits=limits,
        ) as shared_client:
            with ThreadPoolExecutor(max_workers=24) as executor:
                for batch in executor.map(lambda c: _fetch_one(shared_client, c), companies):
                    jobs.extend(batch)
        return jobs

    # --- Greenhouse: 2 fases para velocidad 50x sin perder el JD completo.
    # 1) Listado ligero /boards/{slug}/jobs (sin ?content=true: ~20KB en vez de 10MB).
    # 2) Solo para las vacantes frescas (<=cutoff), trae el JD individual /jobs/{id}.
    def _fetch_greenhouse(self, client, slug, display, cutoff) -> list[Job]:
        r = client.get(GREENHOUSE_URL.format(slug=slug))
        if r.status_code != 200:
            return []
        fresh_items = []
        for item in r.json().get("jobs", []):
            posted = _to_dt(item.get("updated_at") or item.get("created_at"))
            if posted is None or posted < cutoff:
                continue
            url = item.get("absolute_url", "")
            if not url:
                continue
            fresh_items.append((item, posted, url))

        out: list[Job] = []
        for item, posted, url in fresh_items:
            job_id = item.get("id")
            content_raw = item.get("content") or ""
            # Traer JD completo individual solo si no vino y si es de las frescas (max 15 por empresa).
            if not content_raw and job_id and len(out) < 15:
                try:
                    detail = client.get(
                        GREENHOUSE_JOB_URL.format(slug=slug, job_id=job_id),
                        timeout=6,
                    )
                    if detail.status_code == 200:
                        content_raw = detail.json().get("content") or ""
                except Exception:
                    pass
            location = (item.get("location") or {}).get("name", "") or "Remoto"
            out.append(
                Job(
                    source=self.name,
                    external_id=f"gh-{slug}-{job_id}",
                    title=item.get("title", ""),
                    company=display,
                    location=location,
                    tags=[m.get("name", "") for m in (item.get("metadata") or []) if isinstance(m, dict)],
                    posted_at=posted,
                    apply_url=url,
                    description=_clean_html(content_raw),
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
            workplace = str(item.get("workplaceType") or "").lower()
            is_remote = workplace == "remote" or "remote" in location.lower()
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
                    remote=is_remote,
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
            loc_parts = []
            primary_loc = str(item.get("location") or "").strip()
            if primary_loc:
                loc_parts.append(primary_loc)
            for sec in (item.get("secondaryLocations") or []):
                sec_loc = str((sec or {}).get("location") or "").strip() if isinstance(sec, dict) else str(sec).strip()
                if sec_loc and sec_loc not in loc_parts:
                    loc_parts.append(sec_loc)
            location = ", ".join(loc_parts) or "Remoto"
            out.append(
                Job(
                    source=self.name,
                    external_id=f"ashby-{slug}-{item.get('id')}",
                    title=item.get("title", ""),
                    company=display,
                    location=location,
                    tags=[t for t in (item.get("department", ""), item.get("team", "")) if t],
                    posted_at=posted,
                    apply_url=url,
                    description=(item.get("descriptionPlain") or _clean_html(item.get("descriptionHtml") or ""))[:4500],
                    remote=bool(item.get("isRemote", True)) or "remote" in location.lower(),
                )
            )
        return out

    # --- Workable: {jobs: [{title, shortcode, telecommuting, url, published_on, country, locations}]}
    def _fetch_workable(self, client, slug, display, cutoff) -> list[Job]:
        r = client.get(WORKABLE_URL.format(slug=slug))
        if r.status_code != 200:
            return []
        out: list[Job] = []
        for item in (r.json().get("jobs") or []):
            posted = _to_dt(item.get("published_on") or item.get("created_at"))
            if posted is None or posted < cutoff:
                continue
            url = item.get("url") or item.get("shortlink") or item.get("application_url") or ""
            if not url:
                continue
            loc_parts = []
            if item.get("city"):
                loc_parts.append(str(item["city"]))
            if item.get("country"):
                loc_parts.append(str(item["country"]))
            for extra_loc in (item.get("locations") or []):
                if isinstance(extra_loc, dict) and extra_loc.get("country"):
                    c = str(extra_loc["country"])
                    if c not in loc_parts:
                        loc_parts.append(c)
            is_remote = bool(item.get("telecommuting"))
            location = ", ".join(loc_parts) if loc_parts else ("Remote" if is_remote else "")
            if is_remote and "remote" not in location.lower():
                location = f"Remote - {location}" if location else "Remote"
            tags = [
                str(t)
                for t in (
                    item.get("department"),
                    item.get("function"),
                    item.get("employment_type"),
                    item.get("experience"),
                )
                if t
            ]
            out.append(
                Job(
                    source=self.name,
                    external_id=f"workable-{slug}-{item.get('shortcode') or url}",
                    title=item.get("title", ""),
                    company=display,
                    location=location or "Remote",
                    tags=tags,
                    posted_at=posted,
                    apply_url=url,
                    description=f"{item.get('department', '')} {item.get('function', '')} {item.get('experience', '')}".strip(),
                    remote=is_remote,
                )
            )
        return out

    # --- SmartRecruiters: {content: [{id, name, releasedDate, location, function, experienceLevel}]}
    def _fetch_smartrecruiters(self, client, slug, display, cutoff) -> list[Job]:
        r = client.get(SMARTRECRUITERS_URL.format(slug=slug))
        if r.status_code != 200:
            return []
        out: list[Job] = []
        for item in (r.json().get("content") or []):
            posted = _to_dt(item.get("releasedDate"))
            if posted is None or posted < cutoff:
                continue
            job_id = item.get("id")
            if not job_id:
                continue
            url = f"https://jobs.smartrecruiters.com/{slug}/{job_id}"
            loc_obj = item.get("location") or {}
            city = loc_obj.get("city") or ""
            country = loc_obj.get("country") or ""
            is_remote = bool(loc_obj.get("remote")) or "remote" in f"{city} {item.get('name', '')}".lower()
            loc_parts = [p for p in (city, country.upper() if country else "") if p]
            location = ", ".join(loc_parts) or "Remote"
            if is_remote and "remote" not in location.lower():
                location = f"Remote - {location}"
            tags = [
                str(t)
                for t in (
                    (item.get("function") or {}).get("label"),
                    (item.get("experienceLevel") or {}).get("label"),
                    (item.get("typeOfEmployment") or {}).get("label"),
                )
                if t
            ]
            out.append(
                Job(
                    source=self.name,
                    external_id=f"sr-{slug}-{job_id}",
                    title=item.get("name", ""),
                    company=display,
                    location=location,
                    tags=tags,
                    posted_at=posted,
                    apply_url=url,
                    description=" ".join(tags),
                    remote=is_remote,
                )
            )
        return out

    # --- Recruitee: {offers: [{id, title, location, remote, careers_url, created_at, description, requirements, tags}]}
    def _fetch_recruitee(self, client, slug, display, cutoff) -> list[Job]:
        r = client.get(RECRUITEE_URL.format(slug=slug))
        if r.status_code != 200:
            return []
        out: list[Job] = []
        for item in (r.json().get("offers") or []):
            posted = _to_dt(item.get("published_at") or item.get("created_at"))
            if posted is None or posted < cutoff:
                continue
            url = item.get("careers_apply_url") or item.get("careers_url") or ""
            if not url:
                continue
            is_remote = bool(item.get("remote"))
            loc_raw = str(item.get("location") or "").strip()
            location = loc_raw or ("Worldwide" if is_remote else "")
            if is_remote and not loc_raw:
                location = "Worldwide"
            raw_desc = f"{item.get('description') or ''} {item.get('requirements') or ''}"
            tags = [str(t) for t in (item.get("tags") or []) if t]
            if item.get("department"):
                tags.append(str(item["department"]))
            out.append(
                Job(
                    source=self.name,
                    external_id=f"recruitee-{slug}-{item.get('id') or url}",
                    title=str(item.get("title") or "").strip(),
                    company=display,
                    location=location or "Worldwide",
                    tags=tags,
                    posted_at=posted,
                    apply_url=url,
                    description=_clean_html(raw_desc),
                    remote=is_remote or "remote" in location.lower(),
                )
            )
        return out
