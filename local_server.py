"""Servidor local del reporte y lanzador del autocompletado asistido.

Incluye refresco en vivo (modo asincrono): un hilo de fondo re-ejecuta la busqueda sin
bloquear el servidor, y el reporte se recarga solo cuando hay resultados nuevos. Asi, al
pulsar F5 (o por auto-refresh) aparecen las postulaciones recien publicadas.
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from db import mark_application_completed

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "company_history.db")
PROFILE_PATH = os.path.join(BASE_DIR, "fase2_autofill", "profile_data.json")
AUTOFILL_SCRIPT = os.path.join(BASE_DIR, "fase2_autofill", "autofill.py")
RUN_DAILY_SCRIPT = os.path.join(BASE_DIR, "run_daily.py")

# Estado compartido del refresco en vivo (protegido por lock).
_refresh_lock = threading.Lock()
_refresh_state = {
    "running": False,
    "last_started": None,
    "last_finished": None,
    "last_error": None,
    "runs": 0,
}


def _run_search_once() -> None:
    """Ejecuta run_daily.py sin abrir navegador ni refrescar catalogo (modo refresco)."""
    with _refresh_lock:
        _refresh_state["running"] = True
        _refresh_state["last_started"] = datetime.now().isoformat(timespec="seconds")
        _refresh_state["last_error"] = None
    try:
        subprocess.run(
            [sys.executable, RUN_DAILY_SCRIPT, "--no-refresh-catalog", "--no-open"],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as error:  # noqa: BLE001
        with _refresh_lock:
            _refresh_state["last_error"] = str(error)[:300]
    finally:
        with _refresh_lock:
            _refresh_state["running"] = False
            _refresh_state["last_finished"] = datetime.now().isoformat(timespec="seconds")
            _refresh_state["runs"] += 1


def _start_refresh_async() -> bool:
    """Lanza el refresco en un hilo de fondo. Devuelve False si ya hay uno corriendo."""
    with _refresh_lock:
        if _refresh_state["running"]:
            return False
    threading.Thread(target=_run_search_once, daemon=True).start()
    return True


class ReportHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _report_mtime(self) -> float:
        """Marca de tiempo de la ultima escritura del reporte de hoy (para detectar cambios)."""
        report_path = os.path.join(
            BASE_DIR, "reports", f"report_{datetime.now().strftime('%Y-%m-%d')}.html"
        )
        try:
            return os.path.getmtime(report_path)
        except OSError:
            return 0.0

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/applications/complete":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0 or content_length > 65536:
                raise ValueError("Tamaño de solicitud inválido")
            payload = json.loads(self.rfile.read(content_length))
            company = str(payload.get("company", "")).strip()
            title = str(payload.get("title", "")).strip()
            source = str(payload.get("source", "")).strip()
            apply_url = str(payload.get("apply_url", "")).strip()
            if not company or not title:
                raise ValueError("Empresa y título son obligatorios")
            total = mark_application_completed(DB_PATH, company, title, source, apply_url)
            self._send_json({"completed": True, "total": total})
        except (ValueError, json.JSONDecodeError) as error:
            self._send_json({"completed": False, "error": str(error)}, HTTPStatus.BAD_REQUEST)

    def do_GET(self) -> None:
        parsed_path = urlparse(self.path)

        # Refresco en vivo: dispara la busqueda en segundo plano.
        if parsed_path.path == "/refresh":
            started = _start_refresh_async()
            with _refresh_lock:
                state = dict(_refresh_state)
            self._send_json(
                {"started": started, "state": state},
                HTTPStatus.ACCEPTED if started else HTTPStatus.OK,
            )
            return

        # Estado del refresco (para el auto-refresh del reporte).
        if parsed_path.path == "/refresh-status":
            with _refresh_lock:
                state = dict(_refresh_state)
            state["report_mtime"] = self._report_mtime()
            self._send_json(state)
            return
        if parsed_path.path == "/autofill":
            apply_url = parse_qs(parsed_path.query).get("url", [""])[0]
            if urlparse(apply_url).scheme not in {"http", "https"}:
                self.send_error(HTTPStatus.BAD_REQUEST, "La URL de postulacion no es valida")
                return
            # Lanza el autofill (abre la ventana de Chrome controlada por Playwright).
            subprocess.Popen(
                [sys.executable, AUTOFILL_SCRIPT, apply_url],
                cwd=BASE_DIR,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            # Pagina "puente": sirve solo para lanzar el autofill y luego se cierra sola,
            # para que no quede una pestana innecesaria (solo queda la ventana real del autofill).
            # window.close() funciona cuando esta pestana se abre via window.open() (script);
            # si el navegador lo bloquea (p.ej. abierta directamente), se ofrece un boton manual.
            payload = (
                "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
                "<title>Autofill</title>"
                "<style>body{font-family:'Segoe UI',Arial,sans-serif;background:#f5f6f8;"
                "color:#1f2430;display:flex;align-items:center;justify-content:center;"
                "height:100vh;margin:0}div{text-align:center}"
                "button{margin-top:12px;padding:8px 14px;border:1px solid #c7cfe6;"
                "border-radius:4px;background:#fff;color:#2c3a70;font-weight:600;cursor:pointer}"
                "</style></head><body><div>"
                "<h2>Abriendo la ventana de Autofill...</h2>"
                "<p id='msg'>Esta pestana se cerrara automaticamente.</p>"
                "<button id='cerrar' style='display:none'>Cerrar esta pestana</button>"
                "</div><script>"
                "(function(){"
                "  function cerrar(){"
                "    window.open('','_self');"
                "    window.close();"
                "  }"
                "  setTimeout(function(){"
                "    cerrar();"
                "    setTimeout(function(){"
                "      if(!document.hidden){"
                "        document.getElementById('msg').textContent="
                "'La ventana de Autofill ya se abrio. Cierra esta pestana puente.';"
                "        var b=document.getElementById('cerrar');"
                "        b.style.display='inline-block';"
                "        b.addEventListener('click',cerrar);"
                "      }"
                "    },600);"
                "  },2000);"
                "})();"
                "</script></body></html>"
            ).encode("utf-8")
            self.send_response(HTTPStatus.ACCEPTED)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed_path.path != "/profile":
            super().do_GET()
            return

        with open(PROFILE_PATH, "r", encoding="utf-8") as profile_file:
            profile = json.load(profile_file)
        payload = json.dumps(profile).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

def _refresh_catalog_on_startup() -> None:
    """Coteja las fuentes conocidas y detecta bolsas nuevas al iniciar el software.

    Corre en segundo plano para no bloquear el arranque del servidor. Respeta un TTL
    (MINILOAN_CATALOG_TTL_SECONDS, 12 h por defecto) para no repetir en cada arranque.
    Ademas, importa las fuentes nuevas pegadas en sources_to_import.txt (ignora repetidas).
    """
    # 1) Importar fuentes nuevas que el usuario pego en sources_to_import.txt.
    try:
        from import_sources import read_entries, DEFAULT_FILE
        from platform_discovery import import_platforms

        entries = read_entries(DEFAULT_FILE)
        if entries:
            import_platforms(entries, source="sources_to_import.txt")
    except Exception as error:  # noqa: BLE001
        print(f"[import] no se pudieron importar fuentes al iniciar: {str(error)[:150]}")

    # 2) Descubrimiento automatico (respetando TTL).
    try:
        from platform_discovery import refresh_if_stale

        refresh_if_stale()
    except Exception as error:  # noqa: BLE001
        print(f"[catalogo] no se pudo refrescar al iniciar: {str(error)[:150]}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, help="Nombre del reporte dentro de reports/.")
    parser.add_argument(
        "--no-refresh-catalog",
        action="store_true",
        help="No buscar fuentes nuevas al iniciar el servidor.",
    )
    args = parser.parse_args()

    report_name = os.path.basename(args.report)
    reports_dir = os.path.join(BASE_DIR, "reports")
    os.chdir(reports_dir)

    # Al inicializar el software: buscar/cotejar fuentes nuevas en segundo plano.
    if not args.no_refresh_catalog:
        threading.Thread(target=_refresh_catalog_on_startup, daemon=True).start()

    server = ThreadingHTTPServer(("127.0.0.1", 8765), ReportHandler)
    print(f"Reporte disponible en http://127.0.0.1:8765/{report_name}")
    server.serve_forever()


if __name__ == "__main__":
    main()
