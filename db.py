"""Persistencia histórica de empresas vistas, usada para reforzar el score con recurrencia."""
import hashlib
import re
import sqlite3
from datetime import datetime, timedelta, timezone


def application_key(company: str, title: str) -> str:
    normalized = "|".join(
        re.sub(r"[^a-z0-9]+", "", value.casefold()) for value in (company, title)
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _ensure_completed_applications(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS completed_applications (
            application_key TEXT PRIMARY KEY,
            company TEXT NOT NULL,
            title TEXT NOT NULL,
            source TEXT NOT NULL,
            apply_url TEXT NOT NULL,
            completed_at TEXT NOT NULL
        )
        """
    )


def mark_application_completed(
    db_path: str, company: str, title: str, source: str, apply_url: str
) -> int:
    key = application_key(company, title)
    with sqlite3.connect(db_path) as conn:
        _ensure_completed_applications(conn)
        conn.execute(
            """
            INSERT OR IGNORE INTO completed_applications
                (application_key, company, title, source, apply_url, completed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (key, company.strip(), title.strip(), source.strip(), apply_url.strip(),
             datetime.now(timezone.utc).isoformat()),
        )
        return conn.execute("SELECT COUNT(*) FROM completed_applications").fetchone()[0]


def completed_application_keys(db_path: str) -> set[str]:
    with sqlite3.connect(db_path) as conn:
        _ensure_completed_applications(conn)
        return {row[0] for row in conn.execute("SELECT application_key FROM completed_applications")}


def completed_application_count(db_path: str) -> int:
    with sqlite3.connect(db_path) as conn:
        _ensure_completed_applications(conn)
        return conn.execute("SELECT COUNT(*) FROM completed_applications").fetchone()[0]


class CompanyHistoryDB:
    def __init__(self, db_path: str = "company_history.db") -> None:
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS company_sightings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company TEXT NOT NULL,
                source TEXT NOT NULL,
                is_latam_eligible INTEGER NOT NULL,
                seen_at TEXT NOT NULL
            )
            """
        )
        self.conn.commit()

    def record_sighting(self, company: str, source: str, is_latam_eligible: bool, seen_at: datetime) -> None:
        normalized = company.strip().lower()
        self.conn.execute(
            "INSERT INTO company_sightings (company, source, is_latam_eligible, seen_at) VALUES (?, ?, ?, ?)",
            (normalized, source, int(is_latam_eligible), seen_at.isoformat()),
        )
        self.conn.commit()

    def get_company_score(self, company: str, window_days: int = 90) -> float:
        normalized = company.strip().lower()
        cutoff = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()
        cursor = self.conn.execute(
            "SELECT COUNT(*) FROM company_sightings WHERE company = ? AND is_latam_eligible = 1 AND seen_at >= ?",
            (normalized, cutoff),
        )
        count = cursor.fetchone()[0]
        return min(count / 10.0, 1.0)

    def close(self) -> None:
        self.conn.close()
