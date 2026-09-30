"""Conector para el feed RSS publico de AI Dev Jobs."""
import re
from datetime import datetime, timedelta, timezone

import feedparser

from connectors.base import BaseConnector, Job

RSS_URL = "https://aidevboard.com/feed.xml"


class AIDevBoardConnector(BaseConnector):
    """Obtiene empleos de IA y software conservando ubicacion y modalidad."""

    name = "aidevboard"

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

                raw_title = getattr(entry, "title", "").strip()
                title, company = self._parse_title(raw_title)
                description = getattr(entry, "summary", "") or ""
                location, remote = self._parse_location_and_mode(description)
                tags = self._parse_tags(entry)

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
                        description=description,
                        salary=self._parse_salary(description),
                        job_type="empleo",
                        remote=remote,
                    )
                )

            return jobs
        except Exception as error:
            print(f"[aidevboard] error: {error}")
            return []

    @staticmethod
    def _parse_title(raw_title: str) -> tuple[str, str]:
        title_without_salary = re.sub(r"\s*\([^)]*\$[^)]*\)\s*$", "", raw_title).strip()
        if " at " not in title_without_salary:
            return title_without_salary, "Empresa AI Dev Jobs"
        title, company = title_without_salary.rsplit(" at ", 1)
        return title.strip(), company.strip()

    @staticmethod
    def _parse_location_and_mode(description: str) -> tuple[str, bool]:
        parts = [part.strip() for part in re.split(r"\s*[·\u00b7]\s*", description)]
        location = parts[1] if len(parts) > 1 else "No especificada"
        mode = parts[3].lower() if len(parts) > 3 else ""
        return location, mode == "remote"

    @staticmethod
    def _parse_salary(description: str) -> str | None:
        parts = [part.strip() for part in re.split(r"\s*[·\u00b7]\s*", description)]
        return parts[4] if len(parts) > 4 and "$" in parts[4] else None

    @staticmethod
    def _parse_tags(entry) -> list[str]:
        tags = []
        for tag in getattr(entry, "tags", []):
            term = tag.get("term", "")
            tags.extend(part.strip() for part in term.split(",") if part.strip())
        return tags

    @staticmethod
    def _parse_struct_time(struct_time):
        if struct_time is None:
            return None
        try:
            return datetime(*struct_time[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None