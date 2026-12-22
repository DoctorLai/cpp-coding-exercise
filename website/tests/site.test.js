// Tests for website/assets/site.js. They build the site into a temporary directory and load the real pages into jsdom,
// so they also check that the HTML that build.py renders works with the script.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { after, before, describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";

import {
  STORAGE_PREFIX,
  assetVersion,
  catalogUrl,
  createTranslator,
  fetchCatalog,
  formatText,
  init,
  negotiateLanguage,
  readSetting,
  selectForm,
  storageKey,
  writeSetting,
} from "../assets/site.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const ORIGIN = "https://example.test/project/";
const VERSION = "test-version";
let temporary;
let site;

function messages(code) {
  return JSON.parse(readFileSync(path.join(site, "lang", `${code}.json`), "utf8")).messages;
}

/** A fetch stub that serves the built language files and records the requested URLs. */
function languageServer({ fail = false, delays = {} } = {}) {
  const requests = [];
  const fetch = async (url) => {
    const href = String(url);
    requests.push(href);
    const code = new URL(href).pathname
      .split("/")
      .pop()
      .replace(/\.json$/, "");
    await delays[code];
    if (fail) {
      return { ok: false, status: 404, json: async () => ({}) };
    }
    const text = readFileSync(path.join(site, "lang", `${code}.json`), "utf8");
    return { ok: true, status: 200, json: async () => JSON.parse(text) };
  };
  return { fetch, requests };
}

/** Loads a built page into jsdom with the browser features that site.js uses. */
function loadPage(
  page,
  { storage = {}, languages = ["en-US", "en"], dark = false, query = "", server, clipboard } = {},
) {
  const timers = [];
  const dom = new JSDOM(readFileSync(path.join(site, page), "utf8"), {
    url: `${ORIGIN}${page}${query}`,
    runScripts: "dangerously",
    beforeParse(window) {
      for (const [key, value] of Object.entries(storage)) {
        window.localStorage.setItem(key, value);
      }
      Object.defineProperty(window.navigator, "languages", { value: languages, configurable: true });
      Object.defineProperty(window.navigator, "language", { value: languages[0], configurable: true });
      if (clipboard) {
        Object.defineProperty(window.navigator, "clipboard", { value: clipboard, configurable: true });
      }
      window.matchMedia = (media) => ({ matches: dark, media, addEventListener() {} });
      window.fetch = (server ?? languageServer()).fetch;
      window.setTimeout = (callback, delay) => timers.push({ callback, delay });
    },
  });
  return { window: dom.window, document: dom.window.document, timers };
}

async function start(page, options = {}) {
  const loaded = loadPage(page, options);
  const destinations = [];
  const translator = await init(loaded.window, {
    langBase: new URL("lang/", ORIGIN),
    version: VERSION,
    navigate: (url) => destinations.push(url),
  });
  return { ...loaded, translator, destinations };
}

function languageChanged(document) {
  return new Promise((resolve) => document.addEventListener("site:languagechange", resolve, { once: true }));
}

function chooseLanguage(window, code) {
  const select = window.document.querySelector("[data-language-select]");
  select.value = code;
  select.dispatchEvent(new window.Event("change"));
}

function visibleCards(document) {
  return [...document.querySelectorAll(".card")].filter((card) => !card.hidden);
}

before(() => {
  temporary = mkdtempSync(path.join(tmpdir(), "site-js-test-"));
  site = path.join(temporary, "site");
  const command = ["website/build.py", "--output", site, "--commit", "0123456789abcdef", "--date", "2026-01-02"];
  execFileSync(process.env.PYTHON ?? "python3", command, { cwd: ROOT, stdio: "pipe" });
});

after(() => rmSync(temporary, { recursive: true, force: true }));

describe("settings", () => {
  it("prefixes every localStorage key with the site name", () => {
    const values = new Map();
    const storage = { getItem: (key) => values.get(key) ?? null, setItem: (key, value) => values.set(key, value) };
    assert.equal(storageKey("theme"), `${STORAGE_PREFIX}theme`);
    assert.equal(writeSetting(storage, "theme", "dark"), true);
    assert.deepEqual([...values], [["cpp-coding-exercise:theme", "dark"]]);
    assert.equal(readSetting(storage, "theme"), "dark");
    assert.equal(readSetting(storage, "language"), null);
  });

  it("survives missing or failing storage", () => {
    const broken = {
      getItem() {
        throw new Error("denied");
      },
      setItem() {
        throw new Error("quota");
      },
    };
    assert.equal(readSetting(broken, "theme"), null);
    assert.equal(writeSetting(broken, "theme", "dark"), false);
    assert.equal(readSetting(null, "theme"), null);
    assert.equal(writeSetting(null, "theme", "dark"), false);
  });
});

describe("negotiateLanguage", () => {
  const supported = ["en", "de", "he", "id", "pt-BR", "zh-CN", "zh-TW"];

  it("prefers exact matches in the user's order, ignoring case", () => {
    assert.equal(negotiateLanguage(["fr", "PT-br", "de"], supported), "pt-BR");
    assert.equal(negotiateLanguage(["de_AT"], supported), "de");
  });

  it("maps Chinese scripts and regions", () => {
    assert.equal(negotiateLanguage(["zh-Hant-HK"], supported), "zh-TW");
    assert.equal(negotiateLanguage(["zh-HK"], supported), "zh-TW");
    assert.equal(negotiateLanguage(["zh-Hans-SG"], supported), "zh-CN");
    assert.equal(negotiateLanguage(["zh"], supported), "zh-CN");
  });

  it("understands legacy codes and falls back to a base language or English", () => {
    assert.equal(negotiateLanguage(["iw-IL"], supported), "he");
    assert.equal(negotiateLanguage(["in"], supported), "id");
    assert.equal(negotiateLanguage(["pt-PT"], supported), "pt-BR");
    assert.equal(negotiateLanguage(["", null, "xx"], supported), "en");
  });
});

describe("message formatting", () => {
  it("chooses plural forms with the language's rules", () => {
    const lines = { one: "{count} строка", few: "{count} строки", many: "{count} строк", other: "{count} строки" };
    assert.equal(selectForm(lines, 3, "ru"), "{count} строки");
    assert.equal(selectForm(lines, 5, "ru"), "{count} строк");
    assert.equal(selectForm({ one: "a", other: "b" }, 2, "ar"), "b");
    assert.equal(selectForm("plain", 1, "en"), "plain");
    assert.equal(selectForm(undefined, 1, "en"), undefined);
  });

  it("fills placeholders with localized numbers and keeps unknown ones", () => {
    assert.equal(formatText("{shown} von {total}", { shown: 1200, total: 1500 }, "de"), "1.200 von 1.500");
    assert.equal(formatText("{name} {missing}", { name: "x" }), "x {missing}");
  });

  it("builds versioned language file URLs and reads the version of a script URL", () => {
    assert.equal(String(catalogUrl(new URL("lang/", ORIGIN), "zh-TW", "v1")), `${ORIGIN}lang/zh-TW.json?v=v1`);
    assert.equal(String(catalogUrl(new URL("lang/", ORIGIN), "de")), `${ORIGIN}lang/de.json`);
    assert.equal(assetVersion(`${ORIGIN}assets/site.js?v=abc`), "abc");
    assert.equal(assetVersion("not a url"), null);
  });

  it("rejects failed downloads and malformed language files", async () => {
    const respond = (ok, data) => async () => ({ ok, status: ok ? 200 : 500, json: async () => data });
    await assert.rejects(fetchCatalog(respond(false, {}), "x.json"), /HTTP 500/);
    await assert.rejects(fetchCatalog(respond(true, { messages: {} }), "x.json"), /Invalid language file/);
    assert.deepEqual(await fetchCatalog(respond(true, { meta: {}, messages: {} }), "x.json"), {
      meta: {},
      messages: {},
    });
  });

  it("inserts translations as text, never as markup", () => {
    const { document } = new JSDOM('<p data-i18n="x.y">Hello <a data-i18n-slot="link">link</a></p>').window;
    const translator = createTranslator(document);
    translator.apply({ code: "de", messages: { "x.y": "<b>Hallo</b> {link}" } });
    const paragraph = document.querySelector("p");
    assert.equal(paragraph.querySelector("b"), null);
    assert.equal(paragraph.textContent, "<b>Hallo</b> link");
    assert.equal(paragraph.querySelector("a").textContent, "link");
  });
});

describe("head script", () => {
  it("applies the saved theme and language before the page is painted", () => {
    const storage = { "cpp-coding-exercise:theme": "dark", "cpp-coding-exercise:language": "ar" };
    const { document } = loadPage("index.html", { storage });
    assert.equal(document.documentElement.dataset.theme, "dark");
    assert.equal(document.documentElement.lang, "ar");
    assert.equal(document.documentElement.dir, "rtl");
    assert.ok(document.documentElement.classList.contains("i18n-pending"));
  });

  it("ignores unprefixed keys and unknown values", () => {
    const { document } = loadPage("index.html", { storage: { theme: "dark", "cpp-coding-exercise:language": "xx" } });
    assert.equal(document.documentElement.dataset.theme, undefined);
    assert.equal(document.documentElement.lang, "en");
    assert.ok(!document.documentElement.classList.contains("i18n-pending"));
  });
});

describe("language picker", () => {
  it("opens the preferred language URL with the current filters and remembers it", async () => {
    const server = languageServer();
    const { window, destinations } = await start("index.html", {
      languages: ["de-DE", "en"],
      query: "?q=thread&level=advanced#topics",
      server,
    });
    assert.deepEqual(destinations, [`${ORIGIN}de/?q=thread&level=advanced#topics`]);
    assert.equal(window.localStorage.getItem("cpp-coding-exercise:language"), "de");
    assert.deepEqual(server.requests, []);
  });

  it("respects an explicit language URL and uses its embedded messages without fetching", async () => {
    const server = languageServer();
    const storage = { "cpp-coding-exercise:language": "ar" };
    const { document, destinations } = await start("de/index.html", { storage, server });
    const german = messages("de");
    assert.deepEqual(server.requests, []);
    assert.deepEqual(destinations, []);
    assert.equal(document.documentElement.lang, "de");
    assert.equal(document.documentElement.dir, "ltr");
    assert.ok(!document.documentElement.classList.contains("i18n-pending"));
    assert.equal(document.querySelector('[data-i18n="home.title"]').textContent, german["home.title"]);
    assert.equal(document.querySelector("nav").getAttribute("aria-label"), german["site.nav"]);
    const cards = document.querySelectorAll(".card").length;
    const status = formatText(german["js.filter_status"], { shown: cards, total: cards }, "de");
    assert.equal(document.querySelector("[data-filter-status]").textContent, status);
    assert.equal(document.querySelector("[data-language-select]").value, "de");
    assert.ok(!document.querySelector("[data-language-picker]").hidden);
  });

  it("switches languages on the same lesson and preserves the section", async () => {
    const { window, document, destinations } = await start("ar/examples/smart-ptr.html", { query: "#source" });
    assert.equal(document.documentElement.dir, "rtl");
    for (const code of document.querySelectorAll("pre")) {
      assert.equal(code.getAttribute("dir"), "ltr");
    }
    chooseLanguage(window, "zh-CN");
    assert.equal(destinations[0], `${ORIGIN}zh-CN/examples/smart-ptr.html#source`);
    chooseLanguage(window, "en");
    assert.equal(destinations[1], `${ORIGIN}examples/smart-ptr.html#source`);
    assert.equal(window.localStorage.getItem("cpp-coding-exercise:language"), "en");
  });

  it("renders counts with every language's plural rules and digits", () => {
    const english = messages("en");
    for (const file of readdirSync(path.join(site, "lang")).filter((name) => name !== "en.json")) {
      const code = path.basename(file, ".json");
      const translated = messages(code);
      const { document } = loadPage(`${code}/examples/smart-ptr.html`);
      for (const element of document.querySelectorAll('[data-i18n="lesson.files"], [data-i18n="lesson.lines"]')) {
        const key = element.getAttribute("data-i18n");
        const { count } = JSON.parse(element.getAttribute("data-i18n-params"));
        const form = selectForm(translated[key], count, code) ?? selectForm(english[key], count, "en");
        assert.equal(element.textContent, formatText(form, { count }, code));
      }
    }
  });

  it("falls back to English on the shared 404 when a language file cannot be loaded", async () => {
    const storage = { "cpp-coding-exercise:language": "fr" };
    const server = languageServer({ fail: true });
    const { document } = await start("404.html", { storage, server });
    assert.deepEqual(server.requests, [`${ORIGIN}lang/fr.json?v=${VERSION}`]);
    assert.equal(document.documentElement.lang, "en");
    assert.ok(!document.documentElement.classList.contains("i18n-pending"));
    assert.equal(document.querySelector("[data-language-select]").value, "en");
    assert.equal(document.querySelector("h1").textContent, messages("en")["notfound.title"]);
  });

  it("keeps the most recent choice when an earlier download finishes later", async () => {
    let releaseFrench;
    const delays = { fr: new Promise((resolve) => (releaseFrench = resolve)) };
    const { window, document } = await start("404.html", { server: languageServer({ delays }) });
    const select = document.querySelector("[data-language-select]");
    const changed = languageChanged(document);
    chooseLanguage(window, "fr");
    chooseLanguage(window, "de");
    await changed;
    releaseFrench();
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(document.documentElement.lang, "de");
    assert.equal(select.value, "de");
    assert.equal(window.localStorage.getItem("cpp-coding-exercise:language"), "de");
  });
});

describe("theme toggle", () => {
  it("switches between light and dark and saves the choice", async () => {
    const { window, document } = await start("index.html");
    const button = document.querySelector("[data-theme-toggle]");
    assert.ok(!button.hidden);
    assert.equal(button.getAttribute("aria-pressed"), "false");
    button.click();
    assert.equal(document.documentElement.dataset.theme, "dark");
    assert.equal(button.getAttribute("aria-pressed"), "true");
    assert.equal(window.localStorage.getItem("cpp-coding-exercise:theme"), "dark");
    button.click();
    assert.equal(window.localStorage.getItem("cpp-coding-exercise:theme"), "light");
  });

  it("starts from the system preference", async () => {
    const { document } = await start("index.html", { dark: true });
    assert.equal(document.querySelector("[data-theme-toggle]").getAttribute("aria-pressed"), "true");
  });
});

describe("lesson filters", () => {
  it("filters by search text and level and keeps the state in the URL", async () => {
    const { window, document } = await start("index.html");
    const input = document.querySelector("#search");
    const total = document.querySelectorAll(".card").length;
    input.value = "thread";
    input.dispatchEvent(new window.Event("input"));
    const matches = visibleCards(document);
    assert.ok(matches.length > 0 && matches.length < total);
    for (const card of matches) {
      assert.match(`${card.dataset.search} ${card.textContent}`.toLowerCase(), /thread/);
    }
    assert.equal(new URL(window.location.href).searchParams.get("q"), "thread");
    for (const topic of document.querySelectorAll(".topic")) {
      assert.equal(topic.hidden, !topic.querySelector(".card:not([hidden])"));
    }

    const level = matches
      .map((card) => card.dataset.level)
      .find((value) => matches.some((card) => card.dataset.level !== value));
    assert.ok(level, "the search should match lessons of more than one level");
    document.querySelector(`.chip[data-level="${level}"]`).click();
    const expected = matches.filter((card) => card.dataset.level === level);
    assert.deepEqual(visibleCards(document), expected);
    assert.equal(new URL(window.location.href).searchParams.get("level"), level);

    input.value = "no such example";
    input.dispatchEvent(new window.Event("input"));
    assert.equal(visibleCards(document).length, 0);
    assert.ok(!document.querySelector("[data-empty]").hidden);
    assert.equal(document.querySelector("[data-filter-status]").textContent, `Examples shown: 0 of ${total}`);
  });

  it("reads the initial filters from the URL and focuses search on /", async () => {
    const { window, document } = await start("index.html", { query: "?q=pi&level=bogus" });
    const input = document.querySelector("#search");
    assert.equal(input.value, "pi");
    assert.equal(document.querySelector('.chip[data-level="all"]').getAttribute("aria-pressed"), "true");
    const event = new window.KeyboardEvent("keydown", { key: "/", bubbles: true, cancelable: true });
    document.body.dispatchEvent(event);
    assert.equal(document.activeElement, input);
    assert.ok(event.defaultPrevented);
  });

  it("matches the translated level names", async () => {
    const { window, document } = await start("de/index.html");
    const input = document.querySelector("#search");
    input.value = messages("de")["level.advanced"];
    input.dispatchEvent(new window.Event("input"));
    const advanced = [...document.querySelectorAll('.card[data-level="advanced"]')];
    assert.deepEqual(visibleCards(document), advanced);
  });
});

describe("copy buttons", () => {
  it("copies the source code and announces the result", async () => {
    const copied = [];
    const clipboard = { writeText: async (text) => copied.push(text) };
    const { document, timers } = await start("examples/smart-ptr.html", { clipboard });
    const button = document.querySelector("button[data-copy]");
    assert.ok(!button.hidden);
    button.click();
    await new Promise((resolve) => setImmediate(resolve));
    assert.deepEqual(copied, [`${document.getElementById(button.dataset.copy).textContent}\n`]);
    assert.equal(button.textContent, "Copied!");
    assert.match(document.querySelector('p[role="status"]').textContent, /^Copied .+ to the clipboard\.$/);
    timers.at(-1).callback();
    assert.equal(button.textContent, "Copy");
  });

  it("reports a failed copy in the current language", async () => {
    const clipboard = { writeText: async () => Promise.reject(new Error("denied")) };
    const { document } = await start("de/examples/smart-ptr.html", { clipboard });
    const button = document.querySelector("button[data-copy]");
    button.click();
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(button.textContent, messages("de")["js.copy_failed"]);
  });

  it("stay hidden without the Clipboard API", async () => {
    const { document } = await start("examples/smart-ptr.html");
    assert.ok(document.querySelector("button[data-copy]").hidden);
  });
});
