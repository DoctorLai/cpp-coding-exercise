# Website generator

This folder builds the [learning website](https://doctorlai.github.io/cpp-coding-exercise/): one lesson page per
example, a home page that groups and filters the lessons, and a 404 page. The generator uses only the Python standard
library (3.11+), and the pages work without JavaScript; the browser script adds the theme toggle, copy buttons, lesson
filters, and translated interface text.

| Path                  | Purpose                                                                                               |
| --------------------- | ----------------------------------------------------------------------------------------------------- |
| `build.py`            | Command line: loads the configuration, lessons, and translations, renders the pages into `_site/`     |
| `lessons.py`          | Finds the examples, validates each `lesson.toml`, captures output, and builds Compiler Explorer links |
| `render.py`           | Renders the HTML pages, the Content Security Policy, and the inline theme and language script         |
| `i18n.py`             | Loads and validates the translations and renders English messages with their translation markers      |
| `highlight.py`        | A small syntax highlighter for C++ and shell code                                                     |
| `site.toml`           | Repository URL, branch, category order, Compiler Explorer settings, and Google AdSense                |
| `lang/<code>.json`    | Interface text, one file per language; `en.json` is the source of every message                       |
| `templates/page.html` | The page layout                                                                                       |
| `assets/`             | `site.js` (browser script), `style.css`, and `favicon.svg`                                            |
| `tests/`              | Python unit tests (`test_*.py`) and browser script tests (`site.test.js`, run with Node.js and jsdom) |

## Commands

```bash
make site              # build and run every example, then render the site with their output
make site-serve        # the same, then serve it at http://127.0.0.1:8000/
make site-test         # Python unit tests
make site-coverage     # Python unit tests with coverage
npm run build:site     # render quickly, without building or running the examples
npm run test:js        # browser script tests
```

`python3 website/build.py --help` lists every option. `--base-url` adds canonical links and `sitemap.xml`, and
`--commit` and `--date` override the version that is otherwise read from git.

## How translation works

1. `render.py` renders every page in English from `lang/en.json`. Each translatable element carries its message key in
   `data-i18n` and any parameters, such as a count, in `data-i18n-params`. Links and code inside a message are marked
   with `data-i18n-slot`, so a translation can move them without copying their markup. Translatable attributes, such as
   `aria-label`, are listed in `data-i18n-attr`.
2. `assets/site.js` chooses a language: the saved choice, or else the best match for the browser's preferred languages.
   It downloads `lang/<code>.json`, replaces the text of the marked elements while keeping their slots, picks plural
   forms with `Intl.PluralRules`, and sets the page's `lang` and `dir`. Translations are always inserted as text.
   Choosing English restores the original content.
3. An inline script in `<head>` applies the saved theme and the saved language's text direction before the page is
   painted. While a saved translation loads, the interface text stays hidden for at most one second.

Lesson content, such as explanations and code, stays in English and keeps `lang="en"` and left-to-right direction on
right-to-left pages. See [CONTRIBUTING.md](../CONTRIBUTING.md#translating-the-website) for the translation file format.

## Settings, version, and caching

- `site.js` stores the theme and language in `localStorage` under keys prefixed with `cpp-coding-exercise:`, so they
  never collide with other sites on the same origin, such as other GitHub Pages projects.
- The footer shows the build's version: the commit date in UTC and the short commit SHA, for example
  `Version: 2026-12-17 (abc1234)`.
- The URLs of the style sheet, script, favicon, and language files end in `?v=` and a hash of their contents, so
  browsers fetch the new files after each deployment.

## Security

The only script that the HTML of a page runs is the inline one in `<head>`. Besides applying the saved theme and
language, it loads the page's other scripts: `site.js`, the Google tag shared by doctorlai.github.io sites
(`https://doctorlai.github.io/ga.js`) for Google Analytics, and Google AdSense while the `[adsense]` table in
`site.toml` enables it. Every page has a Content Security Policy that trusts the inline script by its hash:

- Without AdSense, the policy allows only the site's own files and the Google Tag Manager and Google Analytics hosts.
- With AdSense, it follows [Google's strict policy for AdSense](https://support.google.com/adsense/answer/16283098):
  through `'strict-dynamic'`, the inline script passes its trust to the scripts that it loads and they load in turn,
  and other resources are not restricted, because the domains that ads use change over time.

Lesson text is escaped, links must be `https://`, relative, or `#fragment` links, and the browser script never inserts
HTML. See [SECURITY.md](../SECURITY.md).
