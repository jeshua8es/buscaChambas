"""Re-renderiza el reporte en SEGUNDOS usando la cache, sin re-consultar fuentes.

Pensado para iterar cambios de UI rapidamente (editas el template -> render -> miras).
La cache la genera run_daily.py al terminar una busqueda real (reports/_cache_rows.json).

Uso:
    python dev_render.py            # re-render desde la cache
    python dev_render.py --open     # ademas abre el navegador
"""
import argparse
import json
import os
from datetime import datetime, timezone

from report import generate_report, open_report

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPORTS_DIR = os.path.join(BASE_DIR, "reports")
CACHE_PATH = os.path.join(REPORTS_DIR, "_cache_rows.json")


def _parse_dt(value):
    if not value or not isinstance(value, str):
        return value
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return value


def main() -> None:
    parser = argparse.ArgumentParser(description="Re-render rapido del reporte desde la cache.")
    parser.add_argument("--open", action="store_true", help="Abrir el navegador al terminar.")
    args = parser.parse_args()

    if not os.path.isfile(CACHE_PATH):
        print("[dev_render] no hay cache. Corre primero: python run_daily.py")
        return

    with open(CACHE_PATH, "r", encoding="utf-8") as handle:
        payload = json.load(handle)

    rows = payload.get("rows", [])
    for row in rows:
        row["posted_at"] = _parse_dt(row.get("posted_at"))

    # Recalcular frescura + orden con la hora ACTUAL (por si la cache tiene unas horas).
    from run_daily import _apply_freshness, _order_by_freshness_and_source_diversity

    for row in rows:
        _apply_freshness(row)
    rows = _order_by_freshness_and_source_diversity(rows)
    for index, row in enumerate(rows):
        row["order"] = index

    # verify_links=False: el re-render es de SEGUNDOS (no hace HTTP a cada oferta).
    report_path = generate_report(
        rows, output_dir=REPORTS_DIR, note=payload.get("note"), verify_links=False
    )
    print(f"[dev_render] reporte re-renderizado en segundos: {report_path}")
    if args.open:
        open_report(report_path)


if __name__ == "__main__":
    main()
