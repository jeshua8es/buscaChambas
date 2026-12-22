"""Conector para 'Ask HN: Who is hiring?' (Y Combinator / Hacker News via Algolia API).

Extrae vacantes remotas publicadas directamente por founders y CTOs de startups YC,
EE. UU., Europa, Canadá y globales, sin intermediarios ni paywalls.
"""
import html
import re
from datetime import datetime, timedelta, timezone

import httpx
from bs4 import BeautifulSoup

from connectors.base import BaseConnector, Job

ALGOLIA_SEARCH = "https://hn.algolia.com/api/v1/search_by_date"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"

_URL_RE = re.compile(r"https?://[^\s<>\"')]+")
_ATS_PREF = ("greenhouse.io", "ashbyhq.com", "lever.co", "workable.com", "ycombinator.com", "jobs.", "careers.", "/careers", "/jobs", "apply")
_REMOTE_RE = re.compile(r"\b(remote|worldwide|global|anywhere|latam|americas|distributed|gmt-5|est|cet)\b", re.I)
_US_ONLY_RE = re.compile(r"\b(us\s*only|usa\s*only|u\.s\.\s*only|onsite\s*only|in-person\s*only|no\s*remote)\b", re.I)


class HNHiringConnector(BaseConnector):
    """Lee el hilo mensual más reciente de 'Ask HN: Who is hiring?' (startups directas)."""

    name = "hn_hiring"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        # El hilo mensual recibe posts nuevos todo el mes; en ventana 24h ampliamos a 7 días
        # para capturar startups recientes que aún están entrevistando activamente.
        effective_hours = max(hours, 168)
        cutoff = self.now_utc() - timedelta(hours=effective_hours)
        jobs: list[Job] = []

        try:
            with httpx.Client(timeout=15, headers={"User-Agent": USER_AGENT}) as client:
                r = client.get(
                    ALGOLIA_SEARCH,
                    params={"tags": "story,author_whoishiring", "hitsPerPage": 5},
                )
                r.raise_for_status()
                story_id = None
                for hit in r.json().get("hits", []):
                    title = str(hit.get("title") or "").lower()
                    if "who is hiring" in title:
                        story_id = hit.get("objectID")
                        break
                if not story_id:
                    return []

                r2 = client.get(
                    ALGOLIA_SEARCH,
                    params={"tags": f"comment,story_{story_id}", "hitsPerPage": 150},
                )
                r2.raise_for_status()
                for item in r2.json().get("hits", []):
                    # Solo comentarios top-level (ofertas reales, no respuestas)
                    if str(item.get("parent_id")) != str(story_id):
                        continue
                    posted_at = self._parse_iso(item.get("created_at"))
                    if posted_at is None or posted_at < cutoff:
                        continue

                    raw_html = item.get("comment_text") or ""
                    text = BeautifulSoup(html.unescape(raw_html), "html.parser").get_text("\n", strip=True)
                    if len(text) < 40:
                        continue
                    if not _REMOTE_RE.search(text) or _US_ONLY_RE.search(text):
                        continue

                    first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
                    parts = [p.strip() for p in first_line.split("|") if p.strip()]
                    company = parts[0][:65] if parts else f"YC Startup ({item.get('author', 'HN')})"
                    role_guess = "Software / Product Engineer (Remote)"
                    for p in parts[1:]:
                        if any(k in p.lower() for k in ("engineer", "developer", "lead", "architect", "full", "stack", "python", "ai", "product", "backend", "frontend", "shopify", "data")):
                            role_guess = p[:100]
                            break
                    if role_guess == "Software / Product Engineer (Remote)" and len(parts) >= 2:
                        role_guess = parts[1][:100]

                    urls = [u.rstrip(".,;:)") for u in _URL_RE.findall(text)]
                    preferred = [u for u in urls if any(tok in u.lower() for tok in _ATS_PREF)]
                    hn_url = f"https://news.ycombinator.com/item?id={item.get('objectID')}"
                    apply_url = preferred[0] if preferred else (urls[0] if urls else hn_url)

                    salary = None
                    m_sal = re.search(r"(\$\d{2,3}[kK](?:\s*[-–]\s*\$?\d{2,3}[kK])?|\$\d{1,3},\d{3}(?:\s*[-–]\s*\$?\d{1,3},\d{3})?)", text)
                    if m_sal:
                        salary = m_sal.group(1)

                    jobs.append(
                        Job(
                            source=self.name,
                            external_id=str(item.get("objectID")),
                            title=role_guess,
                            company=company,
                            location="Remote (Global / YC HN)",
                            tags=["Y Combinator", "Startup", "Remote", "Direct"],
                            posted_at=posted_at,
                            apply_url=apply_url,
                            description=text[:4000],
                            salary=salary,
                            remote=True,
                        )
                    )
        except Exception as e:
            print(f"[hn_hiring] error: {str(e)[:120]}")
        return jobs

    @staticmethod
    def _parse_iso(val: str | None) -> datetime | None:
        if not val:
            return None
        try:
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
