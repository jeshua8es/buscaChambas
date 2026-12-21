const processedFields = new WeakSet();
let profile = null;
let fillTimer = null;
let lastProfileAttempt = 0;

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message.type !== "fillNow") return false;
    runAutofill().then(sendResponse);
    return true;
});

async function loadProfile() {
    const now = Date.now();
    if (profile || now - lastProfileAttempt < 5000) return profile;
    lastProfileAttempt = now;
    const response = await chrome.runtime.sendMessage({ type: "getProfile" });
    if (response && response.profile) profile = response.profile;
    return profile;
}

async function runAutofill() {
    try {
        const currentProfile = await loadProfile();
        if (!currentProfile) return { count: 0 };
        const count = await fillApplicationFields(currentProfile);
        if (count > 0) chrome.runtime.sendMessage({ type: "fieldsFilled", count });
        return { count };
    } catch (error) {
        console.debug("Autocompletado local pendiente:", error);
        return { count: 0, error: String(error) };
    }
}

function scheduleAutofill() {
    clearTimeout(fillTimer);
    fillTimer = setTimeout(runAutofill, 750);
}

new MutationObserver(scheduleAutofill).observe(document.documentElement, {
    childList: true,
    subtree: true,
});
window.addEventListener("pageshow", scheduleAutofill);
document.addEventListener("focusin", scheduleAutofill);
scheduleAutofill();
setTimeout(runAutofill, 2000);

async function fillApplicationFields(currentProfile) {
    const textFields = document.querySelectorAll(
        'input[type="email"], input[type="tel"], input[type="url"], input[type="text"], input:not([type]), textarea'
    );
    const selects = document.querySelectorAll("select");
    const radioFields = document.querySelectorAll('input[type="radio"]');
    const comboboxes = document.querySelectorAll('[role="combobox"], button[aria-haspopup="listbox"]');
    const learnedFields = currentProfile.learned_fields || {};
    const nameParts = (currentProfile.full_name || "").trim().split(/\s+/);
    let filled = 0;

    for (const field of textFields) {
        if (processedFields.has(field) || !isUsable(field)) continue;
        const type = (field.type || "").toLowerCase();
        const attributes = fieldContext(field);
        const normalized = (field.name || field.id || field.placeholder || "")
            .toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
        const key = profileKey(attributes, type, field.tagName);
        const value = profileValue(currentProfile, key, nameParts) || learnedFields[normalized];
        if (!value || isGarbageValue(value, type, key)) continue;
        // Si Chrome u otro autofill dejó un valor basura (IDs de tracking), lo corregimos.
        if (field.value && !isGarbageValue(field.value, type, key)) continue;
        setFieldValue(field, value);
        processedFields.add(field);
        filled += 1;
    }

    for (const field of selects) {
        if (processedFields.has(field) || !isUsable(field) || field.value) continue;
        const value = profileValue(currentProfile, profileKey(fieldContext(field), "select", "SELECT"), nameParts);
        if (value && selectOption(field, value)) {
            processedFields.add(field);
            filled += 1;
        }
    }

    for (const field of radioFields) {
        if (processedFields.has(field) || !isUsable(field) || field.checked) continue;
        const key = profileKey(fieldContext(field), "radio", "INPUT");
        const value = profileValue(currentProfile, key, nameParts);
        if ((typeof value === "boolean" && matchesBooleanOption(field, value)) ||
            (typeof value === "string" && matchesTextOption(field, value))) {
            field.click();
            processedFields.add(field);
            filled += 1;
        }
    }

    for (const field of comboboxes) {
        if (processedFields.has(field) || !isUsable(field)) continue;
        const key = profileKey(fieldContext(field), "combobox", field.tagName);
        const value = profileValue(currentProfile, key, nameParts);
        if (value !== null && value !== undefined && await selectComboboxOption(field, value)) {
            processedFields.add(field);
            filled += 1;
        }
    }
    return filled;
}

function isUsable(field) {
    return Boolean(field.offsetParent) && !field.disabled && !field.readOnly &&
        field.getAttribute("aria-disabled") !== "true";
}

function isGarbageValue(value, type, key) {
    const text = String(value).trim();
    if (!text) return true;
    const isName = key === "first_name" || key === "last_name" || key === "full_name";
    if (isName && /^\d+$/.test(text)) return true;
    if (type === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text)) return true;
    if ((type === "url" || key === "portfolio_url" || key === "github_url" || key === "linkedin_url") &&
        !/^https?:\/\//i.test(text)) return true;
    if ((type === "text" || !type) && /^\d{12,}$/.test(text)) return true;
    return false;
}

function fieldContext(field) {
    const labels = field.labels ? Array.from(field.labels).map(label => label.textContent) : [];
    const labelledBy = (field.getAttribute("aria-labelledby") || "").split(/\s+/)
        .map(id => {
            const element = document.getElementById(id);
            return element ? element.textContent : "";
        }).filter(Boolean);
    const nearbyText = [];
    let container = field;
    for (let level = 0; level < 4 && container.parentElement; level += 1) {
        container = container.parentElement;
        const question = container.querySelector(":scope > label, :scope > legend, :scope > [role='label']");
        if (question && question.textContent) nearbyText.push(question.textContent);
        if ((container.textContent || "").length < 350) nearbyText.push(container.textContent);
    }
    return [field.name, field.id, field.placeholder, field.getAttribute("aria-label"), ...labels, ...labelledBy, ...nearbyText]
        .filter(Boolean).join(" ").toLowerCase();
}

function profileKey(attributes, type, tagName) {
    attributes = attributes.replace(/[_-]+/g, " ");
    if (/consent|privacy|data policy|accommodation|compensation|salary expectation|how did you hear|experience with/.test(attributes)) return null;
    if (type === "email" || attributes.includes("email") || attributes.includes("correo")) return "email";
    if (type === "tel" || /phone|tel[eé]fono|celular/.test(attributes)) return "phone";
    if (/(first|given)[_ -]?name|nombre[_ -]?principal/.test(attributes)) return "first_name";
    if (/(last|family|sur)[_ -]?name|apellido/.test(attributes)) return "last_name";
    if (/where.*(located|based)|current.*location|\blocation\b/.test(attributes)) return "location_text";
    if (/\b(city|locality|ciudad)\b/.test(attributes)) return "city";
    if (/\b(state|province|region|department|departamento|nariño)\b/.test(attributes)) return "region";
    if (/\bcountry|pais|país\b/.test(attributes)) return "country";
    if (/years?.*(experience|experiencia)|(experience|experiencia).*years?/.test(attributes)) return "years_experience";
    if (/english|ingl[eé]s/.test(attributes)) return "english_level";
    if (/github/.test(attributes)) return "github_url";
    if (/linkedin/.test(attributes)) return "linkedin_url";
    if (/portfolio|website/.test(attributes) || type === "url") return "portfolio_url";
    if (/authorized.*work|work.*authorized|eligible.*work|right.*work/.test(attributes)) return "work_authorized_us";
    if (/sponsor|sponsorship|visa/.test(attributes)) return "requires_visa_sponsorship";
    if (/veteran/.test(attributes)) return "veteran";
    if (/disability|disabilit|discapacidad/.test(attributes)) return "disability";
    if (/gender|sex\b|genero|género/.test(attributes)) return "gender";
    if (/\bname\b|\bnombre\b/.test(attributes)) return "full_name";
    if (tagName === "TEXTAREA") {
        if (/cover|carta|letter/.test(attributes)) return "cover_letter";
        if (/why|motivat|interest|por qu[eé]|excited/.test(attributes)) return "why_company";
        return "resume_summary";
    }
    return null;
}

function profileValue(currentProfile, key, nameParts) {
    if (key === "first_name") return currentProfile.first_name || nameParts[0];
    if (key === "last_name") return currentProfile.last_name || nameParts.slice(1).join(" ");
    if (key === "location_text") {
        if (typeof currentProfile.location === "string" && currentProfile.location) return currentProfile.location;
        const location = currentProfile.location || {};
        return [location.city || currentProfile.city, location.region || currentProfile.region, location.country || currentProfile.country].filter(Boolean).join(", ");
    }
    if (["city", "region", "country"].includes(key)) {
        if (currentProfile[key]) return currentProfile[key];
        return (currentProfile.location && typeof currentProfile.location === "object") ? currentProfile.location[key] : null;
    }
    if (key === "cover_letter") return currentProfile.cover_letter || currentProfile.why_company || currentProfile.resume_summary || null;
    if (key === "why_company") return currentProfile.why_company || currentProfile.resume_summary || null;
    return key ? currentProfile[key] : null;
}

function setFieldValue(field, value) {
    field.focus();
    const prototype = field instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
    const setter = descriptor && descriptor.set;
    if (setter) setter.call(field, String(value));
    else field.value = String(value);
    field.dispatchEvent(new Event("input", { bubbles: true }));
    field.dispatchEvent(new Event("change", { bubbles: true }));
    field.blur();
}

function selectOption(field, value) {
    const normalizedValue = normalize(String(value));
    const option = Array.from(field.options).find(candidate =>
        normalize(candidate.value) === normalizedValue || normalize(candidate.textContent) === normalizedValue
    );
    if (!option) return false;
    field.value = option.value;
    field.dispatchEvent(new Event("input", { bubbles: true }));
    field.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
}

function matchesBooleanOption(field, value) {
    const context = fieldContext(field);
    const isYes = /(^|\W)(yes|true|si|sí)(\W|$)/.test(context) || ["true", "yes"].includes(field.value);
    const isNo = /(^|\W)(no|false)(\W|$)/.test(context) || ["false", "no"].includes(field.value);
    return value ? isYes : isNo;
}

function matchesTextOption(field, value) {
    return normalize(fieldContext(field)).split(/\W+/).includes(normalize(value));
}

function normalize(value) {
    return value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
}

async function selectComboboxOption(field, value) {
    field.click();
    await new Promise(resolve => setTimeout(resolve, 150));
    const expected = typeof value === "boolean" ? (value ? "yes" : "no") : String(value);
    const normalizedExpected = normalize(expected);
    const option = Array.from(document.querySelectorAll('[role="option"], [role="menuitem"]')).find(candidate =>
        candidate.offsetParent && (normalize(candidate.textContent) === normalizedExpected ||
            normalize(candidate.textContent).startsWith(`${normalizedExpected} `))
    );
    if (!option) {
        field.click();
        return false;
    }
    option.click();
    return true;
}