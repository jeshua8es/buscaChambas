"""Descubrimiento seguro y persistente de plataformas de empleo.

Las plataformas descubiertas quedan como candidatas manuales. Este modulo nunca
inicia sesion, envia postulaciones ni activa conectores automaticamente.
"""
import re
import sqlite3
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

BASE_DIR = os.path.dirname(__file__)
CATALOG_DB_PATH = os.path.join(BASE_DIR, "platform_catalog.db")
DISCOVERY_TIMEOUT_SECONDS = 30
USER_AGENT = "job-latam-finder-platform-discovery/1.0"

# Directorios y listados publicos que enlazan bolsas de trabajo. Se consultan
# como indices, no como fuentes de postulacion ni como origen de codigo.
DISCOVERY_SOURCES = (
    # Indices curados (listan muchas bolsas remotas/freelance a la vez).
    ("https://github.com/lukasz-madon/awesome-remote-job", "employment"),
    ("https://github.com/remoteintech/remote-jobs", "employment"),
    # Directorios remotos con muchos enlaces salientes.
    ("https://remoteok.com/", "employment"),
    ("https://nodesk.co/remote-jobs/", "employment"),
    ("https://remote.co/remote-jobs/", "employment"),
    ("https://remotive.com/", "employment"),
    ("https://himalayas.app/", "employment"),
    ("https://jobspresso.co/", "employment"),
    ("https://workingnomads.com/", "employment"),
    # Freelance.
    ("https://www.upwork.com/", "freelance"),
    ("https://www.workana.com/", "freelance"),
    ("https://www.freelancer.com/", "freelance"),
    ("https://www.peopleperhour.com/", "freelance"),
    ("https://www.truelancer.com/", "freelance"),
    ("https://www.freelancermap.com/", "freelance"),
    ("https://contra.com/", "freelance"),
    # LATAM.
    ("https://www.getonbrd.com/", "employment"),
    ("https://torre.ai/", "employment"),
)

NAME_HINTS = (
    "job", "jobs", "career", "careers", "work", "remote", "freelance",
    "hire", "talent", "empleo", "trabajo", "chamba", "project", "gig",
)
KNOWN_PLATFORM_NAMES = {
    "github.com": "GitHub Careers",
    "linkedin.com": "LinkedIn Jobs",
    "indeed.com": "Indeed",
    "upwork.com": "Upwork",
    "workana.com": "Workana",
}
BLOCKED_HOSTS = {"github.com", "www.github.com", "remoteok.com", "www.remoteok.com", "weworkremotely.com"}

# Etiquetas genericas que corresponden a enlaces internos de un sitio, no a una
# plataforma nueva. Se descartan para reducir el ruido del descubrimiento.
GENERIC_LABELS = {
    "about", "app", "apply", "blog", "home", "careers", "career", "jobs", "job",
    "company", "contact", "help", "login", "signup", "sign up", "register",
    "pricing", "product", "products", "support", "terms", "privacy", "news",
    "docs", "documentation", "api", "status", "download", "resources", "community",
    "security", "customers", "enterprise", "solutions", "features", "team",
}
# Subdominios que casi siempre son paginas internas (no la plataforma en si).
INTERNAL_SUBDOMAINS = {
    "about", "app", "apply", "blog", "careers", "career", "jobs", "job", "help",
    "support", "status", "docs", "api", "www2", "go", "get", "my", "login", "signin",
    "register", "info", "static", "assets", "cdn", "mail", "email", "news",
}


def _connection() -> sqlite3.Connection:
    connection = sqlite3.connect(CATALOG_DB_PATH, timeout=5)
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS discovered_platforms (
            domain TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            url TEXT NOT NULL,
            category TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'candidate',
            discovered_from TEXT NOT NULL,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS catalog_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    connection.commit()
    return connection


def _get_meta(key: str) -> str | None:
    connection = _connection()
    row = connection.execute("SELECT value FROM catalog_meta WHERE key = ?", (key,)).fetchone()
    connection.close()
    return row[0] if row else None


def _set_meta(key: str, value: str) -> None:
    connection = _connection()
    connection.execute(
        "INSERT INTO catalog_meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    connection.commit()
    connection.close()


# Al iniciar el software se refresca el catalogo, pero no mas seguido que este
# intervalo para no ralentizar cada arranque ni golpear las fuentes repetidamente.
CATALOG_TTL_SECONDS = int(os.environ.get("MINILOAN_CATALOG_TTL_SECONDS", str(12 * 3600)))


def refresh_if_stale(max_seconds: int = DISCOVERY_TIMEOUT_SECONDS) -> dict:
    """Refresca el catalogo de plataformas solo si paso el TTL desde la ultima vez.

    Pensado para llamarse al INICIALIZAR el software: coteja las fuentes conocidas,
    detecta bolsas nuevas y actualiza la lista sin repetir en cada arranque seguido.
    """
    last = _get_meta("last_refresh")
    if last:
        try:
            last_dt = datetime.fromisoformat(last)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            age = (datetime.now(timezone.utc) - last_dt).total_seconds()
            if age < CATALOG_TTL_SECONDS:
                print(f"[catalogo] reciente (hace {age / 3600:.1f} h); se omite la busqueda de fuentes nuevas")
                return {"skipped": True, "age_seconds": age}
        except ValueError:
            pass
    result = refresh_catalog(max_seconds=max_seconds)
    _set_meta("last_refresh", datetime.now(timezone.utc).isoformat())
    return result


def canonical_domain(url: str) -> str | None:
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None
    domain = parsed.hostname.lower().rstrip(".")
    if domain.startswith("www."):
        domain = domain[4:]
    if domain in {"localhost", "127.0.0.1", "0.0.0.0"} or "." not in domain:
        return None
    return domain


def _candidate_from_link(href: str, source_url: str, category: str) -> tuple | None:
    absolute_url = urljoin(source_url, href)
    domain = canonical_domain(absolute_url)
    if not domain or domain in BLOCKED_HOSTS:
        return None

    # Descartar subdominios internos (about., app., apply., blog., careers., etc.).
    subdomain = domain.split(".", 1)[0] if domain.count(".") >= 2 else ""
    if subdomain in INTERNAL_SUBDOMAINS:
        return None

    parsed = urlparse(absolute_url)
    if parsed.path.startswith(("/search", "/jobs", "/job/")) and domain in {"linkedin.com", "indeed.com", "upwork.com"}:
        return None

    # Nombre: usar el conocido, o derivar del dominio base (no del subdominio interno).
    if domain in KNOWN_PLATFORM_NAMES:
        label = KNOWN_PLATFORM_NAMES[domain]
    else:
        base = domain.split(".")
        # "algo.co.uk" -> usar la parte principal; "empresa.com" -> "Empresa".
        core = base[0] if len(base) <= 2 else base[-3] if len(base) >= 3 else base[0]
        if core in INTERNAL_SUBDOMAINS and len(base) >= 2:
            core = base[-2]
        label = core.replace("-", " ").replace("_", " ").title()

    # Descartar etiquetas genericas (no son plataformas reales).
    if label.strip().lower() in GENERIC_LABELS:
        return None

    return domain, label, f"https://{domain}", category


def _extract_candidates(source_url: str, category: str) -> list[tuple]:
    response = httpx.get(
        source_url,
        headers={"User-Agent": USER_AGENT},
        timeout=8,
        follow_redirects=True,
    )
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    candidates = []
    for link in soup.select("a[href]"):
        href = link.get("href", "").strip()
        text = f"{link.get_text(' ', strip=True)} {href}".lower()
        if not any(hint in text for hint in NAME_HINTS):
            continue
        candidate = _candidate_from_link(href, source_url, category)
        if candidate:
            candidates.append(candidate)
    return candidates


def refresh_catalog(max_seconds: int = DISCOVERY_TIMEOUT_SECONDS) -> dict:
    started = datetime.now(timezone.utc).isoformat()
    discovered = {}
    deadline_workers = min(4, len(DISCOVERY_SOURCES))
    executor = ThreadPoolExecutor(max_workers=deadline_workers)
    futures = {
        executor.submit(_extract_candidates, url, category): (url, category)
        for url, category in DISCOVERY_SOURCES
    }
    try:
        completed = as_completed(futures, timeout=max_seconds)
        for future in completed:
            source_url, _ = futures[future]
            try:
                for candidate in future.result():
                    discovered.setdefault(candidate[0], (*candidate, source_url))
            except Exception as error:
                print(f"[catalogo] no se pudo consultar {source_url}: {error}")
    except TimeoutError:
        print(f"[catalogo] limite de {max_seconds}s alcanzado; se conservan resultados parciales")
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    inserted = 0
    connection = _connection()
    now = datetime.now(timezone.utc).isoformat()
    for domain, name, url, category, source_url in discovered.values():
        cursor = connection.execute(
            """INSERT INTO discovered_platforms
               (domain, name, url, category, status, discovered_from, first_seen, last_seen)
               VALUES (?, ?, ?, ?, 'candidate', ?, ?, ?)
               ON CONFLICT(domain) DO UPDATE SET last_seen=excluded.last_seen""",
            (domain, name, url, category, source_url, now, now),
        )
        inserted += cursor.rowcount > 0
    connection.commit()
    connection.close()
    print(f"[catalogo] {len(discovered)} candidatos detectados, {inserted} nuevos")
    return {"discovered": len(discovered), "inserted": inserted, "started": started}


def discovered_platforms() -> list[dict]:
    connection = _connection()
    rows = connection.execute(
        "SELECT domain, name, url, category, status FROM discovered_platforms WHERE status = 'candidate' ORDER BY name"
    ).fetchall()
    connection.close()
    return [
        {"domain": row[0], "name": row[1], "url": row[2], "category": row[3], "status": row[4]}
        for row in rows
    ]


def _label_for_domain(domain: str) -> str:
    if domain in KNOWN_PLATFORM_NAMES:
        return KNOWN_PLATFORM_NAMES[domain]
    base = domain.split(".")
    core = base[0] if len(base) <= 2 else (base[-3] if len(base) >= 3 else base[0])
    if core in INTERNAL_SUBDOMAINS and len(base) >= 2:
        core = base[-2]
    return core.replace("-", " ").replace("_", " ").title()


def known_domains() -> set[str]:
    """Dominios ya conocidos: semillas estaticas + candidatas guardadas + bloqueados."""
    from platform_directory import PLATFORMS  # import perezoso para evitar ciclos

    domains = {
        platform.url.split("//", 1)[-1].split("/", 1)[0].removeprefix("www.")
        for platform in PLATFORMS
    }
    for item in discovered_platforms():
        domains.add(item["domain"])
    return domains


def import_platforms(entries: list[tuple[str, str]], source: str = "manual") -> dict:
    """Importa una lista de plataformas (nombre, url). ANADE solo las NUEVAS e ignora repetidas.

    Pensado para que el usuario pegue periodicamente listados de fuentes (muchas repetidas,
    algunas nuevas): las ya conocidas se ignoran y solo se registran las nuevas como candidatas.
    Devuelve un resumen {added, skipped, invalid, added_list}.
    """
    existing = known_domains()
    now = datetime.now(timezone.utc).isoformat()
    added: list[str] = []
    skipped = 0
    invalid = 0
    connection = _connection()
    try:
        for name, url in entries:
            domain = canonical_domain(url)
            if not domain or domain in BLOCKED_HOSTS:
                invalid += 1
                continue
            subdomain = domain.split(".", 1)[0] if domain.count(".") >= 2 else ""
            if subdomain in INTERNAL_SUBDOMAINS:
                invalid += 1
                continue
            if domain in existing:
                # Ya conocida: solo refrescamos last_seen si ya estaba como candidata.
                connection.execute(
                    "UPDATE discovered_platforms SET last_seen = ? WHERE domain = ?",
                    (now, domain),
                )
                skipped += 1
                continue
            label = (name or "").strip() or _label_for_domain(domain)
            if label.lower() in GENERIC_LABELS:
                label = _label_for_domain(domain)
            category = "Freelance y proyectos" if "freelanc" in source.lower() else _guess_category(domain, label)
            cursor = connection.execute(
                """INSERT INTO discovered_platforms
                   (domain, name, url, category, status, discovered_from, first_seen, last_seen)
                   VALUES (?, ?, ?, ?, 'candidate', ?, ?, ?)
                   ON CONFLICT(domain) DO NOTHING""",
                (domain, label, f"https://{domain}", category, f"import:{source}", now, now),
            )
            if cursor.rowcount > 0:
                added.append(label)
                existing.add(domain)
            else:
                skipped += 1
        connection.commit()
    finally:
        connection.close()
    print(f"[import] {len(added)} nuevas, {skipped} repetidas ignoradas, {invalid} invalidas")
    return {"added": len(added), "skipped": skipped, "invalid": invalid, "added_list": added}


def _guess_category(domain: str, label: str) -> str:
    text = f"{domain} {label}".lower()
    freelance_hints = ("freelance", "upwork", "fiverr", "guru", "contra", "gig", "project", "truelancer")
    return "Freelance y proyectos" if any(h in text for h in freelance_hints) else "Empleo remoto"
