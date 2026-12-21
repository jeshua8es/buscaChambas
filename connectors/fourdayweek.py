"""Conector para el feed RSS público de 4 Day Week (4dayweek.io/feed).

Incluye vacantes remotas de empresas tech de EE. UU. y globales con semana laboral de 4 días.
"""
from datetime import datetime, timedelta, timezone

import feedparser

from connectors.base import BaseConnector, Job

RSS_URL = "https://4dayweek.io/feed"


class FourDayWeekConnector(BaseConnector):
    """Lee el feed RSS de vacantes remotas de 4dayweek.io."""

    name = "4dayweek"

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
                if " at " in raw_title:
                    title, company = raw_title.rsplit(" at ", 1)
                    title = title.strip()
                    company = company.strip() or "Empresa 4DayWeek"
                else:
                    title, company = raw_title, "Empresa 4DayWeek"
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
                        location="Remote Worldwide",
                        tags=["remote", "4-day-week"],
                        posted_at=posted_at,
                        apply_url=apply_url,
                        description=description,
                        remote=True,
                    )
                )
        except Exception as error:
            print(f"[4dayweek] error leyendo RSS: {error}")

        return jobs

    @staticmethod
    def _parse_struct_time(struct_time) -> datetime | None:
        if struct_time is None:
            return None
        try:
            return datetime(*struct_time[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None
