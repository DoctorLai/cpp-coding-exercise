# Website generator

This folder builds the [learning website](https://doctorlai.github.io/cpp-coding-exercise/): a home page and one
lesson per example in each interface language, plus a shared 404 page. The generator uses only the Python standard
library (3.11+). The translated pages work without JavaScript; the browser script adds the language picker, theme
toggle, copy buttons, and lesson filters.

| Path                  | Purpose                                                                                               |
| --------------------- | ----------------------------------------------------------------------------------------------------- |
| `build.py`            | Command line: loads the configuration, lessons, and translations, renders the pages into `_site/`     |
| `lessons.py`          | Finds the examples, validates each `lesson.toml`, captures output, and builds Compiler Explorer links |
| `render.py`           | Renders the HTML pages, the Content Security Policy, and the inline theme and language script         |
| `i18n.py`             | Validates translations and renders messages with English fallback                                     |
| `highlight.py`        | A small syntax highlighter for C++ and shell code                                                     |
| `site.toml`           | Published and repository URLs, branch, category order, Compiler Explorer settings, and Google AdSense |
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

`python3 website/build.py --help` lists every option. `--base-url` overrides `base_url` in `site.toml` for canonical
URLs, `hreflang` alternates, Open Graph URLs, and `sitemap.xml`. `--commit` and `--date` override the version read
from git.

## How translation works

1. The build keeps English at the site root and writes each other language under its code, for example
   `zh-CN/index.html` and `zh-CN/examples/rot47.html`. View Source shows the translated interface, `lang`, `dir`,
   title, description, and keywords. Lesson metadata combines the translated topic with the English summary and tags.
2. On an English URL, `assets/site.js` opens the saved language or the best match for the browser's preferred
   languages. A language-specific URL takes precedence. The picker opens the same page in the chosen language,
   preserving filters and the section fragment.
3. GitHub Pages serves a single `404.html` for missing paths. Only that page loads `lang/<code>.json` to translate
   marked elements and attributes in place. It is excluded from indexing and the sitemap.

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
