"""Conector para vacantes de empleo remoto en repositorios de GitHub (Issues públicas).

GitHub alberga comunidades de desarrolladores masivas en LatAm que publican vacantes
diariamente en repositorios de empleo abiertos (frontendbr/vagas, backend-br/vagas,
react-brasil/vagas, etc.). Muchas de estas ofertas son remotas para toda Latinoamérica
y modalidades PJ (freelance/contrato) o contratación directa internacional.
"""
import os
import re
from datetime import datetime, timedelta, timezone

import httpx

from connectors.base import BaseConnector, Job

USER_AGENT = "Job-Latam-Finder/2.0 (Job Aggregator; +https://github.com)"

REPOSITORIES = (
    ("frontendbr/vagas", "Frontend"),
    ("backend-br/vagas", "Backend"),
    ("react-brasil/vagas", "React"),
    ("vuejs-br/vagas", "Vue"),
    ("phpdevbr/vagas", "PHP"),
    ("qa-brasil/vagas", "QA"),
    ("androiddevbr/vagas", "Mobile"),
    ("flutterbr/vagas", "Flutter"),
)


class GitHubJobsConnector(BaseConnector):
    """Extrae vacantes de repositorios especializados de empleo remoto en GitHub."""

    name = "github"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        cutoff = self.now_utc() - timedelta(hours=hours)
        jobs: list[Job] = []
        seen_ids: set[str] = set()

        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github.v3+json",
        }
        github_token = os.environ.get("GITHUB_TOKEN", "").strip()
        if github_token:
            headers["Authorization"] = f"Bearer {github_token}"

        with httpx.Client(timeout=12, headers=headers) as client:
            for repo, category in REPOSITORIES:
                url = f"https://api.github.com/repos/{repo}/issues"
                try:
                    response = client.get(
                        url,
                        params={"state": "open", "sort": "created", "direction": "desc", "per_page": 30},
                    )
                    if response.status_code == 403:
                        print(f"[github] rate-limit alcanzado en API anónima de GitHub para '{repo}'.")
                        break
                    if response.status_code != 200:
                        continue

                    issues = response.json()
                    if not isinstance(issues, list):
                        continue

                    for issue in issues:
                        # Excluir pull requests que GitHub a veces lista como issues
                        if "pull_request" in issue:
                            continue

                        job = self._parse_issue(issue, repo, category, cutoff, seen_ids)
                        if job:
                            jobs.append(job)

                except Exception as error:
                    print(f"[github] error en '{repo}': {str(error)[:80]}")

        return jobs

    def _parse_issue(
        self,
        issue: dict,
        repo: str,
        category: str,
        cutoff: datetime,
        seen_ids: set[str],
    ) -> Job | None:
        issue_id = str(issue.get("id") or "")
        html_url = issue.get("html_url") or ""
        unique_key = issue_id or html_url
        if not unique_key or unique_key in seen_ids:
            return None

        raw_created = issue.get("created_at")
        if not raw_created:
            return None
        try:
            posted_at = datetime.fromisoformat(raw_created.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return None

        if posted_at < cutoff:
            return None

        raw_title = issue.get("title") or ""
        labels = [
            label.get("name", "")
            for label in issue.get("labels", [])
            if isinstance(label, dict) and label.get("name")
        ]
        label_text = " ".join(labels).casefold()
        title_lower = raw_title.casefold()

        # Descartar solo si es explícitamente presencial e incompatible con remoto
        is_presencial_only = (
            ("presencial" in label_text or "alocado" in label_text)
            and ("remoto" not in label_text and "remote" not in label_text and "hibrido" not in label_text)
        )
        if is_presencial_only:
            return None

        # Limpieza de título y extracción de empresa
        title = raw_title
        company = "Empresa en GitHub"

        # Detectar patrones como "na Empresa", "@ Empresa", "at Empresa", "[Empresa]"
        match_na = re.search(r"\s+(?:na|no|at|@)\s+([A-Za-z0-9\s._-]+)$", raw_title, re.IGNORECASE)
        if match_na:
            company = match_na.group(1).strip()
            title = raw_title[: match_na.start()].strip()
        else:
            match_prefix = re.match(r"^\[([^\]]+)\]\s*(.*)", raw_title)
            if match_prefix:
                bracket_content = match_prefix.group(1).strip()
                rest = match_prefix.group(2).strip()
                if "remoto" in bracket_content.casefold() or "remote" in bracket_content.casefold():
                    title = rest or raw_title
                else:
                    company = bracket_content
                    title = rest or raw_title

        # Enlace de postulación directo o enlace al Issue de GitHub
        body = issue.get("body") or ""
        apply_url = html_url
        # Buscar enlace o email de postulación dentro del body
        apply_link_match = re.search(r"https?://(?:forms\.gle|bit\.ly|t\.co|[a-zA-Z0-9.-]+\.(?:com|org|io|dev|app|co|tech|net)/apply[^\s\)\"\>]*|[a-zA-Z0-9.-]+\.bamboohr\.com[^\s\)\"\>]*|[a-zA-Z0-9.-]+\.greenhouse\.io[^\s\)\"\>]*|[a-zA-Z0-9.-]+\.lever\.co[^\s\)\"\>]*)", body, re.IGNORECASE)
        if apply_link_match:
            apply_url = apply_link_match.group(0).rstrip(".)")

        # Modalidad: si tiene tag PJ o Freelance
        job_type = "freelance" if any(k in label_text for k in ("pj", "freelance", "contrato", "contract")) else "full-time"

        seen_ids.add(unique_key)
        tags = [category, "GitHub"] + labels[:4]

        return Job(
            source=self.name,
            external_id=unique_key,
            title=title or raw_title,
            company=company,
            location="LatAm (Remoto)",
            tags=tags,
            posted_at=posted_at,
            apply_url=apply_url,
            description=body[:600] if body else "",
            job_type=job_type,
            remote=True,
        )
