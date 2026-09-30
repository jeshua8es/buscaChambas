"""Importa sugerencias personalizadas de Torre.ai desde URLs que el usuario pega.

Las sugerencias que Torre envia (correo / notificaciones / feed personalizado) NO tienen
API publica sin login: `torre.ai/api/opportunities` responde 401 "authentication required".
Lo que SI es publico es la pagina de cada oportunidad:

    https://torre.ai/jobs/{id}   ->  redirige a /post/{id}-{slug}

Esa pagina incluye un JSON-LD tipo schema.org/JobPosting con titulo, empresa, fecha, salario,
descripcion y paises elegibles. Este modulo resuelve cada URL y extrae esos datos sin iniciar
sesion y sin enviar postulaciones.

Formato de `torre_sugerencias.txt` (una URL por linea; se ignoran vacias y lineas que
empiezan con `#`). Acepta cualquiera de estas formas:

    https://torre.ai/jobs/2W1y6pDW
    https://torre.ai/post/2W1y6pDW-torreai-tech-entrepreneur-in-residence-4-months
    https://torre.ai/oportunidad/torreai-tech-entrepreneur-in-residence-4-months
"""
import html
import json
import os
import re
from datetime import datetime, timezone

import httpx

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FILE = os.path.join(BASE_DIR, "torre_sugerencias.txt")

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"

_LATAM_KEYWORDS = (
    "colombia", "latam", "latin america", "latinoamerica", "latinoamérica",
    "south america", "sudamerica", "sudamérica", "américa latina", "america latina",
    "worldwide", "anywhere", "remote from latin america", "global",
)


def read_urls(path: str | None = None) -> list[str]:
    """Lee las URLs de sugerencias desde el archivo (ignora comentarios y vacias)."""
    file_path = path or DEFAULT_FILE
    if not os.path.isfile(file_path):
        return []
    urls = []
    with open(file_path, "r", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            urls.append(line)
    return urls


def _strip_html(text: str) -> str:
    """Quita etiquetas HTML y decodifica entidades para obtener texto plano."""
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(re.sub(r"\s+", " ", cleaned)).strip()


def _parse_date(value: str | None):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (OSError, TypeError, ValueError):
        return None


def _jobposting_from_html(response_text: str) -> dict | None:
    """Extrae el primer bloque JSON-LD JobPosting de la pagina publica de Torre."""
    blocks = re.findall(
        r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
        response_text,
        re.S,
    )
    for block in blocks:
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("@type") == "JobPosting":
            return data
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and item.get("@type") == "JobPosting":
                    return item
    return None


def fetch_opportunity(url: str) -> dict | None:
    """Resuelve una URL de oportunidad de Torre y devuelve una fila unificada para el reporte."""
    try:
        response = httpx.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=20,
            follow_redirects=True,
        )
        if response.status_code != 200:
            return None
        data = _jobposting_from_html(response.text)
        if not data:
            return None

        title = data.get("title") or "Oportunidad en Torre"
        organization = data.get("hiringOrganization") or {}
        company = organization.get("name") or "Empresa en Torre"
        description = _strip_html(data.get("description") or "")
        posted_at = _parse_date(data.get("datePosted"))
        job_location_type = str(data.get("jobLocationType") or "").upper()

        applicant = data.get("applicantLocationRequirements") or []
        countries = {
            str(country.get("name") or "").strip().lower()
            for country in applicant
            if country.get("name")
        }

        # Una sugerencia es remota si Torre la marca TELECOMMUTE o el texto dice "remote".
        text = f"{title} {description}".lower()
        is_remote = job_location_type == "TELECOMMUTE" or "remote" in text
        if not is_remote:
            return None

        haystack = f"{title} {description} {' '.join(sorted(countries))}".lower()
        is_colombia_eligible = (
            "colombia" in countries
            or not countries
            or any(keyword in haystack for keyword in _LATAM_KEYWORDS)
        )

        # Torre publica casi todo en ingles; se marca bilingue si el texto lo sugiere.
        is_bilingual = any(
            keyword in f"{title} {description}".lower()
            for keyword in ("english", "bilingüe", "bilingual", "spanish", "español")
        )

        final_url = str(response.url)
        return {
            "priority": "yellow",
            "priority_label": "Torre sugerida",
            "channel": "Empleo",
            "company": company,
            "source": "Torre (sugerida)",
            "title": title,
            "score": 90.0,
            "is_colombia_eligible": is_colombia_eligible,
            "is_bilingual": is_bilingual,
            "language_label": "Inglés" if is_bilingual else "No detectado",
            "filter_label": "Sugerencia personalizada de Torre.ai",
            "posted_at": posted_at,
            "apply_url": final_url,
        }
    except Exception:
        return None


def load_suggestions(path: str | None = None) -> list[dict]:
    """Devuelve las filas unificadas de sugerencias de Torre (una por URL resuelta)."""
    rows = []
    seen = set()
    for url in read_urls(path):
        if url in seen:
            continue
        seen.add(url)
        row = fetch_opportunity(url)
        if row:
            rows.append(row)
    return rows


if __name__ == "__main__":
    rows = load_suggestions()
    print(f"[torre-sugerencias] {len(rows)} sugerencias resueltas")
    for row in rows:
        print(f"  - {row['title']} | {row['company']} | {row['apply_url']}")