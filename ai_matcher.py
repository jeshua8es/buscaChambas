"""Motor local de AI Match semantico dual-track (Full-Stack + E-Commerce & AI Automation)
integrado con la escala Career-Ops (1.0 - 5.0) y deteccion de Knock-Outs.

Evalua cada oferta contra el perfil dual de Andres Caicedo (`candidate_profile.yaml` +
ambos CVs en `career-ops/cvs/`), combinando:
  1. Coincidencia semantica por clusters de stack (Full-Stack core / AI Automation / E-Commerce)
     + similitud coseno contra el resumen profesional dual del candidato.
  2. Clasificacion automatica del CV ideal para la vacante:
     - `fullstack` (💻 CV Full-Stack)
     - `ecommerce` (🛒 CV E-Com & IA)
     - `hybrid` (⚡ CV Hibrido)
  3. Alineacion de rol y seniority (Senior / Tech Lead / Architect / E-Commerce / AI Automation).
  4. Senales de mercado USA / salario USD / timezone Americas / empresas nearshore-EOR.
  5. Confianza de elegibilidad Colombia/LATAM y alertas de Knock-Out ('US-only', 'no sponsorship').
  6. Calificacion en escala 0-100 y escala Career-Ops 1.0-5.0 con veredicto accionable.
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from functools import lru_cache
from typing import Any

import yaml

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CANDIDATE_PROFILE_PATH = os.path.join(BASE_DIR, "candidate_profile.yaml")
AUTOFILL_PROFILE_PATH = os.path.join(BASE_DIR, "fase2_autofill", "profile_data.json")

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "you", "your", "our", "are",
    "will", "have", "has", "been", "into", "over", "more", "about", "work", "working",
    "team", "teams", "role", "position", "job", "company", "experience", "years", "using",
    "build", "building", "para", "con", "los", "las", "una", "uno", "del", "que", "por",
    "como", "mas", "más", "sobre", "equipo", "trabajo", "remoto", "remote",
}

_TOKEN_RE = re.compile(r"[a-z0-9+#\.]{2,}")

# Fuentes predominantemente internacionales (USA, Europa, UK, Canadá, Remote-First Global).
_US_HEAVY_SOURCES = {
    "ats",
    "hn_hiring",
    "europe_tech",
    "remotefirstjobs",
    "remoteok",
    "himalayas",
    "remotive",
    "arbeitnow",
    "rwfa",
    "4dayweek",
    "aidevboard",
    "jobspresso",
    "nodesk",
}

_EXPLICIT_COLOMBIA_LATAM = (
    "colombia",
    "latam",
    "latin america",
    "latinoamerica",
    "latinoamérica",
    "south america",
    "sudamerica",
    "sudamérica",
    "bogota",
    "bogotá",
    "medellin",
    "medellín",
)

# Roles/dominios ajenos al perfil real de Andres: evitan falsos positivos (p.ej. Bioinformatics,
# C++ kernel, iOS/Swift, Salesforce, hardware, photo/video editing, anime) cuando no hay stack real.
_OFF_DOMAIN_TITLE_TRAPS = (
    "bioinformatics",
    "genomics",
    "computational biologist",
    "research scientist",
    "machine learning scientist",
    "data scientist",
    "embedded",
    "firmware",
    "hardware engineer",
    "asic",
    "fpga",
    "robotics",
    "ios engineer",
    "ios developer",
    "swift developer",
    "android engineer",
    "android developer",
    "kotlin developer",
    "mobile developer",
    "flutter developer",
    "react native",
    "salesforce",
    "sap ",
    "abap",
    "mainframe",
    "cobol",
    "unity developer",
    "unreal engine",
    "game developer",
    "c++ engineer",
    "c++ developer",
    "rust engineer",
    "rust developer",
    "golang engineer",
    "go engineer",
    "java engineer",
    "java developer",
    "spring boot",
    "ruby on rails",
    "rails engineer",
    "clojure",
    "elixir",
    "scala engineer",
    "splunk",
    "servicenow",
    "hrsd",
    "cloud infrastructure",
    "site reliability",
    "sre ",
    "kubernetes engineer",
    "security engineer",
    "security software engineer",
    "infosec",
    "penetration tester",
    "mandarin",
    "cantonese",
    "japanese speaker",
    "german speaker",
    "french speaker",
    "developer advocate",
    "devrel",
    "account executive",
    "sales executive",
    "sales manager",
    "sales representative",
    "product manager",
    "project manager",
    "program manager",
    "recruiter",
    "talent acquisition",
    "copywriter",
    "content writer",
    "video editor",
    "photo",
    "anime",
    "tiktok",
    "youtube",
    "influencer",
    "journalism",
    "event manager",
    "events ",
    "graphic designer",
    "ui/ux designer",
    "product designer",
    "financial manager",
    "finance manager",
    "financial analyst",
    "accountant",
    "accounting",
    "controller",
    "treasury",
    "tax manager",
    "partnerships",
    "business development",
    "customer success",
    "customer support",
    "support specialist",
    "legal counsel",
    "attorney",
    "lawyer",
    "paralegal",
    "human resources",
    "people operations",
    "hr manager",
    "office manager",
    "executive assistant",
    "administrative assistant",
    "supply chain",
    "procurement",
    "logistics manager",
    "clinical",
    "nurse",
    "physician",
    "medical director",
    "pharmacist",
)

_ENGINEERING_TITLE_MARKERS = (
    "engineer",
    "developer",
    "architect",
    "programmer",
    "full-stack",
    "fullstack",
    "full stack",
    "backend",
    "frontend",
    "shopify",
    "wordpress",
    "automation",
    "devops",
    "tech lead",
    "technical lead",
    "software",
)

_DIRECT_APPLY_SOURCES = {
    "ats",
    "linkedin",
    "hn_hiring",
    "europe_tech",
    "remoteok",
    "himalayas",
    "getonbrd",
    "remotive",
    "arbeitnow",
    "workingnomads",
    "jobspresso",
    "nodesk",
    "remotefirstjobs",
    "rwfa",
    "4dayweek",
    "aidevboard",
    "github",
    "torre",
}

_PAID_CREDIT_SOURCES = {"freelancer", "truelancer", "peoplehour", "workana"}
_PAYWALL_SOURCES = {"wwr"}


def _tokenize(text: str) -> Counter[str]:
    tokens = [t.strip(".") for t in _TOKEN_RE.findall((text or "").lower())]
    return Counter(t for t in tokens if len(t) >= 2 and t not in _STOPWORDS)


def _cosine_similarity(vec_a: Counter[str], vec_b: Counter[str]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    common = set(vec_a) & set(vec_b)
    if not common:
        return 0.0
    dot = sum(vec_a[t] * vec_b[t] for t in common)
    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _contains_term(haystack: str, term: str) -> bool:
    t = term.lower().strip()
    if not t:
        return False
    if len(t) <= 3 and t.isalpha():
        return re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", haystack) is not None
    return t in haystack


@lru_cache(maxsize=1)
def load_candidate_profile() -> dict[str, Any]:
    profile: dict[str, Any] = {}
    if os.path.isfile(CANDIDATE_PROFILE_PATH):
        try:
            with open(CANDIDATE_PROFILE_PATH, "r", encoding="utf-8") as handle:
                profile = yaml.safe_load(handle) or {}
        except Exception as error:
            print(f"[ai_matcher] advertencia leyendo candidate_profile.yaml: {error}")

    bio_parts = [str((profile.get("candidate") or {}).get("summary") or "")]
    if os.path.isfile(AUTOFILL_PROFILE_PATH):
        try:
            with open(AUTOFILL_PROFILE_PATH, "r", encoding="utf-8") as handle:
                autofill_data = json.load(handle)
            learned = autofill_data.get("learned_fields") or {}
            for val in learned.values():
                if isinstance(val, str) and len(val) > 80:
                    bio_parts.append(val)
        except Exception:
            pass

    profile["_bio_vector"] = _tokenize(" ".join(bio_parts))
    return profile


def detect_knockout_warning(text: str, location_text: str = "") -> str:
    """Detecta trampas US-only / sin patrocinio / residencia exclusiva (estilo Career-Ops)."""
    profile = load_candidate_profile()
    traps = profile.get("us_only_traps") or []
    combined = f"{location_text} {text}".lower()
    matched = [trap for trap in traps if trap in combined]
    if not matched:
        return ""
    if any(marker in combined for marker in _EXPLICIT_COLOMBIA_LATAM):
        return ""
    return f"Posible Knock-Out ({matched[0]})"


def parse_max_monthly_usd(salary_text: str) -> float | None:
    """Estima el tope mensual en USD a partir de texto salarial ($3k/mo, $60k/yr, $25/hr)."""
    raw = (salary_text or "").strip()
    if not raw or not ("$" in raw or "usd" in raw.lower()):
        return None
    low = raw.lower()
    if any(curr in low for curr in ("cop", "mxn", "ars", "brl", "clp", "pen", "inr", "₹", "£", "gbp")):
        if "usd" not in low:
            return None
    nums = re.findall(r"(?:\$|usd\s*)?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(k)?", low)
    values: list[float] = []
    for num_str, k_suffix in nums:
        try:
            val = float(num_str.replace(",", ""))
        except ValueError:
            continue
        if k_suffix:
            val *= 1000.0
        if val > 0:
            values.append(val)
    if not values:
        return None
    top_val = max(values)
    if any(tok in low for tok in ("/hr", "per hour", "hourly", "/hour", "an hour")):
        return round(top_val * 160.0, 1)
    if any(tok in low for tok in ("/mo", "per month", "monthly", "/month", "mensual", "/mes")):
        return round(top_val, 1)
    if any(tok in low for tok in ("/yr", "per year", "yearly", "annual", "annually", "/year", "anual")):
        return round(top_val / 12.0, 1)
    # Heuristica cuando no indica periodo: >= 18000 suele ser anual; 150..17999 mensual; <= 150 por hora
    if top_val >= 18000:
        return round(top_val / 12.0, 1)
    if top_val <= 150:
        return round(top_val * 160.0, 1)
    return round(top_val, 1)


def get_salary_floor_usd(cv_track: str, profile: dict[str, Any] | None = None) -> int:
    """Devuelve el piso salarial mensual en USD segun el track: Product/Full-Stack $3500+, AI/E-Com $3000+."""
    cfg = ((profile or load_candidate_profile()).get("candidate") or {}).get("compensation") or {}
    fs_min = int(cfg.get("fullstack_min_monthly_usd") or 3500)
    ec_min = int(cfg.get("ecommerce_min_monthly_usd") or 3000)
    return ec_min if cv_track in {"ecommerce", "hybrid"} else fs_min


def is_us_only_trap(text: str, location_text: str = "") -> bool:
    """Detecta vacantes 'Remote' que en realidad exigen residencia/ciudadania exclusiva en EE. UU."""
    return bool(detect_knockout_warning(text, location_text))


def classify_cv_track(title_lower: str, full_text: str, profile: dict[str, Any]) -> tuple[str, str]:
    """Determina si el CV optimo es Full-Stack, E-Commerce & IA o Hibrido."""
    signals = profile.get("track_signals") or {}
    ecom_terms = signals.get("ecommerce_ai") or [
        "shopify", "woocommerce", "wordpress", "e-commerce", "ecommerce",
        "cro", "seo", "google ads", "n8n", "make.com", "ai automation",
        "chatgpt", "claude", "payment gateway", "catalog",
    ]
    fs_terms = signals.get("fullstack") or [
        "full-stack", "fullstack", "full stack", "laravel", "php",
        "django", "python", "vue", "react", "postgresql", "mysql",
        "backend", "frontend", "software engineer", "tech lead",
    ]

    # El titulo pesa x2.5 sobre el cuerpo
    ecom_hits = sum(2.5 if _contains_term(title_lower, t) else (1.0 if _contains_term(full_text, t) else 0.0) for t in ecom_terms)
    fs_hits = sum(2.5 if _contains_term(title_lower, t) else (1.0 if _contains_term(full_text, t) else 0.0) for t in fs_terms)

    if ecom_hits >= 2.5 and fs_hits >= 2.5 and abs(ecom_hits - fs_hits) <= 2.0:
        return "hybrid", "⚡ CV Product + AI"
    if ecom_hits > fs_hits and ecom_hits >= 2.0:
        return "ecommerce", "🤖 CV AI & E-Com"
    return "fullstack", "🚀 CV Product & Full-Stack"


def score_to_career_ops_grade(ai_pct: int, has_knockout: bool = False) -> tuple[float, str]:
    """Mapea el score 0-100 a la escala Career-Ops 1.0-5.0 con veredicto claro."""
    # 90+ -> 4.8-5.0, 72 -> 4.2, 54 -> 3.6, 38 -> 3.0, <38 -> 1.5-2.9
    grade = 1.0 + (ai_pct / 100.0) * 4.0
    if has_knockout:
        grade = min(grade, 2.5)
    grade = round(min(5.0, max(1.0, grade)), 1)

    if has_knockout:
        verdict = "⚠ Knock-Out"
    elif grade >= 4.0:
        verdict = f"🔥 {grade}/5 Aplicar Ya"
    elif grade >= 3.5:
        verdict = f"⭐ {grade}/5 Buen Fit"
    elif grade >= 3.0:
        verdict = f"👀 {grade}/5 Revisar"
    else:
        verdict = f"⏭ {grade}/5 Bajo Fit"
    return grade, verdict


def evaluate_job(
    job: Any,
    curated_weight: float = 0.0,
    history_score: float = 0.0,
    is_latam: bool = True,
    is_bilingual_flag: bool = False,
) -> dict[str, Any]:
    """Calcula el AI Match (0-100), track CV, escala Career-Ops 1-5 y motivos explicables."""
    profile = load_candidate_profile()
    title = (getattr(job, "title", "") or "").strip()
    company = (getattr(job, "company", "") or "").strip()
    location = (getattr(job, "location", "") or "").strip()
    tags = getattr(job, "tags", None) or []
    description = (getattr(job, "description", "") or "").strip()
    salary = (getattr(job, "salary", None) or "").strip()
    source = (getattr(job, "source", "") or "").strip().lower()

    title_lower = title.lower()
    full_text = f"{title} {company} {location} {' '.join(str(t) for t in tags)} {salary} {description}".lower()
    loc_and_tags = f"{location} {' '.join(str(t) for t in tags)}".lower()

    # Track ideal (Full-Stack vs E-Commerce & AI Automation vs Hibrido)
    cv_track, cv_track_label = classify_cv_track(title_lower, full_text, profile)
    knockout_warning = detect_knockout_warning(full_text, location)

    # 1) Coincidencia de skills por tiers + similitud coseno (0..38 pts)
    skills_cfg = profile.get("skills") or {}
    matched_core: list[str] = []
    matched_secondary: list[str] = []
    matched_ecom: list[str] = []

    for label, aliases in (skills_cfg.get("core") or {}).items():
        if any(_contains_term(full_text, alias) for alias in aliases):
            matched_core.append(label)
    for label, aliases in (skills_cfg.get("secondary") or {}).items():
        if any(_contains_term(full_text, alias) for alias in aliases):
            matched_secondary.append(label)
    for label, aliases in (skills_cfg.get("ecommerce_marketing") or {}).items():
        if any(_contains_term(full_text, alias) for alias in aliases):
            matched_ecom.append(label)

    # Evaluacion justa para AMBOS tracks: en vacantes ecommerce/AI automation,
    # los clusters ecommerce + AI automation pesan como core (0.34).
    if cv_track == "ecommerce":
        skill_raw = min(
            1.0,
            len(matched_ecom) * 0.34 + len(matched_secondary) * 0.24 + len(matched_core) * 0.22,
        )
    else:
        skill_raw = min(
            1.0,
            len(matched_core) * 0.32 + len(matched_secondary) * 0.18 + len(matched_ecom) * 0.24,
        )

    bio_sim = _cosine_similarity(profile.get("_bio_vector") or Counter(), _tokenize(full_text))
    semantic_norm = min(1.0, bio_sim / 0.26)
    if len(description) < 40:
        stack_score = max(skill_raw, semantic_norm * 0.85)
    else:
        stack_score = 0.72 * skill_raw + 0.28 * semantic_norm
    pts_stack = stack_score * 38.0

    # 2) Alineacion de rol y seniority (0..22 pts)
    roles_cfg = profile.get("target_roles") or {}
    high_roles = roles_cfg.get("high_priority") or []
    med_roles = roles_cfg.get("medium_priority") or []
    role_pts = 0.0
    if any(r in title_lower for r in high_roles):
        role_pts = 15.0
    elif any(r in title_lower for r in med_roles):
        role_pts = 11.0
    elif any(r in full_text for r in high_roles):
        role_pts = 9.0
    elif any(r in full_text for r in med_roles):
        role_pts = 6.0

    sen_cfg = profile.get("seniority_boost") or {}
    has_senior = any(s in title_lower for s in (sen_cfg.get("positive") or []))
    has_junior_trap = any(s in title_lower for s in (sen_cfg.get("negative") or []))
    if has_senior and not has_junior_trap:
        role_pts += 7.0
    elif has_junior_trap:
        role_pts = max(0.0, role_pts - 8.0)
    else:
        role_pts += 2.5
    pts_role = min(22.0, role_pts)

    # 3) Senal de mercado USA / salario USD / empresa curada (0..20 pts)
    us_signals = profile.get("us_market_signals") or []
    us_hits = sum(1 for sig in us_signals if _contains_term(full_text, sig))
    has_usd_salary = bool(salary) and ("$" in salary or "usd" in salary.lower())
    salary_floor_usd = get_salary_floor_usd(cv_track, profile)
    est_monthly_usd = parse_max_monthly_usd(salary) if has_usd_salary else None
    salary_below_floor = est_monthly_usd is not None and est_monthly_usd < salary_floor_usd
    salary_meets_floor = est_monthly_usd is not None and est_monthly_usd >= salary_floor_usd
    if source in _PAYWALL_SOURCES and not knockout_warning:
        knockout_warning = "WWR Pro paywall (busca la empresa directo sin pagar)"
    if salary_below_floor and not knockout_warning:
        knockout_warning = f"Salario bajo (${int(est_monthly_usd):,}/mes < piso ${salary_floor_usd:,}/mes)"
    is_us_market = (
        has_usd_salary
        or us_hits >= 1
        or curated_weight >= 0.65
        or source in _US_HEAVY_SOURCES
    )
    us_pts = 0.0
    if has_usd_salary and not salary_below_floor:
        us_pts += 9.0 if salary_meets_floor else 8.0
    if us_hits >= 2:
        us_pts += 7.0
    elif us_hits == 1 or source in _US_HEAVY_SOURCES:
        us_pts += 4.5
    if curated_weight > 0:
        us_pts += min(6.0, curated_weight * 6.5)
    elif history_score > 0:
        us_pts += min(4.0, history_score * 4.5)
    pts_us = min(20.0, us_pts)

    # 4) Confianza LATAM / Colombia (0..14 pts)
    explicit_latam = any(m in loc_and_tags for m in _EXPLICIT_COLOMBIA_LATAM) or any(
        m in title_lower for m in _EXPLICIT_COLOMBIA_LATAM
    )
    if explicit_latam:
        pts_latam = 14.0
    elif is_latam:
        pts_latam = 10.0
    else:
        pts_latam = 0.0

    # 5) Idioma bilingue / ingles profesional (0..6 pts)
    pts_lang = 6.0 if is_bilingual_flag else 2.5

    # 6) Guardia anti-falsos positivos (filosofia Career-Ops: evidencia real de stack)
    #    - Si el titulo pertenece a un dominio ajeno (Bioinformatics, iOS, C++, SRE, Anime/Video...)
    #      y NO hay fuerte evidencia del stack core/ecommerce del candidato, penalizamos fuerte.
    #    - Si no coincidio NINGUNA skill real de sus 2 CVs, cap en 52% para evitar falsos Top Match.
    real_skill_hits = len(matched_core) + len(matched_ecom) + (1 if any("AI / LLM" in s or "APIs" in s for s in matched_secondary) else 0)
    off_domain_hit = next((trap for trap in _OFF_DOMAIN_TITLE_TRAPS if trap in title_lower), "")
    title_has_eng_marker = any(m in title_lower for m in _ENGINEERING_TITLE_MARKERS)
    is_strict_off_domain = bool(off_domain_hit and not title_has_eng_marker)
    penalty = 0.0
    if is_strict_off_domain:
        penalty += 38.0
    elif off_domain_hit and len(matched_core) < 2 and len(matched_ecom) < 1:
        penalty += 28.0
    if source in _PAID_CREDIT_SOURCES and real_skill_hits == 0:
        penalty += 12.0

    raw_total = pts_stack + pts_role + pts_us + pts_latam + pts_lang - penalty
    if real_skill_hits == 0:
        raw_total = min(raw_total, 50.0)
    elif is_strict_off_domain:
        raw_total = min(raw_total, 36.0)
    elif off_domain_hit and len(matched_core) < 2 and len(matched_ecom) < 1:
        raw_total = min(raw_total, 48.0)

    total = round(min(100.0, max(0.0, raw_total)), 1)
    ai_pct = int(round(total))
    grade_5, verdict = score_to_career_ops_grade(ai_pct, bool(knockout_warning))

    if ai_pct >= 72 and not knockout_warning:
        tier = "top"
        badge = f"🔥 {ai_pct}% ({grade_5}/5)"
    elif ai_pct >= 54 and not knockout_warning:
        tier = "strong"
        badge = f"⭐ {ai_pct}% ({grade_5}/5)"
    elif ai_pct >= 38:
        tier = "good"
        badge = f"✓ {ai_pct}% ({grade_5}/5)"
    else:
        tier = "explore"
        badge = f"{ai_pct}% ({grade_5}/5)"

    matched_all = (matched_ecom + matched_secondary + matched_core) if cv_track == "ecommerce" else (matched_core + matched_secondary + matched_ecom)
    reasons: list[str] = []
    if matched_all:
        reasons.append("Stack: " + ", ".join(matched_all[:4]))
    if has_senior and not has_junior_trap:
        reasons.append("Senior/Lead")
    if has_usd_salary:
        reasons.append(f"Salario: {salary}")
    elif is_us_market:
        reasons.append("Mercado Internacional (USA/EU/UK/CA)")
    if explicit_latam:
        reasons.append("LATAM/Colombia explícito")
    elif is_latam:
        reasons.append("Remoto global")
    if curated_weight >= 0.7:
        reasons.append("Empresa top LATAM")
    if knockout_warning:
        reasons.append(f"⚠ {knockout_warning}")

    return {
        "ai_match_score": ai_pct,
        "ai_match_float": total,
        "ai_match_tier": tier,
        "ai_match_badge": badge,
        "ai_match_reasons": " · ".join(reasons) if reasons else "Perfil compatible remoto",
        "matched_skills": matched_all[:6],
        "is_us_market": is_us_market,
        "has_usd_salary": has_usd_salary,
        "salary": salary,
        "cv_track": cv_track,
        "cv_track_label": cv_track_label,
        "career_ops_grade": grade_5,
        "career_ops_verdict": verdict,
        "knockout_warning": knockout_warning,
        "is_off_domain": bool(off_domain_hit and len(matched_core) < 2 and len(matched_ecom) < 1),
    }


def compute_attack_priority(
    ai_match_score: float,
    hours_ago: float | None,
    source: str,
    knockout_warning: str = "",
    channel: str = "",
    is_colombia_eligible: bool = True,
) -> tuple[float, bool]:
    """Calcula Prioridad = Fit x Velocidad + Bono Postulacion Directa (sin creditos).

    Devuelve `(attack_priority, is_focus_target)`:
      - `is_focus_target=True` SOLO para ofertas elegibles desde Colombia/LATAM, sin Knock-Out
        y con buen match real (sin ruido ni trampas de ubicación).
    """
    src = (source or "").strip().lower()
    has_ko = bool(knockout_warning)
    if hours_ago is None:
        fresh_bonus = 0.0
    elif hours_ago <= 2.0:
        fresh_bonus = 26.0
    elif hours_ago <= 6.0:
        fresh_bonus = 18.0
    elif hours_ago <= 12.0:
        fresh_bonus = 10.0
    elif hours_ago <= 24.0:
        fresh_bonus = 4.0
    else:
        fresh_bonus = -6.0

    source_bonus = 0.0
    if src in _DIRECT_APPLY_SOURCES:
        source_bonus = 12.0
    elif src in _PAYWALL_SOURCES:
        source_bonus = -30.0
    elif src in _PAID_CREDIT_SOURCES:
        source_bonus = -14.0

    # Si el match es bajo (<50%), la frescura NO debe empujar basura al top.
    if ai_match_score < 50:
        fresh_bonus *= 0.2

    priority = ai_match_score + fresh_bonus + source_bonus
    if has_ko:
        priority -= 45.0
    if not is_colombia_eligible:
        priority -= 40.0

    # Umbral de la vista enfocada 'Para Atacar Hoy':
    #   - Obligatorio: elegible para Colombia/LATAM y sin Knock-Out
    #   - Empleo / Directo: >= 55% (>= 3.2/5)
    #   - Freelance con creditos: solo si >= 62% (>= 3.5/5) para filtrar ruido
    min_focus = 62.0 if src in _PAID_CREDIT_SOURCES else 55.0
    is_focus = is_colombia_eligible and (not has_ko) and (ai_match_score >= min_focus)
    return round(priority, 1), is_focus
