"""Persistencia histórica de empresas vistas y Pipeline completo de postulaciones (Career-Ops)."""
import hashlib
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any


VALID_STATUSES = ("Preparada", "Aplicada", "Entrevista", "Oferta", "Rechazada")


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
    # Migracion no destructiva para soportar embudo completo Career-Ops conservando filas previas.
    existing_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(completed_applications)").fetchall()
    }
    migrations = [
        ("status", "TEXT NOT NULL DEFAULT 'Aplicada'"),
        ("track", "TEXT NOT NULL DEFAULT ''"),
        ("grade_5", "REAL NOT NULL DEFAULT 0.0"),
        ("pdf_filename", "TEXT NOT NULL DEFAULT ''"),
        ("notes", "TEXT NOT NULL DEFAULT ''"),
        ("updated_at", "TEXT NOT NULL DEFAULT ''"),
    ]
    for col, ddl in migrations:
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE completed_applications ADD COLUMN {col} {ddl}")


def mark_application_completed(
    db_path: str, company: str, title: str, source: str, apply_url: str
) -> int:
    key = application_key(company, title)
    now_iso = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(db_path) as conn:
        _ensure_completed_applications(conn)
        conn.execute(
            """
            INSERT INTO completed_applications
                (application_key, company, title, source, apply_url, completed_at, status, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'Aplicada', ?)
            ON CONFLICT(application_key) DO UPDATE SET
                status = CASE
                    WHEN status IN ('Entrevista', 'Oferta', 'Rechazada') THEN status
                    ELSE 'Aplicada'
                END,
                updated_at = excluded.updated_at,
                completed_at = CASE WHEN completed_at = '' THEN excluded.completed_at ELSE completed_at END
            """,
            (key, company.strip(), title.strip(), source.strip(), apply_url.strip(), now_iso, now_iso),
        )
        return conn.execute(
            "SELECT COUNT(*) FROM completed_applications WHERE status != 'Preparada'"
        ).fetchone()[0]


def upsert_prepared_pipeline_entry(
    db_path: str,
    company: str,
    title: str,
    source: str,
    apply_url: str,
    track: str = "",
    grade_5: float = 0.0,
    pdf_filename: str = "",
    notes: str = "",
) -> None:
    """Registra una vacante preparada por Career-Ops sin ocultarla del reporte hasta que sea Aplicada."""
    key = application_key(company, title)
    now_iso = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(db_path) as conn:
        _ensure_completed_applications(conn)
        conn.execute(
            """
            INSERT INTO completed_applications
                (application_key, company, title, source, apply_url, completed_at, status, track, grade_5, pdf_filename, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'Preparada', ?, ?, ?, ?, ?)
            ON CONFLICT(application_key) DO UPDATE SET
                track = CASE WHEN excluded.track != '' THEN excluded.track ELSE track END,
                grade_5 = CASE WHEN excluded.grade_5 > 0 THEN excluded.grade_5 ELSE grade_5 END,
                pdf_filename = CASE WHEN excluded.pdf_filename != '' THEN excluded.pdf_filename ELSE pdf_filename END,
                apply_url = CASE WHEN excluded.apply_url != '' THEN excluded.apply_url ELSE apply_url END,
                updated_at = excluded.updated_at
            """,
            (
                key,
                company.strip(),
                title.strip(),
                source.strip() or "career-ops",
                apply_url.strip(),
                now_iso,
                track,
                float(grade_5 or 0.0),
                pdf_filename,
                notes,
                now_iso,
            ),
        )


def update_pipeline_status(
    db_path: str,
    app_key: str,
    status: str,
    notes: str | None = None,
) -> dict[str, Any] | None:
    if status not in VALID_STATUSES:
        raise ValueError(f"Estado no válido: {status}")
    now_iso = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(db_path) as conn:
        _ensure_completed_applications(conn)
        row = conn.execute(
            "SELECT company, title, apply_url FROM completed_applications WHERE application_key = ?",
            (app_key,),
        ).fetchone()
        if not row:
            return None
        if notes is not None:
            conn.execute(
                "UPDATE completed_applications SET status = ?, notes = ?, updated_at = ? WHERE application_key = ?",
                (status, notes.strip(), now_iso, app_key),
            )
        else:
            conn.execute(
                "UPDATE completed_applications SET status = ?, updated_at = ? WHERE application_key = ?",
                (status, now_iso, app_key),
            )
        return {"application_key": app_key, "company": row[0], "title": row[1], "apply_url": row[2], "status": status}


def list_pipeline_entries(db_path: str) -> dict[str, Any]:
    """Devuelve todas las entradas del pipeline + metricas de embudo + alertas de seguimiento 7d."""
    now = datetime.now(timezone.utc)
    with sqlite3.connect(db_path) as conn:
        _ensure_completed_applications(conn)
        rows = conn.execute(
            """
            SELECT application_key, company, title, source, apply_url, completed_at,
                   status, track, grade_5, pdf_filename, notes, updated_at
            FROM completed_applications
            ORDER BY COALESCE(NULLIF(updated_at, ''), completed_at) DESC
            """
        ).fetchall()

    items: list[dict[str, Any]] = []
    counts = {s: 0 for s in VALID_STATUSES}
    followup_due = 0

    for r in rows:
        status = r[6] if r[6] in VALID_STATUSES else "Aplicada"
        counts[status] += 1
        ts_raw = r[5] or r[11] or ""
        days_ago = 0
        try:
            dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            days_ago = max(0, int((now - dt).total_seconds() // 86400))
        except Exception:
            days_ago = 0

        needs_followup = status == "Aplicada" and days_ago >= 7
        if needs_followup:
            followup_due += 1

        company = r[1]
        title = r[2]
        followup_msg = (
            f"Hi {company} team, I applied for the {title} role {days_ago} days ago and wanted to reiterate my strong interest. "
            f"With 7+ years in full-stack & AI/e-commerce automation (GMT-5, C1 English), I would love to share how I can contribute immediately. Best, Andres Caicedo"
        )
        items.append(
            {
                "application_key": r[0],
                "company": company,
                "title": title,
                "source": r[3],
                "apply_url": r[4],
                "date": ts_raw[:10],
                "days_ago": days_ago,
                "status": status,
                "track": r[7] or "",
                "grade_5": r[8] or 0.0,
                "pdf_filename": r[9] or "",
                "pdf_url": f"/career-ops/pdf/{r[9]}" if r[9] else "",
                "notes": r[10] or "",
                "needs_followup": needs_followup,
                "followup_msg": followup_msg,
            }
        )

    return {
        "items": items,
        "counts": counts,
        "total_applied": sum(counts[s] for s in ("Aplicada", "Entrevista", "Oferta", "Rechazada")),
        "followup_due": followup_due,
    }


def completed_application_keys(db_path: str) -> set[str]:
    """Solo oculta de la lista principal las vacantes ya Aplicadas/Entrevista/Oferta/Rechazada."""
    with sqlite3.connect(db_path) as conn:
        _ensure_completed_applications(conn)
        return {
            row[0]
            for row in conn.execute(
                "SELECT application_key FROM completed_applications WHERE status != 'Preparada'"
            )
        }


def completed_application_count(db_path: str) -> int:
    with sqlite3.connect(db_path) as conn:
        _ensure_completed_applications(conn)
        return conn.execute(
            "SELECT COUNT(*) FROM completed_applications WHERE status != 'Preparada'"
        ).fetchone()[0]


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
