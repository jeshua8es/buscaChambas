"""Servidor local del reporte, lanzador del autocompletado asistido y motor Career-Ops.

Incluye:
  - Refresco en vivo asincrono (`/refresh`, `/refresh-status`).
  - Integracion Career-Ops:
      * `POST /career-ops/prepare`: evaluacion A-G + CV PDF ATS-safe adaptado + Cover Letter + respuestas.
      * `POST /career-ops/batch-prepare`: prepara en lote las Top N vacantes mas recientes.
      * `GET  /career-ops/packs`: lista packs ya preparados para mostrar insignias en el reporte.
      * `GET  /career-ops/pdf/<filename>`: descarga/abre el CV PDF adaptado.
  - Autofill supercargado (`/autofill?url=...&pack_key=...`) que adjunta automaticamente el CV PDF
    adaptado y rellena respuestas personalizadas sin enviar nunca el formulario.
"""

import argparse
import json
import os
import subprocess
import sys
import threading
from datetime import datetime
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from career_ops_bridge import (
    CAREER_OPS_OUTPUT_DIR,
    MASTER_CVS_DIR,
    analyze_external_job,
    generate_master_cvs,
    get_active_pack,
    get_gemini_key_status,
    get_pack_by_key,
    list_prepared_packs,
    mark_tracker_applied,
    prepare_application,
    prepare_batch_top_fresh,
    save_gemini_api_key,
    update_tracker_status,
)
from db import list_pipeline_entries, mark_application_completed, update_pipeline_status

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "company_history.db")
PROFILE_PATH = os.path.join(BASE_DIR, "fase2_autofill", "profile_data.json")
AUTOFILL_SCRIPT = os.path.join(BASE_DIR, "fase2_autofill", "autofill.py")
RUN_DAILY_SCRIPT = os.path.join(BASE_DIR, "run_daily.py")
CHECKLIST_PATH = os.path.join(BASE_DIR, "checklist_pendientes.json")

# Estado compartido del refresco en vivo (protegido por lock).
_refresh_lock = threading.Lock()
_refresh_state = {
    "running": False,
    "last_started": None,
    "last_finished": None,
    "last_error": None,
    "runs": 0,
}


def _run_search_once(fast_mode: bool = False) -> None:
    """Ejecuta run_daily.py (modo completo o Radar Rapido --fast) sin bloquear el servidor."""
    with _refresh_lock:
        _refresh_state["running"] = True
        _refresh_state["mode"] = "fast" if fast_mode else "full"
        _refresh_state["last_started"] = datetime.now().isoformat(timespec="seconds")
        _refresh_state["last_error"] = None
    try:
        cmd = [sys.executable, RUN_DAILY_SCRIPT, "--no-refresh-catalog", "--no-open"]
        if fast_mode:
            cmd.append("--fast")
        proc = subprocess.run(
            cmd,
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0:
            err_tail = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()[-300:]
            with _refresh_lock:
                _refresh_state["last_error"] = err_tail
    except Exception as error:  # noqa: BLE001
        with _refresh_lock:
            _refresh_state["last_error"] = str(error)[:300]
    finally:
        with _refresh_lock:
            _refresh_state["running"] = False
            _refresh_state["last_finished"] = datetime.now().isoformat(timespec="seconds")
            _refresh_state["runs"] += 1


def _start_refresh_async(fast_mode: bool = False) -> bool:
    """Lanza el refresco en un hilo de fondo. Devuelve False si ya hay uno corriendo."""
    with _refresh_lock:
        if _refresh_state["running"]:
            return False
    threading.Thread(target=_run_search_once, args=(fast_mode,), daemon=True).start()
    return True


class ReportHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self, max_bytes: int = 131072) -> dict:
        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0 or content_length > max_bytes:
            raise ValueError("Tamaño de solicitud inválido")
        return json.loads(self.rfile.read(content_length))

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
        path = urlparse(self.path).path

        if path == "/applications/complete":
            try:
                payload = self._read_json_body(65536)
                company = str(payload.get("company", "")).strip()
                title = str(payload.get("title", "")).strip()
                source = str(payload.get("source", "")).strip()
                apply_url = str(payload.get("apply_url", "")).strip()
                if not company or not title:
                    raise ValueError("Empresa y título son obligatorios")
                total = mark_application_completed(DB_PATH, company, title, source, apply_url)
                mark_tracker_applied(company, title, apply_url)
                self._send_json({"completed": True, "total": total})
            except (ValueError, json.JSONDecodeError) as error:
                self._send_json({"completed": False, "error": str(error)}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/career-ops/prepare":
            try:
                payload = self._read_json_body()
                company = str(payload.get("company", "")).strip()
                title = str(payload.get("title", "")).strip()
                apply_url = str(payload.get("apply_url", "")).strip()
                source = str(payload.get("source", "")).strip()
                track_override = str(payload.get("track_override", "auto")).strip() or "auto"
                lang_override = str(payload.get("lang_override", "auto")).strip() or "auto"
                fetch_live = bool(payload.get("fetch_live", True))
                if not company or not title:
                    raise ValueError("Empresa y título son obligatorios")
                pack = prepare_application(
                    company=company,
                    title=title,
                    apply_url=apply_url,
                    source=source,
                    track_override=track_override,
                    lang_override=lang_override,
                    fetch_live=fetch_live,
                )
                self._send_json({"ok": True, "pack": pack})
            except Exception as error:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(error)[:400]}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/career-ops/batch-prepare":
            try:
                try:
                    payload = self._read_json_body()
                except Exception:
                    payload = {}
                limit = int(payload.get("limit", 5))
                packs = prepare_batch_top_fresh(limit=limit)
                self._send_json({"ok": True, "count": len(packs), "packs": packs})
            except Exception as error:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(error)[:400]}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/career-ops/analyze-external":
            try:
                payload = self._read_json_body(262144)
                url = str(payload.get("url", "")).strip()
                jd_text = str(payload.get("jd_text", "")).strip()
                company = str(payload.get("company", "")).strip()
                title = str(payload.get("title", "")).strip()
                track_override = str(payload.get("track_override", "auto")).strip() or "auto"
                lang_override = str(payload.get("lang_override", "auto")).strip() or "auto"
                if not url and not jd_text:
                    raise ValueError("Pega una URL de vacante o el texto de la oferta")
                pack = analyze_external_job(
                    url=url,
                    jd_text=jd_text,
                    company=company,
                    title=title,
                    track_override=track_override,
                    lang_override=lang_override,
                )
                self._send_json({"ok": True, "pack": pack})
            except Exception as error:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(error)[:400]}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/career-ops/checklist":
            try:
                payload = self._read_json_body(32768)
                item_id = str(payload.get("id", "")).strip()
                done = bool(payload.get("done", False))
                items = []
                if os.path.isfile(CHECKLIST_PATH):
                    with open(CHECKLIST_PATH, "r", encoding="utf-8") as fh:
                        items = json.load(fh)
                for item in items:
                    if item.get("id") == item_id:
                        item["done"] = done
                with open(CHECKLIST_PATH, "w", encoding="utf-8") as fh:
                    json.dump(items, fh, indent=2, ensure_ascii=False)
                self._send_json({"ok": True, "items": items})
            except Exception as error:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(error)[:300]}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/career-ops/gemini-key":
            try:
                payload = self._read_json_body(16384)
                api_key = str(payload.get("api_key", "")).strip()
                model = str(payload.get("model", "")).strip()
                status = save_gemini_api_key(api_key, model=model)
                self._send_json({"ok": True, **status})
            except Exception as error:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(error)[:300]}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/pipeline/status":
            try:
                payload = self._read_json_body(65536)
                app_key = str(payload.get("application_key", "")).strip()
                status = str(payload.get("status", "")).strip()
                notes = payload.get("notes")
                if not app_key or not status:
                    raise ValueError("application_key y status son obligatorios")
                updated = update_pipeline_status(DB_PATH, app_key, status, notes=notes)
                if not updated:
                    self._send_json({"ok": False, "error": "Entrada no encontrada"}, HTTPStatus.NOT_FOUND)
                    return
                update_tracker_status(updated["company"], updated["title"], updated["apply_url"], status)
                self._send_json({"ok": True, "entry": updated})
            except Exception as error:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(error)[:300]}, HTTPStatus.BAD_REQUEST)
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_GET(self) -> None:
        parsed_path = urlparse(self.path)

        # Refresco en vivo: dispara la busqueda completa o Radar Rapido (?fast=1).
        if parsed_path.path == "/refresh":
            query = parse_qs(parsed_path.query)
            fast_mode = query.get("fast", ["0"])[0] in {"1", "true", "yes"}
            started = _start_refresh_async(fast_mode=fast_mode)
            with _refresh_lock:
                state = dict(_refresh_state)
            self._send_json(
                {"started": started, "fast": fast_mode, "state": state},
                HTTPStatus.ACCEPTED if started else HTTPStatus.OK,
            )
            return

        # Embudo y seguimiento completo (Pipeline Career-Ops).
        if parsed_path.path == "/pipeline":
            data = list_pipeline_entries(DB_PATH)
            self._send_json({"ok": True, **data})
            return

        # Estado del refresco (para el auto-refresh del reporte).
        if parsed_path.path == "/refresh-status":
            with _refresh_lock:
                state = dict(_refresh_state)
            state["report_mtime"] = self._report_mtime()
            state["server_now"] = datetime.now().timestamp()
            self._send_json(state)
            return

        # Estado de Gemini AI Turbo (clave enmascarada segura).
        if parsed_path.path == "/career-ops/gemini-status":
            self._send_json({"ok": True, **get_gemini_key_status()})
            return

        # Checklist persistente de ajustes de perfil (LinkedIn, GitHub, TypeScript, Redes Curadas).
        if parsed_path.path == "/career-ops/checklist":
            items = []
            if os.path.isfile(CHECKLIST_PATH):
                try:
                    with open(CHECKLIST_PATH, "r", encoding="utf-8") as fh:
                        items = json.load(fh)
                except Exception:
                    items = []
            self._send_json({"ok": True, "items": items})
            return

        # Servir los 2 CVs Maestros 2026 desde cvs_maestros/ (auto-genera si faltan en otro equipo).
        if parsed_path.path.startswith("/career-ops/master-cv/"):
            raw_name = unquote(parsed_path.path[len("/career-ops/master-cv/"):])
            safe_name = os.path.basename(raw_name)
            if not safe_name.lower().endswith(".pdf") or safe_name != raw_name:
                self.send_error(HTTPStatus.BAD_REQUEST, "Nombre de PDF no valido")
                return
            pdf_path = os.path.join(MASTER_CVS_DIR, safe_name)
            if not os.path.isfile(pdf_path):
                try:
                    generate_master_cvs(MASTER_CVS_DIR)
                except Exception as gen_err:
                    self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"No se pudo generar CV Maestro: {gen_err}")
                    return
            if not os.path.isfile(pdf_path):
                self.send_error(HTTPStatus.NOT_FOUND, "CV Maestro no encontrado")
                return
            with open(pdf_path, "rb") as fh:
                pdf_bytes = fh.read()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", f'inline; filename="{safe_name}"')
            self.send_header("Content-Length", str(len(pdf_bytes)))
            self.end_headers()
            self.wfile.write(pdf_bytes)
            return

        # Lista de packs Career-Ops ya preparados (para insignias en la tabla).
        if parsed_path.path == "/career-ops/packs":
            packs = list_prepared_packs()
            self._send_json({"ok": True, "packs": packs})
            return

        # Servir PDF adaptado generado por Career-Ops (validando nombre seguro).
        if parsed_path.path.startswith("/career-ops/pdf/"):
            raw_name = unquote(parsed_path.path[len("/career-ops/pdf/"):])
            safe_name = os.path.basename(raw_name)
            if not safe_name.lower().endswith(".pdf") or safe_name != raw_name:
                self.send_error(HTTPStatus.BAD_REQUEST, "Nombre de PDF no valido")
                return
            pdf_path = os.path.join(CAREER_OPS_OUTPUT_DIR, safe_name)
            if not os.path.isfile(pdf_path):
                self.send_error(HTTPStatus.NOT_FOUND, "CV PDF no encontrado")
                return
            with open(pdf_path, "rb") as fh:
                pdf_bytes = fh.read()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", f'inline; filename="{safe_name}"')
            self.send_header("Content-Length", str(len(pdf_bytes)))
            self.end_headers()
            self.wfile.write(pdf_bytes)
            return

        if parsed_path.path == "/autofill":
            query = parse_qs(parsed_path.query)
            apply_url = query.get("url", [""])[0]
            pack_key = query.get("pack_key", [""])[0].strip()
            if urlparse(apply_url).scheme not in {"http", "https"}:
                self.send_error(HTTPStatus.BAD_REQUEST, "La URL de postulacion no es valida")
                return

            cmd = [sys.executable, AUTOFILL_SCRIPT, apply_url]
            if pack_key:
                pack = get_pack_by_key(pack_key)
                if pack and pack.get("pack_path") and os.path.isfile(pack["pack_path"]):
                    cmd.extend(["--pack", pack["pack_path"]])
                elif pack:
                    pack_file = os.path.join(BASE_DIR, "reports", "career_ops_packs", f"{pack_key}.json")
                    if os.path.isfile(pack_file):
                        cmd.extend(["--pack", pack_file])

            subprocess.Popen(
                cmd,
                cwd=BASE_DIR,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            payload = (
                "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
                "<title>Career-Ops Autofill</title>"
                "<style>body{font-family:'Segoe UI',Arial,sans-serif;background:#f5f6f8;"
                "color:#1f2430;display:flex;align-items:center;justify-content:center;"
                "height:100vh;margin:0}div{text-align:center}"
                "button{margin-top:12px;padding:8px 14px;border:1px solid #c7cfe6;"
                "border-radius:4px;background:#fff;color:#2c3a70;font-weight:600;cursor:pointer}"
                "</style></head><body><div>"
                "<h2>⚡ Abriendo Autofill con Career-Ops...</h2>"
                "<p id='msg'>Esta pestaña se cerrará automáticamente.</p>"
                "<button id='cerrar' style='display:none'>Cerrar esta pestaña</button>"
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
                "'La ventana de Autofill ya se abrió. Cierra esta pestaña puente.';"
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

        profile = {}
        if os.path.exists(PROFILE_PATH):
            try:
                with open(PROFILE_PATH, "r", encoding="utf-8") as profile_file:
                    content = profile_file.read().strip()
                    if content:
                        profile = json.loads(content)
            except Exception as read_err:
                print(f"[server] advertencia leyendo profile_data.json: {read_err}")

        # Inyectar las respuestas personalizadas del ultimo pack Career-Ops preparado
        # para que la extension de Chrome las rellene tambien en portales con anti-bot.
        active_pack = get_active_pack()
        if active_pack:
            answers = active_pack.get("answers") or {}
            profile["active_company"] = active_pack.get("company", "")
            profile["active_title"] = active_pack.get("title", "")
            profile["active_pdf_name"] = active_pack.get("pdf_filename", "")
            profile["cover_letter"] = answers.get("cover_letter", "")
            profile["why_company"] = answers.get("why_company", "")
            profile["resume_summary"] = answers.get("why_company") or answers.get("about_me", "")

        payload = json.dumps(profile, ensure_ascii=False).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def _refresh_catalog_on_startup() -> None:
    """Coteja las fuentes conocidas y detecta bolsas nuevas al iniciar el software."""
    try:
        from import_sources import read_entries, DEFAULT_FILE
        from platform_discovery import import_platforms

        entries = read_entries(DEFAULT_FILE)
        if entries:
            import_platforms(entries, source="sources_to_import.txt")
    except Exception as error:  # noqa: BLE001
        print(f"[import] no se pudieron importar fuentes al iniciar: {str(error)[:150]}")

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

    if not args.no_refresh_catalog:
        threading.Thread(target=_refresh_catalog_on_startup, daemon=True).start()

    server = ThreadingHTTPServer(("127.0.0.1", 8765), ReportHandler)
    print(f"Reporte disponible en http://127.0.0.1:8765/{report_name}")
    server.serve_forever()


if __name__ == "__main__":
    main()
