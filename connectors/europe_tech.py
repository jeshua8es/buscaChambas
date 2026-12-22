"""Conector para feeds XML públicos de tecnología en Europa (GermanTechJobs & SwissDevJobs).

Filtra estrictamente vacantes 100% remotas / internacionales abiertas a talento remoto,
incluyendo salarios transparentes en EUR/CHF y aplicación directa sin paywalls.
"""
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import httpx
from bs4 import BeautifulSoup

from connectors.base import BaseConnector, Job

FEEDS = (
    ("germantechjobs", "https://germantechjobs.de/job_feed.xml", "Europe / Germany (Remote)"),
    ("swissdevjobs", "https://swissdevjobs.ch/job_feed.xml", "Europe / Switzerland (Remote)"),
)
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"

_FULL_REMOTE_RE = re.compile(
    r"\b(100%\s*remote|fully\s*remote|full\s*remote|remote\s*anywhere|remote\s*worldwide|remote-first|work\s*from\s*anywhere|global\s*remote)\b",
    re.I,
)
_ONSITE_RE = re.compile(r"\b(onsite\s*only|no\s*remote|must\s*be\s*located\s*in\s*(germany|switzerland)|german\s*required|deutsch\s*flie)\b", re.I)


class EuropeTechConnector(BaseConnector):
    """Consulta vacantes tech 100% remotas en Europa (Alemania y Suiza) con salarios EUR/CHF."""

    name = "europe_tech"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        # Los feeds XML europeos se actualizan diariamente/semanalmente; ventana mínima 72h.
        effective_hours = max(hours, 72)
        cutoff = self.now_utc() - timedelta(hours=effective_hours)
        jobs: list[Job] = []
        seen: set[str] = set()

        with httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
            for feed_key, url, default_loc in FEEDS:
                try:
                    resp = client.get(url)
                    if resp.status_code != 200 or not resp.text.strip().startswith("<"):
                        continue
                    root = ET.fromstring(resp.text)
                    for el in root.findall("job"):
                        ext_id = f"{feed_key}:{(el.findtext('id') or '').strip()}"
                        if not ext_id or ext_id in seen:
                            continue

                        posted_at = self._parse_pubdate(el.findtext("pubdate"))
                        if posted_at is None or posted_at < cutoff:
                            continue

                        title = (el.findtext("title") or el.findtext("name") or "").strip()
                        company = (el.findtext("company") or el.findtext("company-name") or "Europe Tech").strip()
                        apply_url = (el.findtext("apply_url") or el.findtext("link") or el.findtext("url") or "").strip()
                        raw_desc = el.findtext("description") or ""
                        clean_desc = BeautifulSoup(raw_desc, "html.parser").get_text(" ", strip=True)
                        loc_raw = (el.findtext("location") or default_loc).strip()
                        haystack = f"{title} {loc_raw} {clean_desc}"

                        if not title or not apply_url:
                            continue
                        if not _FULL_REMOTE_RE.search(haystack) or _ONSITE_RE.search(haystack):
                            continue

                        seen.add(ext_id)
                        salary = (el.findtext("salary") or "").strip() or None
                        jobs.append(
                            Job(
                                source=self.name,
                                external_id=ext_id,
                                title=title,
                                company=company,
                                location=f"{default_loc} ({loc_raw})",
                                tags=["Europe", "Remote", "Worldwide", feed_key],
                                posted_at=posted_at,
                                apply_url=apply_url,
                                description=clean_desc[:3500],
                                salary=salary,
                                remote=True,
                            )
                        )
                except Exception as e:
                    print(f"[europe_tech:{feed_key}] error: {str(e)[:100]}")
        return jobs

    @staticmethod
    def _parse_pubdate(val: str | None) -> datetime | None:
        if not val:
            return None
        s = val.strip()
        for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
            try:
                return datetime.strptime(s[:19], fmt).replace(hour=12, tzinfo=timezone.utc)
            except ValueError:
                continue
        return None
