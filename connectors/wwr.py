"""Conector para el feed RSS público de We Work Remotely (categoría programación)."""
from datetime import datetime, timedelta, timezone

import feedparser

from connectors.base import BaseConnector, Job

RSS_URL = "https://weworkremotely.com/categories/remote-programming-jobs.rss"


class WWRConnector(BaseConnector):
    """El título de cada entrada viene en formato 'Empresa: Puesto'."""

    name = "wwr"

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
                if ":" in raw_title:
                    company, title = raw_title.split(":", 1)
                    company = company.strip()
                    title = title.strip()
                else:
                    company, title = "Desconocido", raw_title.strip()

                description = getattr(entry, "summary", "") or ""
                tags = [tag.get("term", "") for tag in getattr(entry, "tags", [])] if hasattr(entry, "tags") else []

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=getattr(entry, "id", apply_url),
                        title=title,
                        company=company,
                        location="Remoto",
                        tags=[t for t in tags if t],
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=description,
                    )
                )

            return jobs
        except Exception as e:
            print(f"[wwr] error: {e}")
            return []

    @staticmethod
    def _parse_struct_time(struct_time):
        if struct_time is None:
            return None
        try:
            return datetime(*struct_time[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None
