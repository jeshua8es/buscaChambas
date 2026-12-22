"""Autofill de formularios de postulacion que NUNCA envia el formulario.

Algunas ofertas ocultan "palabras secretas" para detectar bots que se postulan sin leer, por lo
que el envio debe hacerlo SIEMPRE un humano. Este script solo rellena los campos.
"""

import json
import os
import queue
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from playwright.sync_api import Frame, Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

_BRIDGE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".autofill_bridge.json")


FIELD_SELECTOR = (
    'input[type="email"], input[name*="email" i], input[id*="email" i], input[placeholder*="email" i], '
    'input[name*="name" i], input[id*="name" i], input[placeholder*="name" i], '
    'input[name*="phone" i], input[id*="phone" i], input[placeholder*="phone" i], input[type="tel"], '
    'input[type="url"], input[name*="portfolio" i], input[id*="portfolio" i], input[placeholder*="portfolio" i], '
    'input[name*="website" i], input[id*="website" i], input[placeholder*="website" i], '
    'input[name*="github" i], input[id*="github" i], input[placeholder*="github" i], '
    'input[name*="linkedin" i], input[id*="linkedin" i], input[placeholder*="linkedin" i], '
    'input:not([type]), input[type="text"], textarea'
)

# Argumentos que reducen senales de automatizacion (Cloudflare Turnstile y similares).
_STEALTH_ARGS = (
    "--disable-blink-features=AutomationControlled",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-infobars",
    "--disable-features=IsolateOrigins,site-per-process",
)

# User-Agent de Chrome real (sin "Headless"): Chromium de Playwright pone "HeadlessChrome",
# que es una senal delator de automatizacion para Cloudflare. Con esto pasa mas seguido.
_REAL_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Script anti-deteccion: se inyecta ANTES de cargar cualquier pagina.
_STEALTH_INIT_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['es-CO', 'es', 'en-US', 'en'] });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
window.chrome = window.chrome || { runtime: {}, app: {}, csi: () => {}, loadTimes: () => {} };
const originalQuery = window.navigator.permissions && window.navigator.permissions.query;
if (originalQuery) {
    window.navigator.permissions.query = (parameters) => (
        parameters && parameters.name === 'notifications'
            ? Promise.resolve({ state: Notification.permission })
            : originalQuery(parameters)
    );
}
const getParameter = WebGLRenderingContext.prototype.getParameter;
WebGLRenderingContext.prototype.getParameter = function (parameter) {
    if (parameter === 37445) { return 'Intel Inc.'; }
    if (parameter === 37446) { return 'Intel Iris OpenGL Engine'; }
    return getParameter.call(this, parameter);
};
"""

# Textos tipicos de challenges anti-bot. Si la pagina los muestra, el autofill NO toca el DOM
# (manipularlo rompe el reto): espera a que el usuario lo resuelva, sin colgarse.
BOT_CHALLENGE_MARKERS = (
    "just a moment",
    "verifying you are human",
    "verify you are human",
    "checking your browser",
    "no soy un robot",
    "no soy robot",
    "un momento",
    "cf-challenge",
    "cf_chl",
    "challenge-platform",
    "attention required",
    "enable javascript and cookies to continue",
)


def load_profile(path: str = "profile_data.json") -> dict:
    if not os.path.isabs(path):
        path = os.path.join(os.path.dirname(__file__), path)
    with open(path, "r", encoding="utf-8") as f:
        profile = json.load(f)
    profile.setdefault("learned_fields", {})
    return profile


def save_profile(profile: dict, path: str = "profile_data.json") -> None:
    if not os.path.isabs(path):
        path = os.path.join(os.path.dirname(__file__), path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=4, ensure_ascii=False)


def _normalize_field_key(field: Locator) -> str:
    """Clave estable a partir de name/id/placeholder para reconocer el campo en otros formularios."""
    name = (field.get_attribute("name") or "").strip()
    field_id = (field.get_attribute("id") or "").strip()
    placeholder = (field.get_attribute("placeholder") or "").strip()
    raw = name or field_id or placeholder
    return re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")


def _match_profile_key(attrs_text: str, field_type: str) -> str | None:
    """Heuristica de coincidencia por tipo de input y palabras clave (ingles y espanol)."""
    if field_type == "email":
        return "email"
    if field_type == "tel":
        return "phone"
    if "email" in attrs_text or "correo" in attrs_text or "e-mail" in attrs_text:
        return "email"
    if "phone" in attrs_text or "tel" in attrs_text or "telefono" in attrs_text or "teléfono" in attrs_text or "celular" in attrs_text:
        return "phone"
    if "github" in attrs_text:
        return "github_url"
    if "linkedin" in attrs_text:
        return "linkedin_url"
    if "portfolio" in attrs_text or "website" in attrs_text or "sitio_web" in attrs_text or "sitioweb" in attrs_text:
        return "portfolio_url"
    if field_type == "url":
        return "portfolio_url"
    if any(k in attrs_text for k in ("first_name", "first name", "firstname", "given_name", "given-name", "fname")):
        return "first_name"
    if any(k in attrs_text for k in ("last_name", "last name", "lastname", "family_name", "family-name", "surname", "lname", "apellido")):
        return "last_name"
    if any(k in attrs_text for k in ("city", "ciudad")):
        return "city"
    if any(k in attrs_text for k in ("country", "pais", "país")):
        return "country"
    if any(k in attrs_text for k in ("location", "ubicacion", "ubicación", "address", "direccion")):
        return "location"
    if any(k in attrs_text for k in ("years of experience", "years_experience", "años de experiencia")):
        return "years_experience"
    if "name" in attrs_text or "nombre" in attrs_text:
        return "full_name"
    return None


def _load_pack(pack_path: str | None) -> dict | None:
    if not pack_path or not os.path.isfile(pack_path):
        return None
    try:
        with open(pack_path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _pick_tailored_textarea(attrs_text: str, pack: dict | None) -> str | None:
    """Elige la respuesta adaptada de Career-Ops segun el contexto de la pregunta del ATS."""
    if not pack:
        return None
    answers = pack.get("answers") or {}
    if any(k in attrs_text for k in ("cover", "carta", "letter")):
        return answers.get("cover_letter") or answers.get("why_company")
    if any(k in attrs_text for k in ("why", "motivat", "interest", "por qué", "porque", "excited", "draw")):
        return answers.get("why_company") or answers.get("cover_letter")
    if any(k in attrs_text for k in ("time zone", "timezone", "zona horaria", "remote", "location")):
        return answers.get("remote_timezone")
    if any(k in attrs_text for k in ("project", "proyecto", "accomplish", "achievement", "challenge")):
        return answers.get("relevant_project") or answers.get("about_me")
    if any(k in attrs_text for k in ("about", "summary", "bio", "introduce", "additional", "note", "comment", "message")):
        return answers.get("why_company") or answers.get("about_me")
    return answers.get("about_me") or answers.get("why_company")


def _upload_tailored_pdf_in_frame(frame: Frame, pack: dict | None) -> bool:
    """Adjunta el CV PDF adaptado de Career-Ops al input[type='file'] del ATS (sin enviar)."""
    if not pack:
        return False
    pdf_path = pack.get("pdf_path") or ""
    if not pdf_path or not os.path.isfile(pdf_path):
        return False
    try:
        file_inputs = frame.locator('input[type="file"]')
        count = file_inputs.count()
    except Exception:
        return False
    if count <= 0:
        return False

    uploaded = False
    for idx in range(count):
        inp = file_inputs.nth(idx)
        try:
            if inp.get_attribute("data-career-ops-uploaded") == "true":
                continue
            attrs = _field_attrs_text(inp)
            # Evitar subir el CV en un input exclusivo de Cover Letter si hay mas de un file input
            if count > 1 and any(k in attrs for k in ("cover", "carta", "photo", "avatar", "picture")):
                continue
            inp.set_input_files(pdf_path)
            inp.evaluate("el => el.dataset.careerOpsUploaded = 'true'")
            uploaded = True
            print(f"[career-ops autofill] CV PDF adaptado adjuntado: {os.path.basename(pdf_path)}")
            break
        except Exception:
            continue
    return uploaded


def _inject_career_ops_banner(page: Page, pack: dict | None, pdf_attached: bool) -> None:
    """Muestra un aviso flotante discreto (Human-in-the-Loop) recordando revisar y enviar."""
    if not pack:
        return
    try:
        pdf_name = os.path.basename(pack.get("pdf_path") or "")
        grade = pack.get("grade_5")
        knockout = pack.get("knockout_warning") or ""
        msg = f"Career-Ops {grade}/5 · " + (
            f"CV adjuntado: {pdf_name}" if pdf_attached else f"CV listo: {pdf_name}"
        )
        if knockout:
            msg += f" · ⚠ {knockout}"
        page.evaluate(
            """([text, hasWarn]) => {
                if (document.getElementById('career-ops-hitl-pill')) {
                    const span = document.getElementById('career-ops-hitl-msg');
                    if (span) span.textContent = text;
                    return;
                }
                const box = document.createElement('div');
                box.id = 'career-ops-hitl-pill';
                box.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647;'
                    + 'background:' + (hasWarn ? '#7f1d1d' : '#16213e') + ';color:#fff;'
                    + 'font:600 12px/1.4 -apple-system,Segoe UI,sans-serif;padding:10px 14px;'
                    + 'border-radius:10px;box-shadow:0 6px 20px rgba(0,0,0,0.28);max-width:420px;'
                    + 'display:flex;align-items:center;gap:10px;';
                const span = document.createElement('span');
                span.id = 'career-ops-hitl-msg';
                span.textContent = text + ' — Revisa todo y pulsa Submit manualmente.';
                const close = document.createElement('button');
                close.textContent = '×';
                close.style.cssText = 'background:transparent;border:0;color:#cbd5e1;font-size:16px;cursor:pointer;padding:0 2px;';
                close.onclick = () => box.remove();
                box.appendChild(span);
                box.appendChild(close);
                document.body && document.body.appendChild(box);
            }""",
            [msg, bool(knockout)],
        )
    except Exception:
        pass


def _is_garbage_value(value: str, field_type: str = "", profile_key: str | None = None) -> bool:
    """Detecta valores basura (IDs de tracking, píxeles, timestamps) que Chrome u otro
    autofill pudo haber guardado por error. Nunca son datos válidos de postulación."""
    text = str(value).strip()
    if not text:
        return True
    if profile_key == "full_name" and text.isdigit():
        return True
    if field_type == "email" and not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", text):
        return True
    if field_type == "url" and not text.lower().startswith(("http://", "https://")):
        return True
    if text.isdigit() and len(text) >= 12:
        return True
    return False


def _field_attrs_text(field: Locator) -> str:
    """Atributos de identificacion (name/id/placeholder/aria-label) en minusculas.

    Cada lectura va protegida: si el elemento desaparece o el frame se recarga
    mientras se inspecciona, devolvemos cadena vacia antes que dejar que una
    excepcion de Playwright tumbe el autofill.
    """
    parts = []
    for attr in ("name", "id", "placeholder", "aria-label"):
        try:
            parts.append((field.get_attribute(attr) or "").lower())
        except Exception:
            parts.append("")
    return " ".join(parts)


def _is_bot_challenge(page: Page) -> bool:
    """Detecta si la pagina actual es un challenge anti-bot (no es el formulario real)."""
    try:
        title = (page.title() or "").lower()
    except Exception:
        title = ""
    try:
        body = (page.inner_text("body") or "").lower()[:4000]
    except Exception:
        body = ""
    haystack = f"{title} {body}"
    return any(marker in haystack for marker in BOT_CHALLENGE_MARKERS)


def _chrome_executable() -> str | None:
    candidates = (
        os.path.join(os.environ.get("PROGRAMFILES", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
    )
    return next((path for path in candidates if os.path.isfile(path)), None)


def _field_label_text(field: Locator) -> str:
    """Extrae el texto del <label> asociado (soporta React/Tailwind/AntD/MUI/ATS modernos)."""
    try:
        return (
            field.evaluate(
                """el => {
                    const parts = [];
                    if (el.labels && el.labels.length) {
                        for (const l of el.labels) parts.push(l.innerText || '');
                    }
                    if (el.id) {
                        const byFor = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
                        if (byFor) parts.push(byFor.innerText || '');
                    }
                    const labelledBy = el.getAttribute('aria-labelledby');
                    if (labelledBy) {
                        for (const lid of labelledBy.split(/\\s+/)) {
                            const node = document.getElementById(lid);
                            if (node) parts.push(node.innerText || '');
                        }
                    }
                    const parent = el.closest('label, .field, .application-question, [class*="field"], [class*="form-item"], [class*="input-group"], [class*="FormControl"]');
                    if (parent) {
                        parts.push((parent.innerText || '').slice(0, 140));
                    } else if (el.parentElement && el.parentElement.parentElement) {
                        const gp = el.parentElement.parentElement;
                        const gpText = (gp.innerText || '').trim();
                        if (gpText.length <= 120) parts.push(gpText);
                    }
                    return parts.join(' ').toLowerCase();
                }"""
            )
            or ""
        )
    except Exception:
        return ""


def _fill_frame_fields(
    frame: Frame,
    profile: dict,
    tracked_fields: list,
    pack: dict | None = None,
) -> tuple[int, bool]:
    pdf_attached = _upload_tailored_pdf_in_frame(frame, pack)
    fields = frame.locator(FIELD_SELECTOR)
    try:
        count = fields.count()
    except Exception:
        return 0, pdf_attached

    visible_fields = []
    for index in range(count):
        field = fields.nth(index)
        try:
            if field.is_visible() and field.is_editable():
                visible_fields.append(field)
        except Exception:
            continue

    field_meta: list[tuple[Locator, str, str, str]] = []
    has_application_field = pdf_attached
    for field in visible_fields:
        try:
            field_type = (field.get_attribute("type") or "").lower()
            attrs_text = _field_attrs_text(field)
            label_txt = _field_label_text(field)
            combined_attrs = f"{attrs_text} {label_txt}".strip()
            field_meta.append((field, field_type, attrs_text, combined_attrs))
        except Exception:
            continue
        if not has_application_field and (
            field_type in {"email", "tel"}
            or re.search(
                r"email|correo|phone|telefono|teléfono|first.?name|last.?name|full.?name|linkedin|github|resume|cv",
                combined_attrs,
            )
        ):
            has_application_field = True
    if not has_application_field:
        return 0, pdf_attached

    filled = 0
    learned_fields = profile.setdefault("learned_fields", {})
    for field, field_type, attrs_text, combined_attrs in field_meta:
        try:
            if field.get_attribute("data-local-autofill-tracked") == "true":
                continue
            tag_name = field.evaluate("el => el.tagName.toLowerCase()")
            learned_key = _normalize_field_key(field)
            profile_key = _match_profile_key(attrs_text, field_type) or _match_profile_key(combined_attrs, field_type)

            value = None
            is_tailored_answer = False
            if tag_name == "textarea":
                value = _pick_tailored_textarea(combined_attrs, pack)
                if value:
                    is_tailored_answer = True
                elif profile_key is None:
                    profile_key = "resume_summary"
                    value = profile.get(profile_key)
            else:
                value = profile.get(profile_key) if profile_key else None
                if not value and learned_key:
                    value = learned_fields.get(learned_key)

            if value and _is_garbage_value(value, field_type, profile_key):
                value = None
            if value:
                try:
                    current_value = field.input_value().strip()
                except Exception:
                    current_value = ""
                is_phone_prefix_only = (
                    profile_key == "phone"
                    and bool(re.match(r"^\+?\d{1,4}$", current_value))
                )
                if not current_value or is_phone_prefix_only or _is_garbage_value(current_value, field_type, profile_key):
                    field.fill(str(value))
                    filled += 1
            field.evaluate("el => el.dataset.localAutofillTracked = 'true'")
            # No sobrescribir learned_fields globales con respuestas adaptadas por empresa
            if not is_tailored_answer and tag_name != "textarea":
                tracked_fields.append((field, profile_key, learned_key))
        except Exception:
            continue
    return filled, pdf_attached


def _is_profile_in_use(profile_dir: str) -> bool:
    """Detecta si otro proceso de Chrome/Chromium mantiene abierto el perfil.

    En Windows, Chromium bloquea de forma exclusiva el archivo 'lockfile' mientras
    corre. Si intentamos lanzar otro Playwright sobre ese mismo perfil, Chrome solo
    inyecta una pestana 'about:blank' en la ventana existente y cierra el proceso
    nuevo (TargetClosedError). Detectar el bloqueo evita ese fallo.
    """
    if not os.path.isdir(profile_dir):
        return False
    lockfile = os.path.join(profile_dir, "lockfile")
    if os.path.exists(lockfile):
        try:
            with open(lockfile, "r+b"):
                pass
        except PermissionError:
            return True
        except OSError as error:
            if getattr(error, "winerror", None) in (32, 33):
                return True
    return False


def _clear_stale_locks(profile_dir: str) -> None:
    """Borra bloqueos de perfil huerfanos (Singleton* / lockfile) antes de lanzar."""
    if not os.path.isdir(profile_dir):
        return
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
        try:
            os.remove(os.path.join(profile_dir, name))
        except OSError:
            pass


def _try_open_in_existing_window(apply_url: str, pack_path: str | None = None) -> bool:
    """Si ya hay una ventana de Autofill activa, le pide abrir la URL en una pestana nueva."""
    if not os.path.isfile(_BRIDGE_FILE):
        return False
    try:
        with open(_BRIDGE_FILE, "r", encoding="utf-8") as handle:
            info = json.load(handle)
        port = int(info["port"])
        token = str(info["token"])
    except Exception:
        return False

    body = json.dumps({"url": apply_url, "pack_path": pack_path or "", "token": token}).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/open",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=1.5) as response:
            return response.status == HTTPStatus.OK
    except Exception:
        return False


def _start_bridge_server(pending_items: "queue.Queue[tuple[str, str]]") -> tuple[ThreadingHTTPServer, str]:
    """Expone un mini-servidor local para recibir nuevas URLs (+ pack Career-Ops) y abrirlas en pestanas."""
    token = secrets.token_hex(16)

    class _BridgeHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:
            if self.path != "/open":
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16384:
                    raise ValueError("invalid length")
                payload = json.loads(self.rfile.read(length))
                if payload.get("token") != token:
                    self.send_error(HTTPStatus.FORBIDDEN)
                    return
                url = str(payload.get("url", "")).strip()
                pack_path = str(payload.get("pack_path", "")).strip()
                if urlparse(url).scheme not in {"http", "https"}:
                    self.send_error(HTTPStatus.BAD_REQUEST)
                    return
                pending_items.put((url, pack_path))
                resp = b'{"ok":true}'
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)
            except Exception:
                self.send_error(HTTPStatus.BAD_REQUEST)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _BridgeHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    tmp_path = f"{_BRIDGE_FILE}.{os.getpid()}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump({"port": server.server_port, "pid": os.getpid(), "token": token}, handle)
    os.replace(tmp_path, _BRIDGE_FILE)
    return server, token


def _stop_bridge_server(server: ThreadingHTTPServer | None, token: str) -> None:
    if server is not None:
        try:
            server.shutdown()
            server.server_close()
        except Exception:
            pass
    try:
        if os.path.isfile(_BRIDGE_FILE):
            with open(_BRIDGE_FILE, "r", encoding="utf-8") as handle:
                info = json.load(handle)
            if info.get("token") == token:
                os.remove(_BRIDGE_FILE)
    except Exception:
        pass


def _launch_browser(p, base_profile: str):
    """Abre el navegador sin colisionar con perfiles ya en uso.

    Devuelve (contexto, temp_profile_dir). Si el perfil persistente esta ocupado
    por una ventana previa sin puente, abre un perfil temporal limpio en vez de
    inyectar pestanas 'about:blank' en la ventana vieja.
    """
    pw_profile = base_profile + "_pw"
    launch_kwargs = {
        "headless": False,
        "chromium_sandbox": True,
        "args": list(_STEALTH_ARGS),
        "ignore_default_args": ["--enable-automation"],
        "user_agent": _REAL_USER_AGENT,
    }
    last_error = None

    if not _is_profile_in_use(pw_profile):
        _clear_stale_locks(pw_profile)
        try:
            return p.chromium.launch_persistent_context(pw_profile, **launch_kwargs), None
        except Exception as error:
            last_error = error

    chrome_path = _chrome_executable()
    if chrome_path and not _is_profile_in_use(base_profile):
        _clear_stale_locks(base_profile)
        try:
            return (
                p.chromium.launch_persistent_context(
                    base_profile,
                    executable_path=chrome_path,
                    **launch_kwargs,
                ),
                None,
            )
        except Exception as error:
            last_error = error

    # Ambos perfiles persistentes estan ocupados (p.ej. una ventana previa abierta):
    # usamos un perfil temporal aislado para abrir la oferta sin quedar en about:blank.
    temp_profile = tempfile.mkdtemp(prefix="autofill_session_")
    try:
        return p.chromium.launch_persistent_context(temp_profile, **launch_kwargs), temp_profile
    except Exception as error:
        if chrome_path:
            try:
                return (
                    p.chromium.launch_persistent_context(
                        temp_profile,
                        executable_path=chrome_path,
                        **launch_kwargs,
                    ),
                    temp_profile,
                )
            except Exception as chrome_error:
                shutil.rmtree(temp_profile, ignore_errors=True)
                raise chrome_error from error
        shutil.rmtree(temp_profile, ignore_errors=True)
        raise (error or last_error)


def launch_and_prefill(apply_url: str, profile: dict, pack_path: str | None = None) -> None:
    if _try_open_in_existing_window(apply_url, pack_path):
        print("[autofill] Oferta abierta en una nueva pestana de la ventana de Autofill activa.")
        return

    learned_fields = profile.setdefault("learned_fields", {})
    tracked_fields: list = []  # (field, profile_key, learned_key)
    browser_profile = os.path.join(os.path.dirname(__file__), "chrome_profile")
    pending_items: "queue.Queue[tuple[str, str]]" = queue.Queue()
    page_packs: dict[int, dict | None] = {}
    page_pdf_done: dict[int, bool] = {}
    bridge_server: ThreadingHTTPServer | None = None
    bridge_token = ""
    temp_profile_dir: str | None = None

    with sync_playwright() as p:
        try:
            browser, temp_profile_dir = _launch_browser(p, browser_profile)
        except Exception as error:
            print(
                "[autofill] No se pudo abrir el navegador de autorrelleno. "
                "Ejecuta 'playwright install chromium' o cierra las ventanas de Chrome de "
                f"'chrome_profile' y reintenta. Detalle: {str(error)[:200]}"
            )
            return

        browser.add_init_script(_STEALTH_INIT_SCRIPT)
        browser.add_init_script(
            """
            document.addEventListener('click', event => {
                const element = event.target.closest('a, button, input[type="submit"]');
                const label = (element?.innerText || element?.value || '').toLowerCase();
                if (/(apply|application|postul|solicitar|enviar propuesta|cotizar|submit)/.test(label)) {
                    document.documentElement.dataset.autofillApplicationStarted = 'true';
                }
            }, true);
            """
        )
        try:
            try:
                bridge_server, bridge_token = _start_bridge_server(pending_items)
            except Exception as error:
                print(f"[autofill] Advertencia iniciando puente de pestanas: {str(error)[:120]}")

            page = browser.pages[0] if browser.pages else browser.new_page()
            initial_pack = _load_pack(pack_path)
            page_packs[id(page)] = initial_pack
            try:
                page.goto(apply_url, wait_until="domcontentloaded", timeout=30000)
                page.bring_to_front()
            except Exception as error:
                print(f"[autofill] No se pudo navegar a la oferta: {str(error)[:200]}")
                return
            try:
                page.wait_for_load_state("networkidle", timeout=10000)
            except PlaywrightTimeoutError:
                pass

            try:
                current_url = page.url or ""
            except Exception:
                current_url = ""
            if not current_url or current_url.startswith("about:blank"):
                print(
                    "[autofill] La navegación no avanzó (quedó en about:blank). "
                    "Suele ser un bloqueo anti-bot o el perfil de Chrome en uso. "
                    "Cierra las ventanas de Chrome de 'chrome_profile' y reintenta."
                )
                return

            challenge_announced = False
            last_scan_ts = 0.0

            while True:
                while True:
                    try:
                        queued_url, queued_pack_path = pending_items.get_nowait()
                    except queue.Empty:
                        break
                    try:
                        new_page = browser.new_page()
                        page_packs[id(new_page)] = _load_pack(queued_pack_path)
                        new_page.bring_to_front()
                        new_page.goto(queued_url, wait_until="domcontentloaded", timeout=30000)
                    except Exception as error:
                        print(f"[autofill] No se pudo abrir {queued_url}: {str(error)[:200]}")

                try:
                    browser_pages = browser.pages
                except Exception:
                    break
                open_pages = []
                for candidate in browser_pages:
                    try:
                        if not candidate.is_closed():
                            open_pages.append(candidate)
                    except Exception:
                        continue
                if not open_pages:
                    break

                now = time.monotonic()
                if now - last_scan_ts >= 1.0:
                    last_scan_ts = now
                    for open_page in open_pages:
                        if _is_bot_challenge(open_page):
                            if not challenge_announced:
                                challenge_announced = True
                                print(
                                    "[autofill] La pagina muestra una verificacion anti-bot. "
                                    "Resuelvela a mano en la ventana; el autofill rellenara el "
                                    "formulario apenas desaparezca."
                                )
                            continue
                        tab_pack = page_packs.get(id(open_page)) or initial_pack
                        try:
                            frames = open_page.frames
                        except Exception:
                            continue
                        for frame in frames:
                            try:
                                _, attached = _fill_frame_fields(frame, profile, tracked_fields, pack=tab_pack)
                                if attached:
                                    page_pdf_done[id(open_page)] = True
                            except Exception:
                                continue
                        if tab_pack:
                            _inject_career_ops_banner(open_page, tab_pack, page_pdf_done.get(id(open_page), False))

                    profile_changed = False
                    for field, profile_key, learned_key in tracked_fields:
                        try:
                            current_value = field.input_value().strip()
                        except Exception:
                            continue
                        if not current_value:
                            continue
                        if _is_garbage_value(current_value, "", profile_key):
                            continue
                        if profile_key and profile.get(profile_key) != current_value:
                            profile[profile_key] = current_value
                            profile_changed = True
                        elif not profile_key and learned_key and learned_fields.get(learned_key) != current_value:
                            learned_fields[learned_key] = current_value
                            profile_changed = True
                    if profile_changed:
                        save_profile(profile)

                try:
                    open_pages[0].wait_for_timeout(300)
                except Exception:
                    break
        finally:
            _stop_bridge_server(bridge_server, bridge_token)
            try:
                browser.close()
            except Exception:
                pass
            if temp_profile_dir:
                shutil.rmtree(temp_profile_dir, ignore_errors=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Autofill asistido Career-Ops (nunca envia el formulario).")
    parser.add_argument("apply_url", help="URL de la oferta o formulario ATS")
    parser.add_argument("--pack", default="", help="Ruta al JSON del pack Career-Ops (CV PDF + respuestas)")
    cli_args = parser.parse_args()
    profile = load_profile()
    launch_and_prefill(cli_args.apply_url, profile, pack_path=cli_args.pack or None)
