"""Re-renderiza el reporte en SEGUNDOS usando la cache, recalculando AI Match + Fit x Velocidad.

Uso:
    python dev_render.py            # re-render desde la cache
    python dev_render.py --open     # ademas abre el navegador
"""
import argparse
import json
import os
from datetime import datetime
from types import SimpleNamespace

from ai_matcher import evaluate_job
from report import generate_report, open_report
from scoring import is_latam_eligible, load_curated_companies

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPORTS_DIR = os.path.join(BASE_DIR, "reports")
CACHE_PATH = os.path.join(REPORTS_DIR, "_cache_rows.json")
CURATED_PATH = os.path.join(BASE_DIR, "curated_companies.yaml")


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

    curated = load_curated_companies(path=CURATED_PATH)
    rows = payload.get("rows", [])
    for row in rows:
        row["posted_at"] = _parse_dt(row.get("posted_at"))
        # Re-evaluar con el motor dual-CV + anti-falsos positivos actual
        stub = SimpleNamespace(
            title=row.get("title", ""),
            company=row.get("company", ""),
            location=row.get("location", ""),
            tags=row.get("tags") or [],
            description=row.get("description", ""),
            salary=row.get("salary", ""),
            source=row.get("source", ""),
        )
        if row.get("channel") != "Freelance":
            row["is_colombia_eligible"] = is_latam_eligible(stub)
        ev = evaluate_job(
            stub,
            curated_weight=curated.get(str(row.get("company", "")).strip().lower(), 0.0),
            is_latam=bool(row.get("is_colombia_eligible", True)),
            is_bilingual_flag=bool(row.get("is_bilingual", False)),
        )
        row["ai_match_score"] = ev["ai_match_score"]
        row["ai_match_tier"] = ev["ai_match_tier"]
        row["ai_match_badge"] = ev["ai_match_badge"]
        row["ai_match_reasons"] = ev["ai_match_reasons"]
        row["is_us_market"] = ev["is_us_market"]
        row["cv_track"] = ev["cv_track"]
        row["cv_track_label"] = ev["cv_track_label"]
        row["career_ops_grade"] = ev["career_ops_grade"]
        row["career_ops_verdict"] = ev["career_ops_verdict"]
        row["knockout_warning"] = ev["knockout_warning"]

    from run_daily import _apply_freshness, _order_by_recency

    for row in rows:
        _apply_freshness(row)
    rows = _order_by_recency(rows)
    for index, row in enumerate(rows):
        row["order"] = index

    focus_count = sum(1 for r in rows if r.get("is_focus_target"))
    report_path = generate_report(
        rows, output_dir=REPORTS_DIR, note=payload.get("note"), verify_links=False
    )
    print(f"[dev_render] reporte re-renderizado ({focus_count} Para Atacar Hoy / {len(rows)} totales): {report_path}")
    if args.open:
        open_report(report_path)


if __name__ == "__main__":
    main()
