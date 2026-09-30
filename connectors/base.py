"""Modelo de datos compartido y contrato que deben implementar todos los conectores de fuentes."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class Job:
    """Representa una oferta normalizada, sin importar de qué fuente venga."""

    source: str
    external_id: str
    title: str
    company: str
    location: str
    tags: list[str]
    posted_at: datetime
    apply_url: str
    description: str
    salary: Optional[str] = None
    job_type: str = "unknown"  # se completa en scoring.py: "empleo" | "freelance"
    link_verified: bool = False
    remote: bool = True  # False cuando la fuente marca explícitamente la oferta como presencial

    def dedup_key(self) -> str:
        return f"{self.source}:{self.external_id}"


class BaseConnector:
    """Interfaz que debe implementar cada fuente (RemoteOK, Himalayas, Workana, etc.)."""

    name: str = "base"

    def fetch_jobs(self, hours: int = 24) -> list[Job]:
        """Debe devolver ofertas publicadas dentro de la ventana de `hours`.

        Si la fuente no permite filtrar por fecha en la API, el conector debe
        traer un lote razonable y descartar aquí las que no cumplan la ventana.
        Cualquier error de red/parseo debe capturarse y devolver [] (no debe
        tumbar el resto del pipeline).
        """
        raise NotImplementedError

    @staticmethod
    def now_utc() -> datetime:
        return datetime.now(timezone.utc)
