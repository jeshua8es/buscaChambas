"""Conector para los feeds RSS públicos de We Work Remotely."""
from datetime import datetime, timedelta, timezone

import feedparser

from connectors.base import BaseConnector, Job

RSS_FEEDS = (
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
    "https://weworkremotely.com/categories/remote-sales-and-marketing-jobs.rss",
)


class WWRConnector(BaseConnector):
    """Consulta múltiples feeds RSS de We Work Remotely para maximizar volumen."""

    name = "wwr"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        cutoff = self.now_utc() - timedelta(hours=hours)
        jobs: list[Job] = []
        seen_ids: set[str] = set()

        for feed_url in RSS_FEEDS:
            try:
                feed = feedparser.parse(feed_url)
                for entry in feed.entries:
                    apply_url = getattr(entry, "link", "").strip()
                    external_id = getattr(entry, "id", apply_url).strip()
                    if not apply_url or external_id in seen_ids:
                        continue

                    posted_at = self._parse_struct_time(getattr(entry, "published_parsed", None))
                    if posted_at is None or posted_at < cutoff:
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

                    seen_ids.add(external_id)
                    jobs.append(
                        Job(
                            source=self.name,
                            external_id=external_id,
                            title=title,
                            company=company,
                            location="Remoto Worldwide",
                            tags=[t for t in tags if t],
                            posted_at=posted_at,
                            apply_url=apply_url,
                            description=description,
                            remote=True,
                        )
                    )
            except Exception as e:
                print(f"[wwr] error en {feed_url.split('/')[-1]}: {e}")

        return jobs

    @staticmethod
    def _parse_struct_time(struct_time):
        if struct_time is None:
            return None
        try:
            return datetime(*struct_time[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None
