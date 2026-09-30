"""Conector para el feed RSS público de NoDesk (nodesk.co/remote-jobs)."""
from datetime import datetime, timedelta, timezone

import feedparser

from connectors.base import BaseConnector, Job

RSS_URL = "https://nodesk.co/remote-jobs/index.xml"


class NoDeskConnector(BaseConnector):
    """El título de cada entrada viene en formato 'Puesto at Empresa'."""

    name = "nodesk"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        try:
            feed = feedparser.parse(RSS_URL)
            cutoff = self.now_utc() - timedelta(hours=hours)
            jobs: list[Job] = []

            for entry in feed.entries:
                posted_at = self._parse_struct_time(getattr(entry, "published_parsed", None))
                if posted_at is None or posted_at < cutoff:
                    continue

                apply_url = getattr(entry, "link", "")
                if not apply_url:
                    continue

                raw_title = getattr(entry, "title", "")
                if " at " in raw_title:
                    title, company = raw_title.rsplit(" at ", 1)
                    title, company = title.strip(), company.strip()
                else:
                    title, company = raw_title.strip(), "Desconocido"

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=getattr(entry, "id", apply_url),
                        title=title,
                        company=company,
                        location="Remoto",
                        tags=[],
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=getattr(entry, "summary", "") or "",
                    )
                )

            return jobs
        except Exception as error:
            print(f"[nodesk] error: {error}")
            return []

    @staticmethod
    def _parse_struct_time(struct_time):
        if struct_time is None:
            return None
        try:
            return datetime(*struct_time[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None
