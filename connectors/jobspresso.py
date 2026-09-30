"""Conector para el feed RSS público de Jobspresso (jobspresso.co)."""
from datetime import datetime, timedelta, timezone

import feedparser

from connectors.base import BaseConnector, Job

RSS_URL = "https://jobspresso.co/?feed=job_feed"


class JobspressoConnector(BaseConnector):
    """El feed expone campos estructurados: job_listing_company y job_listing_location."""

    name = "jobspresso"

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

                title = getattr(entry, "title", "") or "Vacante sin título"
                company = entry.get("job_listing_company") or "Desconocido"
                location = entry.get("job_listing_location") or "Remoto"
                tags = []
                job_type = entry.get("job_listing_job_type")
                if job_type:
                    tags.append(str(job_type))

                jobs.append(
                    Job(
                        source=self.name,
                        external_id=getattr(entry, "id", apply_url),
                        title=title,
                        company=company,
                        location=location,
                        tags=tags,
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=getattr(entry, "summary", "") or "",
                    )
                )

            return jobs
        except Exception as error:
            print(f"[jobspresso] error: {error}")
            return []

    @staticmethod
    def _parse_struct_time(struct_time):
        if struct_time is None:
            return None
        try:
            return datetime(*struct_time[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None
