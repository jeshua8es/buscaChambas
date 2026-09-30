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
    verified_projects.sort(key=lambda project: project["priority_score"], reverse=True)

    environment = Environment(loader=FileSystemLoader(os.path.dirname(__file__)), autoescape=True)
    template = environment.get_template("freelance_report_template.html")
    employment_report_name = f"report_{datetime.now().strftime('%Y-%m-%d')}.html"
    html = template.render(
        projects=verified_projects,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        employment_report_name=employment_report_name,
        platforms=report_platforms()[1],
    )

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"freelance_{datetime.now().strftime('%Y-%m-%d')}.html")
    with open(output_path, "w", encoding="utf-8") as report_file:
        report_file.write(html)
    return os.path.abspath(output_path)