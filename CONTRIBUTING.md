# Contributing

Contributions that add focused C++ examples, improve correctness, or strengthen existing tests are welcome.

## Development setup

Install GCC 14, GNU Make, clang-format, gcovr, oneTBB, coverage.py, and ShellCheck on an Ubuntu-compatible system. The
website generator also needs Python 3.11 or newer:

```bash
sudo apt update
sudo apt install g++-14 make clang-format gcovr libtbb-dev python3-coverage shellcheck
```

The formatters, linters, and website script tests also need Node.js (the version in `.nvmrc`) and Ruff:

```bash
nvm install
npm ci
pipx install ruff
```

Build and run the complete repository:

```bash
make build
make test
```

## Adding an example

1. Create a descriptive directory containing a `Makefile` and source files.
2. Include `../common.mk` and follow a neighboring example's build targets.
3. Add a `tests.sh` script when the behavior has testable output or error handling.
4. Add a `lesson.toml` file that describes the example for the website; see [Lesson metadata](#lesson-metadata).
5. Add the example to the appropriate README category.
6. Keep the example self-contained and avoid dependencies unless they demonstrate an essential concept.

## Lesson metadata

Each example directory needs a `lesson.toml` file, which the [website](https://doctorlai.github.io/cpp-coding-exercise/)
turns into a lesson page. The generator validates every file and reports missing, unknown, or invalid keys. Check all
lessons with `make site-test`, and preview the rendered pages with `make site-serve`.

```toml
title = "ROT47 with std::views::transform"
summary = "One or two sentences for the home page, search results, and the page description."
category = "algorithms"          # a category id from website/site.toml
level = "beginner"               # beginner, intermediate, or advanced
standard = "C++20"               # the oldest standard that compiles the example
tags = ["std::views::transform", "std::string_view"]
args = ["w6==@ (@C=5P"]          # optional: arguments for the sample run and for Compiler Explorer
output_note = "Optional note under the sample output, for example why it changes between runs."
files = ["main.cpp", "helper.h"] # optional: order of the source files (default: main.cpp first)

learn = ["What the reader will understand after the lesson."]

explanation = '''
Paragraphs separated by blank lines. Lines that start with "- " form a list.
'''

pitfalls = ["Optional: mistakes that are easy to make with this code."]
exercises = ["Optional: changes the reader can make to practice."]

[[references]]                   # optional and repeatable; https:// URLs only
title = "std::ranges::transform_view (cppreference)"
url = "https://en.cppreference.com/cpp/ranges/transform_view"
```

Text fields support `` `code` ``, `**bold**`, and `[links](https://example.com)`, and `explanation` also accepts fenced
code blocks. Use TOML literal strings (`'...'` or `'''...'''`) for text that contains backslashes. Determine `standard`
by compiling with `g++-14 -std=c++NN -pedantic-errors -fsyntax-only`, and verify every claim in the lesson by building and
running the code, ideally under the sanitizers.

The site runs each example with `args` when it is built, so the sample run must exit with status 0. If the `Makefile`
links a library with `LDLIBS += -l<name>`, map that library to its Compiler Explorer id in `website/site.toml`.

To add a category, append its id to `categories` in `website/site.toml`, in the order of the suggested learning path,
and add `category.<id>.title` and `category.<id>.description` messages to `website/lang/en.json`.

## Translating the website

The website's interface text lives in `website/lang/<code>.json`, one file per language; lessons stay in English.
`en.json` is the source of every message, and the other files translate some or all of its keys:

```json
{
  "meta": { "name": "Deutsch", "dir": "ltr" },
  "messages": {
    "section.learn": "Was du lernst",
    "lesson.lines": { "one": "{count} Zeile", "other": "{count} Zeilen" }
  }
}
```

- Name the file after the language code, such as `de.json` or `zh-TW.json`; the language picker lists every file.
- Set `meta.name` to the language's own name and `meta.dir` to `rtl` for right-to-left scripts.
- Keep every `{placeholder}` of the English message. Messages that depend on a number are objects keyed by
  [plural category](https://cldr.unicode.org/index/cldr-spec/plural-rules) (`zero`, `one`, `two`, `few`, `many`,
  `other`); `other` is required, and a form may leave out `{count}`, as in "one file".
- The build picks plural forms and digits in `website/i18n.py`. A language whose rules differ from English also needs a
  case in `_plural_category` or `_DIGITS`; `npm run test:js` compares every language with JavaScript's `Intl`.
- Write plain text: the site inserts translations as text, so markup would appear literally.
- In right-to-left languages, follow every "C++" with a left-to-right mark (U+200E) so that it does not display as
  "++C".

Missing messages fall back to English, and the build lists them as warnings. `make site-test` validates every language
file, and `make site-serve` lets you check the result in the browser.

## Before opening a pull request

Run the same checks as CI:

```bash
npm run check
```

It runs `npm run lint` (clang-format, Prettier, ESLint, Ruff, and ShellCheck), `make sanitize` for every supported
sanitizer, `npm run build`, the website generator and script tests, and `npm run coverage`. To fix formatting, run
`npm run format`. Without Node.js, at least run `make check`, `make coverage`, and `make site-test`.

`npm run coverage` enforces the targets in `coverage.config.json`: for the C++ examples, 80% of lines and functions and
70% of branches. Add tests for new behavior rather than lowering a target.

Use a focused commit history and explain the motivation, behavior change, and validation in the pull request. Add a
`CHANGELOG.md` entry under today's date for notable changes. Do not include compiled binaries, object files, or
generated coverage reports.

## Reporting problems

Use the bug report template for reproducible defects. Report security vulnerabilities privately according to
[SECURITY.md](./SECURITY.md).

Everyone taking part in this project is expected to follow the [Code of Conduct](./CODE_OF_CONDUCT.md).
