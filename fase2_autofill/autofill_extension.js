async function loadProfile() {
    const response = await fetch("http://127.0.0.1:8765/profile");
    if (!response.ok) throw new Error("No se pudo leer el perfil local.");
    return response.json();
}

async function updateBadge(tabId, text, color) {
    await chrome.action.setBadgeText({ tabId, text });
    await chrome.action.setBadgeBackgroundColor({ tabId, color });
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message.type === "getProfile") {
        loadProfile()
            .then(profile => sendResponse({ profile }))
            .catch(error => sendResponse({ error: String(error) }));
        return true;
    }
    if (message.type === "fieldsFilled" && sender.tab && sender.tab.id) {
        updateBadge(sender.tab.id, String(message.count), "#14663f");
    }
    return false;
});

chrome.action.onClicked.addListener(async(tab) => {
    try {
        let result;
        try {
            result = await chrome.tabs.sendMessage(tab.id, { type: "fillNow" });
        } catch (_missingContentScript) {
            await chrome.scripting.executeScript({
                target: { tabId: tab.id, allFrames: true },
                files: ["autofill_content.js"]
            });
            result = await chrome.tabs.sendMessage(tab.id, { type: "fillNow" });
        }
        await updateBadge(tab.id, String(result.count), "#14663f");
    } catch (error) {
        await updateBadge(tab.id, "!", "#b42318");
        console.error("Autocompletado no disponible:", error);
    }
});

async function fillApplicationFields(profile) {
    const textFields = document.querySelectorAll(
        'input[type="email"], input[type="tel"], input[type="url"], input[type="text"], input:not([type]), textarea'
    );
    const selects = document.querySelectorAll("select");
    const radioFields = document.querySelectorAll('input[type="radio"]');
    const comboboxes = document.querySelectorAll('[role="combobox"], button[aria-haspopup="listbox"]');
    const learnedFields = profile.learned_fields || {};
    const nameParts = (profile.full_name || "").trim().split(/\s+/);
    let filled = 0;

    for (const field of textFields) {
        if (!field.offsetParent || field.disabled || field.readOnly) continue;

        const type = (field.type || "").toLowerCase();
        const attributes = fieldContext(field);
        const normalized = (field.name || field.id || field.placeholder || "")
            .toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
        const key = profileKey(attributes, type, field.tagName);
        let value = profileValue(profile, key, nameParts);
        value = value || learnedFields[normalized];
        if (!value || isGarbageValue(value, type, key)) continue;
        if (field.value && !isGarbageValue(field.value, type, key)) continue;

        setFieldValue(field, value);
        filled += 1;
    }

    for (const field of selects) {
        if (!field.offsetParent || field.disabled || field.value) continue;
        const value = profileValue(profile, profileKey(fieldContext(field), "select", "SELECT"), nameParts);
        if (value && selectOption(field, value)) filled += 1;
    }

    for (const field of radioFields) {
        if (!field.offsetParent || field.disabled || field.checked) continue;
        const key = profileKey(fieldContext(field), "radio", "INPUT");
        const value = profileValue(profile, key, nameParts);
        if (typeof value === "boolean" && matchesBooleanOption(field, value)) {
            field.click();
            filled += 1;
        } else if (typeof value === "string" && matchesTextOption(field, value)) {
            field.click();
            filled += 1;
        }
    }

    for (const field of comboboxes) {
        if (!field.offsetParent || field.disabled || field.getAttribute("aria-disabled") === "true") continue;
        const key = profileKey(fieldContext(field), "combobox", field.tagName);
        const value = profileValue(profile, key, nameParts);
        if (value === null || value === undefined) continue;
        if (await selectComboboxOption(field, value)) filled += 1;
    }
    return filled;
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
            const labelledElement = document.getElementById(id);
            return labelledElement ? labelledElement.textContent : "";
        })
        .filter(Boolean);
    const nearbyText = [];
    let container = field;
    for (let level = 0; level < 4 && container.parentElement; level += 1) {
        container = container.parentElement;
        const question = container.querySelector(":scope > label, :scope > legend, :scope > [role='label']");
        if (question && question.textContent) nearbyText.push(question.textContent);
        if (container.textContent.length < 350) nearbyText.push(container.textContent);
    }
    return [field.name, field.id, field.placeholder, field.getAttribute("aria-label"), ...labels, ...labelledBy, ...nearbyText]
        .filter(Boolean).join(" ").toLowerCase();
}

function profileKey(attributes, type, tagName) {
    if (/consent|privacy|data policy|accommodation|compensation|salary expectation|how did you hear|experience with/.test(attributes)) return null;
    if (type === "email" || attributes.includes("email")) return "email";
    if (type === "tel" || attributes.includes("phone") || attributes.includes("tel")) return "phone";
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
    if (/\bname\b/.test(attributes)) return "full_name";
    if (tagName === "TEXTAREA") return "resume_summary";
    return null;
}

function profileValue(profile, key, nameParts) {
    if (key === "first_name") return nameParts[0];
    if (key === "last_name") return nameParts.slice(1).join(" ");
    if (key === "location_text") {
        const location = profile.location || {};
        return [location.city, location.region, location.country].filter(Boolean).join(", ");
    }
    if (key === "city" || key === "region" || key === "country") return profile.location && profile.location[key];
    return key ? profile[key] : null;
}

function setFieldValue(field, value) {
    field.focus();
    field.value = String(value);
    field.dispatchEvent(new Event("input", { bubbles: true }));
    field.dispatchEvent(new Event("change", { bubbles: true }));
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
    const isYes = /(^|\W)(yes|true|si|sí)(\W|$)/.test(context) || field.value === "true" || field.value === "yes";
    const isNo = /(^|\W)(no|false)(\W|$)/.test(context) || field.value === "false" || field.value === "no";
    return value ? isYes : isNo;
}

function matchesTextOption(field, value) {
    const context = fieldContext(field);
    return normalize(context).split(/\W+/).includes(normalize(value));
}

function normalize(value) {
    return value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
}

async function selectComboboxOption(field, value) {
    field.click();
    await new Promise(resolve => setTimeout(resolve, 100));
    const expected = typeof value === "boolean" ? (value ? "yes" : "no") : String(value);
    const option = Array.from(document.querySelectorAll('[role="option"], [role="menuitem"]')).find(candidate =>
        candidate.offsetParent && (normalize(candidate.textContent) === normalize(expected) ||
            normalize(candidate.textContent).startsWith(`${normalize(expected)} `))
    );
    if (!option) return false;
    option.click();
    return true;
}