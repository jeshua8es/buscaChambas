"""Autofill de formularios de postulacion que NUNCA envia el formulario.

Algunas ofertas ocultan "palabras secretas" para detectar bots que se postulan sin leer, por lo
que el envio debe hacerlo SIEMPRE un humano. Este script solo rellena los campos.
"""

import json
import os
import re
import sys

from playwright.sync_api import Frame, Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright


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
    if "name" in attrs_text or "nombre" in attrs_text:
        return "full_name"
    return None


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


def _fill_frame_fields(
    frame: Frame,
    profile: dict,
    tracked_fields: list,
) -> int:
    fields = frame.locator(FIELD_SELECTOR)
    try:
        count = fields.count()
    except Exception:
        return 0

    visible_fields = []
    for index in range(count):
        field = fields.nth(index)
        try:
            if field.is_visible() and field.is_editable():
                visible_fields.append(field)
        except Exception:
            continue

    # Deteccion de formulario protegida: si un campo desaparece a mitad de la
    # inspeccion, lo saltamos en vez de dejar que un TimeoutError tumbe todo.
    has_application_field = False
    for field in visible_fields:
        try:
            field_type = (field.get_attribute("type") or "").lower()
            attrs_text = _field_attrs_text(field)
        except Exception:
            continue
        if field_type in {"email", "tel"} or re.search(
            r"email|correo|phone|telefono|teléfono", attrs_text
        ):
            has_application_field = True
            break
    if not has_application_field:
        return 0

    filled = 0
    learned_fields = profile.setdefault("learned_fields", {})
    for field in visible_fields:
        try:
            if field.get_attribute("data-local-autofill-tracked") == "true":
                continue
            tag_name = field.evaluate("el => el.tagName.toLowerCase()")
            field_type = (field.get_attribute("type") or "").lower() if tag_name == "input" else ""
            attrs_text = _field_attrs_text(field)
            learned_key = _normalize_field_key(field)
            profile_key = _match_profile_key(attrs_text, field_type)
            if tag_name == "textarea" and profile_key is None:
                profile_key = "resume_summary"
            value = profile.get(profile_key) if profile_key else None
            if not value and learned_key:
                value = learned_fields.get(learned_key)
            if value and not field.input_value().strip():
                field.fill(str(value))
                filled += 1
            field.evaluate("el => el.dataset.localAutofillTracked = 'true'")
            tracked_fields.append((field, profile_key, learned_key))
        except Exception:
            continue
    return filled


def _clear_stale_locks(profile_dir: str) -> None:
    """Borra bloqueos de perfil huerfanos (Singleton*) antes de lanzar.

    Cuando un autofill previo queda colgado y se mata a la fuerza, Chromium deja los
    archivos SingletonLock/Cookie/Socket. Si no se limpian, el siguiente
    launch_persistent_context puede abrir una ventana y fallar, dejando ventanas
    huerfanas (el sintoma de 'dos ventanas'). Limpiarlos lo evita.
    """
    if not os.path.isdir(profile_dir):
        return
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        try:
            os.remove(os.path.join(profile_dir, name))
        except OSError:
            pass


def _launch_browser(p, base_profile: str):
    """Abre el navegador de forma robusta y con senales anti-deteccion reducidas.

    Preferimos el Chromium propio de Playwright con un perfil PROPIO ('pw_profile'): independiente
    del Chrome del usuario y sin colisiones. Fallback: Chrome del sistema con su perfil.
    """
    pw_profile = base_profile + "_pw"
    _clear_stale_locks(pw_profile)
    _clear_stale_locks(base_profile)
    try:
                return p.chromium.launch_persistent_context(
            pw_profile,
            headless=False,
            chromium_sandbox=True,
            args=list(_STEALTH_ARGS),
            ignore_default_args=["--enable-automation"],
            user_agent=_REAL_USER_AGENT,
        )
    except Exception as first_error:
        chrome_path = _chrome_executable()
        if not chrome_path:
            raise first_error
        return p.chromium.launch_persistent_context(
            base_profile,
            executable_path=chrome_path,
            headless=False,
            chromium_sandbox=True,
            args=list(_STEALTH_ARGS),
            ignore_default_args=["--enable-automation"],
            user_agent=_REAL_USER_AGENT,
        )


def launch_and_prefill(apply_url: str, profile: dict) -> None:
    learned_fields = profile.setdefault("learned_fields", {})
    tracked_fields: list = []  # (field, profile_key, learned_key)
    browser_profile = os.path.join(os.path.dirname(__file__), "chrome_profile")

    with sync_playwright() as p:
        try:
            browser = _launch_browser(p, browser_profile)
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
            page = browser.pages[0] if browser.pages else browser.new_page()
            try:
                page.goto(apply_url)
            except Exception as error:
                print(f"[autofill] No se pudo navegar a la oferta: {str(error)[:200]}")
                try:
                    browser.close()
                except Exception:
                    pass
                return
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except PlaywrightTimeoutError:
                pass

            # Salvaguarda: si la navegación no avanzó y seguimos en about:blank (perfil
            # bloqueado o challenge anti-bot), no entramos al bucle infinito de autofill:
            # cerramos y avisamos para no dejar el perfil y el proceso colgados.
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
                try:
                    browser.close()
                except Exception:
                    pass
                return

            challenge_announced = False

            # Vigila continuamente todas las pestanas y marcos. Los ATS suelen abrir una pagina
            # nueva o renderizar el formulario despues del clic en "Apply".
            while True:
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
                for open_page in open_pages:
                    # No tocamos la pagina si es un challenge anti-bot (rompe el reto de Cloudflare).
                    if _is_bot_challenge(open_page):
                        if not challenge_announced:
                            challenge_announced = True
                            print(
                                "[autofill] La pagina muestra una verificacion anti-bot. "
                                "Resuelvela a mano en la ventana; el autofill rellenara el "
                                "formulario apenas desaparezca."
                            )
                        continue
                    try:
                        frames = open_page.frames
                    except Exception:
                        continue
                    for frame in frames:
                        try:
                            _fill_frame_fields(frame, profile, tracked_fields)
                        except Exception:
                            continue

                profile_changed = False
                for field, profile_key, learned_key in tracked_fields:
                    try:
                        current_value = field.input_value().strip()
                    except Exception:
                        continue
                    if not current_value:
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
                    open_pages[0].wait_for_timeout(1000)
                except Exception:
                    break
        finally:
            try:
                browser.close()
            except Exception:
                pass


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python autofill.py <apply_url>")
        sys.exit(1)
    apply_url = sys.argv[1]
    profile = load_profile()
    launch_and_prefill(apply_url, profile)
