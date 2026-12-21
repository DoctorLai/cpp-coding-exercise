// Progressive enhancements for the C++ examples site: theme toggle, copy buttons, lesson filters, and translated
// interface text. Every page works without this script. The helpers are exported so that the tests in
// website/tests can run them against a simulated DOM.

export const STORAGE_PREFIX = "cpp-coding-exercise:";
export const DEFAULT_LANGUAGE = "en";
const PENDING_CLASS = "i18n-pending";
const LANGUAGE_CHANGE_EVENT = "site:languagechange";
const COPY_RESET_MS = 2000;
// Legacy or macro language subtags that browsers may still send.
const LANGUAGE_ALIASES = { in: "id", iw: "he", ji: "yi", no: "nb" };

/** Returns the localStorage key for a setting, prefixed with the site's name. */
export function storageKey(name) {
  return `${STORAGE_PREFIX}${name}`;
}

/** Reads a setting; storage can be missing or throw, for example in private browsing. */
export function readSetting(storage, name) {
  try {
    return storage?.getItem(storageKey(name)) ?? null;
  } catch {
    return null;
  }
}

/** Saves a setting and reports whether that worked. */
export function writeSetting(storage, name, value) {
  try {
    storage?.setItem(storageKey(name), value);
    return Boolean(storage);
  } catch {
    return false;
  }
}

/** Picks the supported language that best matches the user's preferred languages, in order. */
export function negotiateLanguage(requested, supported, fallback = DEFAULT_LANGUAGE) {
  const codes = new Map(supported.map((code) => [code.toLowerCase(), code]));
  for (const value of requested) {
    if (typeof value !== "string" || !value.trim()) {
      continue;
    }
    const tag = value.trim().toLowerCase().replaceAll("_", "-");
    if (codes.has(tag)) {
      return codes.get(tag);
    }
    const [primary, ...subtags] = tag.split("-");
    if (primary === "zh") {
      const simplified = subtags.includes("hans");
      const traditional = !simplified && subtags.some((subtag) => ["hant", "tw", "hk", "mo"].includes(subtag));
      const chinese = traditional ? "zh-tw" : "zh-cn";
      if (codes.has(chinese)) {
        return codes.get(chinese);
      }
    }
    const language = LANGUAGE_ALIASES[primary] ?? primary;
    if (codes.has(language)) {
      return codes.get(language);
    }
    for (const [lower, code] of codes) {
      if (lower.split("-")[0] === language) {
        return code;
      }
    }
  }
  return fallback;
}

/** Chooses the plural form of a message for a count, or returns a plain string unchanged. */
export function selectForm(message, count, locale) {
  if (typeof message === "string") {
    return message;
  }
  if (!message || typeof message !== "object") {
    return undefined;
  }
  let category = "other";
  if (typeof count === "number") {
    try {
      category = new Intl.PluralRules(locale).select(count);
    } catch {
      category = count === 1 ? "one" : "other";
    }
  }
  return typeof message[category] === "string" ? message[category] : message.other;
}

/** Splits a template such as "Showing {shown} of {total}" into text and placeholder parts. */
export function parseTemplate(template) {
  const parts = [];
  const pattern = /\{([a-z_]+)\}/g;
  let position = 0;
  for (const match of template.matchAll(pattern)) {
    parts.push({ text: template.slice(position, match.index) });
    parts.push({ name: match[1] });
    position = match.index + match[0].length;
  }
  parts.push({ text: template.slice(position) });
  return parts.filter((part) => part.name !== undefined || part.text);
}

function formatValue(value, locale) {
  if (typeof value === "number") {
    try {
      return new Intl.NumberFormat(locale).format(value);
    } catch {
      return String(value);
    }
  }
  return String(value);
}

/** Fills a template's placeholders with parameter values. */
export function formatText(template, params = {}, locale = DEFAULT_LANGUAGE) {
  return parseTemplate(template)
    .map((part) => {
      if (part.name === undefined) {
        return part.text;
      }
      return Object.hasOwn(params, part.name) ? formatValue(params[part.name], locale) : `{${part.name}}`;
    })
    .join("");
}

function parseJson(text, fallback) {
  if (!text) {
    return fallback;
  }
  try {
    const value = JSON.parse(text);
    return value && typeof value === "object" ? value : fallback;
  } catch {
    return fallback;
  }
}

function parseAttributeKeys(text) {
  return (text ?? "")
    .split(";")
    .map((pair) => pair.split("="))
    .filter(([name, key]) => name && key)
    .map(([name, key]) => [name.trim(), key.trim()]);
}

/** Replaces an element's content with a message, keeping its slot elements (links, code) in place. */
function renderMessage(doc, element, template, params, locale) {
  const slots = new Map();
  for (const child of element.children) {
    const name = child.getAttribute("data-i18n-slot");
    if (name) {
      slots.set(name, child);
    }
  }
  const nodes = parseTemplate(template).map((part) => {
    if (part.name === undefined) {
      return doc.createTextNode(part.text);
    }
    if (slots.has(part.name)) {
      return slots.get(part.name);
    }
    const value = Object.hasOwn(params, part.name) ? formatValue(params[part.name], locale) : `{${part.name}}`;
    return doc.createTextNode(value);
  });
  element.replaceChildren(...nodes);
}

/**
 * Translates the elements marked with data-i18n and data-i18n-attr. Translations are always inserted as text, never
 * as HTML. Passing null restores the shared 404 page's original English content.
 */
export function createTranslator(doc, pageMessages = {}) {
  const originals = new WeakMap();
  let current = null;

  function original(element) {
    if (!originals.has(element)) {
      originals.set(element, { nodes: [...element.childNodes], attributes: new Map() });
    }
    return originals.get(element);
  }

  function apply(catalog) {
    const locale = catalog?.code ?? DEFAULT_LANGUAGE;
    doc.documentElement.lang = locale;
    doc.documentElement.dir = catalog?.dir === "rtl" ? "rtl" : "ltr";
    if (!catalog && !current) {
      return; // the page still shows its original English text
    }
    current = catalog;
    for (const element of doc.querySelectorAll("[data-i18n]")) {
      const saved = original(element);
      const params = parseJson(element.getAttribute("data-i18n-params"), {});
      const template = selectForm(catalog?.messages?.[element.getAttribute("data-i18n")], params.count, locale);
      if (typeof template === "string") {
        renderMessage(doc, element, template, params, locale);
      } else {
        element.replaceChildren(...saved.nodes);
      }
    }
    for (const element of doc.querySelectorAll("[data-i18n-attr]")) {
      const saved = original(element);
      for (const [name, key] of parseAttributeKeys(element.getAttribute("data-i18n-attr"))) {
        if (!saved.attributes.has(name)) {
          saved.attributes.set(name, element.getAttribute(name));
        }
        const template = selectForm(catalog?.messages?.[key], undefined, locale);
        const value = typeof template === "string" ? formatText(template, {}, locale) : saved.attributes.get(name);
        if (value === null || value === undefined) {
          element.removeAttribute(name);
        } else {
          element.setAttribute(name, value);
        }
      }
    }
  }

  /** Formats a message for text that the script itself writes, such as status messages. */
  function translate(key, params = {}) {
    const locale = doc.documentElement.lang || DEFAULT_LANGUAGE;
    const template =
      selectForm(current?.messages?.[key], params.count, locale) ?? selectForm(pageMessages[key], params.count, locale);
    return formatText(template ?? key, params, locale);
  }

  return {
    apply,
    translate,
    get language() {
      return doc.documentElement.lang || DEFAULT_LANGUAGE;
    },
  };
}

/** Returns the cache-busting version from a URL such as ".../site.js?v=1a2b3c", or null. */
export function assetVersion(url) {
  try {
    return new URL(url).searchParams.get("v");
  } catch {
    return null;
  }
}

/** Returns the URL of a language file, carrying the same cache-busting version as the page's other files. */
export function catalogUrl(langBase, code, version = null) {
  const url = new URL(`${encodeURIComponent(code)}.json`, langBase);
  if (version) {
    url.searchParams.set("v", version);
  }
  return url;
}

/** Downloads and validates a language file. */
export async function fetchCatalog(fetchImpl, url) {
  const response = await fetchImpl(url);
  if (!response.ok) {
    throw new Error(`Could not load ${url}: HTTP ${response.status}`);
  }
  const data = await response.json();
  if (!data?.meta || typeof data.messages !== "object" || data.messages === null) {
    throw new Error(`Invalid language file: ${url}`);
  }
  return data;
}

function safeStorage(win) {
  try {
    return win.localStorage;
  } catch {
    return null;
  }
}

function setupTheme(win, storage) {
  const doc = win.document;
  const root = doc.documentElement;
  const button = doc.querySelector("[data-theme-toggle]");
  if (!button) {
    return;
  }
  const darkQuery = win.matchMedia?.("(prefers-color-scheme: dark)");
  const effectiveTheme = () => root.dataset.theme || (darkQuery?.matches ? "dark" : "light");
  const sync = () => button.setAttribute("aria-pressed", String(effectiveTheme() === "dark"));
  button.hidden = false;
  sync();
  button.addEventListener("click", () => {
    const next = effectiveTheme() === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    writeSetting(storage, "theme", next);
    sync();
  });
  darkQuery?.addEventListener?.("change", sync);
}

function setupCopyButtons(win, translator) {
  const doc = win.document;
  const buttons = doc.querySelectorAll("button[data-copy]");
  const clipboard = win.navigator?.clipboard;
  if (!buttons.length || !clipboard) {
    return;
  }
  const announcer = doc.createElement("p");
  announcer.className = "visually-hidden";
  announcer.setAttribute("role", "status");
  doc.body.append(announcer);

  for (const button of buttons) {
    const code = doc.getElementById(button.dataset.copy);
    if (!code) {
      continue;
    }
    const name = button.closest("figure")?.querySelector(".filename")?.textContent || "code";
    button.hidden = false;
    button.addEventListener("click", async () => {
      try {
        await clipboard.writeText(`${code.textContent}\n`);
        button.textContent = translator.translate("js.copied");
        announcer.textContent = translator.translate("js.copied_announcement", { name });
      } catch {
        button.textContent = translator.translate("js.copy_failed");
        announcer.textContent = translator.translate("js.copy_failed_announcement", { name });
      }
      win.setTimeout(() => {
        button.textContent = translator.translate("js.copy");
      }, COPY_RESET_MS);
    });
  }
}

function isEditable(element) {
  return Boolean(element?.closest?.("input, textarea, select, [contenteditable='true']"));
}

function setupFilters(win, translator) {
  const doc = win.document;
  const panel = doc.querySelector("[data-filters]");
  if (!panel) {
    return;
  }
  const input = panel.querySelector("#search");
  const chips = [...panel.querySelectorAll(".chip")];
  const status = panel.querySelector("[data-filter-status]");
  const cards = [...doc.querySelectorAll(".card")];
  const topics = [...doc.querySelectorAll(".topic")];
  const empty = doc.querySelector("[data-empty]");
  const params = new URLSearchParams(win.location.search);
  let level = chips.some((chip) => chip.dataset.level === params.get("level")) ? params.get("level") : "all";
  input.value = params.get("q") || "";

  function apply(updateUrl) {
    const terms = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    let visible = 0;
    for (const card of cards) {
      // The card's text includes its translated level, so learners can search in their own language too.
      const text = `${card.dataset.search} ${card.textContent}`.toLowerCase();
      const show = (level === "all" || card.dataset.level === level) && terms.every((term) => text.includes(term));
      card.hidden = !show;
      visible += show ? 1 : 0;
    }
    for (const topic of topics) {
      topic.hidden = !topic.querySelector(".card:not([hidden])");
    }
    for (const chip of chips) {
      chip.setAttribute("aria-pressed", String(chip.dataset.level === level));
    }
    empty.hidden = visible !== 0;
    status.textContent = translator.translate("js.filter_status", { shown: visible, total: cards.length });
    if (updateUrl) {
      const url = new URL(win.location.href);
      if (input.value.trim()) {
        url.searchParams.set("q", input.value.trim());
      } else {
        url.searchParams.delete("q");
      }
      if (level === "all") {
        url.searchParams.delete("level");
      } else {
        url.searchParams.set("level", level);
      }
      win.history.replaceState(null, "", url);
    }
  }

  panel.hidden = false;
  input.addEventListener("input", () => apply(true));
  for (const chip of chips) {
    chip.addEventListener("click", () => {
      level = chip.dataset.level;
      apply(true);
    });
  }
  doc.addEventListener("keydown", (event) => {
    if (event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey && !isEditable(event.target)) {
      event.preventDefault();
      input.focus();
    }
  });
  doc.addEventListener(LANGUAGE_CHANGE_EVENT, () => apply(false));
  apply(false);
}

async function setupLanguage(win, storage, translator, options) {
  const doc = win.document;
  const root = doc.documentElement;
  const picker = doc.querySelector("[data-language-picker]");
  const select = doc.querySelector("[data-language-select]");
  if (!picker || !select) {
    root.classList.remove(PENDING_CLASS);
    return;
  }
  const supported = [...select.options].map((option) => option.value);
  const stored = readSetting(storage, "language");
  const navigator = win.navigator ?? {};
  const requested = navigator.languages?.length ? navigator.languages : [navigator.language];
  const initial = supported.includes(stored) ? stored : negotiateLanguage(requested, supported);
  picker.hidden = false;

  const rendered = select.querySelector("option[selected]");
  if (rendered?.dataset.href) {
    const navigate = options.navigate ?? ((url) => win.location.replace(url));
    function openSelection() {
      const url = new URL(select.selectedOptions[0].dataset.href, win.location.href);
      url.search = win.location.search;
      url.hash = win.location.hash;
      navigate(url.href);
    }

    select.value = rendered.value;
    select.addEventListener("change", () => {
      writeSetting(storage, "language", select.value);
      openSelection();
    });
    // Explicit language paths win. Without storage, automatic redirects could trap readers switching to English.
    if (
      rendered.value === DEFAULT_LANGUAGE &&
      initial !== DEFAULT_LANGUAGE &&
      (initial === stored || writeSetting(storage, "language", initial))
    ) {
      select.value = initial;
      openSelection();
    }
    return;
  }

  // GitHub Pages serves one 404 at arbitrary URLs, so translate it in place.
  const langBase = options.langBase ?? new URL("../lang/", import.meta.url);
  const version = options.version ?? assetVersion(import.meta.url);
  let request = 0;

  async function change(code, remember) {
    const token = ++request;
    select.value = code;
    if (remember) {
      writeSetting(storage, "language", code);
    }
    let catalog = null;
    if (code !== DEFAULT_LANGUAGE) {
      try {
        const data = await fetchCatalog(win.fetch.bind(win), catalogUrl(langBase, code, version));
        catalog = { code, dir: data.meta.dir, messages: data.messages };
      } catch {
        catalog = null;
      }
    }
    if (token !== request) {
      return;
    }
    translator.apply(catalog);
    select.value = translator.language;
    root.classList.remove(PENDING_CLASS);
    doc.dispatchEvent(new win.CustomEvent(LANGUAGE_CHANGE_EVENT));
  }

  select.addEventListener("change", () => change(select.value, true));
  // Remember an automatically chosen translation so that the next page can hide untranslated text until it loads.
  await change(initial, !stored && initial !== DEFAULT_LANGUAGE);
}

/**
 * Starts every enhancement on a page. Options: langBase, the URL of the folder with the language files, and version,
 * the cache-busting version for those files; both default to values derived from this script's URL. Tests can
 * supply navigate to observe a language switch without loading a new document.
 */
export async function init(win, options = {}) {
  const doc = win.document;
  const storage = safeStorage(win);
  const messages = parseJson(doc.getElementById("i18n-messages")?.textContent, {});
  const translator = createTranslator(doc, messages);
  setupTheme(win, storage);
  setupCopyButtons(win, translator);
  setupFilters(win, translator);
  await setupLanguage(win, storage, translator, options);
  return translator;
}

if (typeof window !== "undefined" && typeof document !== "undefined") {
  // The inline head script loads this module, which can run before the rest of the page has been parsed.
  const start = () => init(window).catch(() => document.documentElement.classList.remove(PENDING_CLASS));
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
}
