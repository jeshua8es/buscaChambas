"""Reporte independiente y semaforizado de proyectos freelance."""
import os
from datetime import datetime
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader

from platform_directory import report_platforms
from report import verify_link


def generate_freelance_report(projects: list[dict], output_dir: str = ".") -> str:
    verified_projects = []
    for project in projects:
        if verify_link(project["apply_url"]):
            project["autofill_url"] = f"/autofill?url={quote(project['apply_url'], safe='')}"
            verified_projects.append(project)
    # Orden por recencia: primero lo publicado mas recientemente (menor rango de horas),
    # como en el reporte unificado. A igual fecha de publicacion gana el mayor score.
    verified_projects.sort(
        key=lambda project: (project.get("posted_at") or "9999-12-31 23:59",
                             -project["priority_score"])
    )

    environment = Environment(loader=FileSystemLoader(os.path.dirname(__file__)), autoescape=True)
    template = environment.get_template("freelance_report_template.html")
    employment_report_name = f"report_{datetime.now().strftime('%Y-%m-%d')}.html"
    _, freelance_platforms, staffing_platforms = report_platforms()
    html = template.render(
        projects=verified_projects,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        employment_report_name=employment_report_name,
        platforms=freelance_platforms,
        staffing_platforms=staffing_platforms,
    )

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"freelance_{datetime.now().strftime('%Y-%m-%d')}.html")
    with open(output_path, "w", encoding="utf-8") as report_file:
        report_file.write(html)
    return os.path.abspath(output_path)