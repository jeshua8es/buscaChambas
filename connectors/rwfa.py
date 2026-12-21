"""Conector para el feed RSS público de Real Work From Anywhere (realworkfromanywhere.com).

Todas las vacantes publicadas en RWFA son 100% Work-From-Anywhere (sin restricción de país),
con fuerte presencia de startups y empresas de EE. UU. contratando talento global/LATAM.
"""
from datetime import datetime, timedelta, timezone

import feedparser

from connectors.base import BaseConnector, Job

RSS_URL = "https://www.realworkfromanywhere.com/rss.xml"


class RealWorkFromAnywhereConnector(BaseConnector):
    """Lee el feed RSS de vacantes 100% remotas sin restricción geográfica."""

    name = "rwfa"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        cutoff = self.now_utc() - timedelta(hours=hours)
        jobs: list[Job] = []
        seen: set[str] = set()

        try:
            feed = feedparser.parse(RSS_URL)
            for entry in feed.entries:
                apply_url = getattr(entry, "link", "").strip()
                external_id = getattr(entry, "id", apply_url).strip()
                if not apply_url or external_id in seen:
                    continue

                posted_at = self._parse_struct_time(getattr(entry, "published_parsed", None))
                if posted_at is None or posted_at < cutoff:
                    continue

                raw_title = getattr(entry, "title", "").strip()
                title, company = self._split_title_company(raw_title)
                if not title:
                    continue

                description = getattr(entry, "summary", "") or ""
                seen.add(external_id)
                jobs.append(
                    Job(
                        source=self.name,
                        external_id=external_id,
                        title=title,
                        company=company,
                        location="Work From Anywhere (Worldwide / LATAM)",
                        tags=["worldwide", "anywhere", "remote"],
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=description,
                        remote=True,
                    )
                )
        except Exception as error:
            print(f"[rwfa] error leyendo RSS: {error}")

        return jobs

    @staticmethod
    def _split_title_company(raw_title: str) -> tuple[str, str]:
        if " at " in raw_title:
            title, company = raw_title.rsplit(" at ", 1)
            return title.strip(), company.strip() or "Empresa RWFA"
        if " - " in raw_title:
            title, company = raw_title.rsplit(" - ", 1)
            return title.strip(), company.strip() or "Empresa RWFA"
        return raw_title, "Empresa RWFA"

    @staticmethod
    def _parse_struct_time(struct_time) -> datetime | None:
        if struct_time is None:
            return None
        try:
            return datetime(*struct_time[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None
