# cpp-coding-exercise

[![CI](https://github.com/DoctorLai/cpp-coding-exercise/actions/workflows/ci.yml/badge.svg)](https://github.com/DoctorLai/cpp-coding-exercise/actions/workflows/ci.yml)
[![Deploy](https://github.com/DoctorLai/cpp-coding-exercise/actions/workflows/deploy.yaml/badge.svg)](https://github.com/DoctorLai/cpp-coding-exercise/actions/workflows/deploy.yaml)
[![License](https://img.shields.io/github/license/DoctorLai/cpp-coding-exercise)](./LICENSE)
[![Privacy](https://img.shields.io/badge/privacy-policy-blue)](./PRIVACY.md)
[![Code Style: clang-format](https://img.shields.io/badge/code%20style-clang--format-blue)](./.clang-format)
[![Code Style: Prettier](https://img.shields.io/badge/code_style-prettier-ff69b4.svg)](https://prettier.io)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](./CONTRIBUTING.md)
[![Node.js](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FDoctorLai%2Fcpp-coding-exercise%2Fmain%2Fpackage.json&query=%24.engines.node&label=node&logo=node.js&logoColor=white&color=5FA04E)](./.nvmrc)
[![Website](https://img.shields.io/badge/learn-online-0969da)](https://doctorlai.github.io/cpp-coding-exercise/)
[Ask DeepWiki](https://deepwiki.com/DoctorLai/cpp-coding-exercise)

<details>
<summary>Repository activity and languages</summary>

[![C++](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FDoctorLai%2Fcpp-coding-exercise%2Fbadges%2Fcpp.json)](https://github.com/DoctorLai/cpp-coding-exercise/search?l=c%2B%2B)
[![Top Language](https://img.shields.io/github/languages/top/DoctorLai/cpp-coding-exercise)](https://github.com/DoctorLai/cpp-coding-exercise/search?l=c%2B%2B)
[![Repo Size](https://img.shields.io/github/repo-size/DoctorLai/cpp-coding-exercise)](https://github.com/DoctorLai/cpp-coding-exercise)
[![Last Commit](https://img.shields.io/github/last-commit/DoctorLai/cpp-coding-exercise)](https://github.com/DoctorLai/cpp-coding-exercise/commits/main)
[![Commit Activity](https://img.shields.io/github/commit-activity/m/DoctorLai/cpp-coding-exercise)](https://github.com/DoctorLai/cpp-coding-exercise/graphs/commit-activity)
[![Open Issues](https://img.shields.io/github/issues/DoctorLai/cpp-coding-exercise)](https://github.com/DoctorLai/cpp-coding-exercise/issues)
[![Open PRs](https://img.shields.io/github/issues-pr/DoctorLai/cpp-coding-exercise)](https://github.com/DoctorLai/cpp-coding-exercise/pulls)
[![Stars](https://img.shields.io/github/stars/DoctorLai/cpp-coding-exercise)](https://github.com/DoctorLai/cpp-coding-exercise/stargazers)
[![Forks](https://img.shields.io/github/forks/DoctorLai/cpp-coding-exercise)](https://github.com/DoctorLai/cpp-coding-exercise/forks)
[![Watchers](https://img.shields.io/github/watchers/DoctorLai/cpp-coding-exercise)](https://github.com/DoctorLai/cpp-coding-exercise/watchers)

</details>

A collection of **modern C++ coding examples** and small exercises focused on correctness, clarity, and real-world patterns.

**Learn online:** every example is also published as a lesson on the
[C++ Coding Exercises website](https://doctorlai.github.io/cpp-coding-exercise/), with an explanation, highlighted source,
real program output, pitfalls, exercises, and a button that runs the code in Compiler Explorer. The website's interface
is available in 25 languages.

This repository is intended as:

- An interview-preparation playground
- A reference for **concurrency, synchronization, low-level, and modern C++ techniques**
- A growing set of **self-contained, buildable examples**
- A collection of practical examples and CLI tools rather than puzzle-only solutions

Current examples include:

- Multithreading
  - [thread-safe-queue](./thread-safe-queue/)
  - [multithread-sum](./multithread-sum/)
- Smart pointers
  - [unique-ptr-basics](./unique-ptr-basics/)
  - [smart-ptr](./smart-ptr/)
- Views
  - [views-zip-enumerate](./views-zip-enumerate/)
- Folding
  - [fold-left-fold-right](./fold-left-fold-right/)
- Parallelism
  - [parallel-transform](./parallel-transform/)
  - [parallel-integral-pi](./parallel-integral-pi/)
- STL and ranges:
  - [ranges-find-in-vector-string](./ranges-find-in-vector-string/)
- Algorithms
  - [integer-factorization](./integer-factorization/)
  - Encoding
    - [rot47](./rot47/)
  - [prefix-sum](./prefix-sum/)
  - [sudoku-solver](./sudoku-solver/)
  - [pi-monte-carlo](./pi-monte-carlo/)
  - [pi](./pi/)
- Data Structures
  - [map-with-unknown-key](./map-with-unknown-key/)
- OOP
  - [virtual-interface](./virtual-interface/)
  - [oop-with-exception](./oop-with-exception/)

---

## Repository Structure

```text
cpp-coding-exercise/
├── Makefile               # top-level dispatcher
├── common.mk              # shared compiler flags
├── <example>/
│   ├── Makefile
│   ├── main.cpp
│   ├── lesson.toml        # lesson content for the website
│   └── tests.sh           # optional behavior tests
├── website/               # static site generator, translations, templates, assets, and tests
├── scripts/               # coverage report and badge tools used by CI
├── coverage.config.json   # coverage targets for C++, Python, and JavaScript
├── package.json           # npm scripts and development tools (Prettier, ESLint, jsdom)
└── .github/workflows/
    ├── ci.yml             # lint, sanitizers, tests, and coverage
    ├── coverage-comment.yml # posts the coverage report on pull requests
    ├── deploy.yaml        # builds the website and deploys it to GitHub Pages
    └── badges.yaml        # publishes the C++ share badge to the badges branch
```

### Design principles

- **Each example is self-contained**
- Each folder has its own `Makefile`
- The top-level `Makefile` automatically discovers and builds all examples
- No central list to maintain when adding new folders; the website discovers examples the same way

---

## Prerequisites

```bash
sudo apt update
sudo apt install g++-14 make clang-format gcovr libtbb-dev python3-coverage shellcheck
```

The examples target C++23 and are tested on Ubuntu with GCC 14. The website generator also needs Python 3.11 or newer,
which Ubuntu 24.04 provides. Building and running the examples needs only GCC, Make, and oneTBB.

The repository-wide checks also use Node.js (the version in [.nvmrc](./.nvmrc), or another version that `engines` in
[package.json](./package.json) allows) and [Ruff](https://docs.astral.sh/ruff/):

```bash
nvm install            # installs and selects the Node.js version from .nvmrc
npm ci                 # installs Prettier, ESLint, and jsdom
pipx install ruff
```

## Building

### Build everything

```bash
make
```

This will recursively build every directory that contains a `Makefile`.

### Build a single example

```bash
cd thread-safe-queue
make
```

---

## Running examples

Runnable examples expose a `run` target:

```bash
make run
```

Top-level `make run` runs all built targets and each available `tests.sh` script.

## Project commands

### npm scripts

| Command                  | What it does                                                                            |
| ------------------------ | --------------------------------------------------------------------------------------- |
| `npm run build`          | Build and run every example, then render the website into `_site/`                      |
| `npm run build:examples` | Build every example with AddressSanitizer                                               |
| `npm run build:site`     | Render the website quickly, without building or running the examples                    |
| `npm run serve`          | Build the website and preview it at http://127.0.0.1:8000/                              |
| `npm test`               | Run the example tests, the website generator tests, and the website script tests        |
| `npm run format`         | Format C++ with clang-format, Python with Ruff, and everything else with Prettier       |
| `npm run lint`           | Check formatting and lint C++, JavaScript, Python, and shell scripts                    |
| `npm run coverage`       | Measure C++, Python, and JavaScript coverage and enforce the targets                    |
| `npm run check`          | Everything CI checks: lint, every sanitizer, the website build, all tests, and coverage |
| `npm run clean`          | Remove binaries, objects, coverage reports, and the generated website                   |

Each of these runs narrower scripts that you can also call directly: `test:examples`, `test:site`, `test:js`,
`format:check`, `lint:cpp`, `lint:js`, `lint:python`, `lint:shell`, `coverage:cpp`, `coverage:site`, `coverage:js`, and
`coverage:report`.

### Make targets

```bash
make build             # Build every example with the selected sanitizer
make test              # Build as needed, run examples, and execute test scripts
make format            # Format all C and C++ source files
make lint              # Check C and C++ formatting without modifying files
make sanitize          # Build and test every example once per sanitizer in SANITIZERS
make check             # make lint, then make sanitize
make coverage          # Generate C++ coverage reports and enforce the C++ targets
make site              # Build and run the examples, then render the website into _site/
make site-serve        # Build the website and preview it at http://127.0.0.1:8000/
make site-test         # Run the website generator's unit tests
make site-coverage     # Measure the website generator's test coverage
make clean             # Remove binaries, objects, coverage artifacts, and the generated website
```

---

## Coverage

[coverage.config.json](./coverage.config.json) holds every coverage target:

| Part of the repository                   | Measured with       | Targets                                |
| ---------------------------------------- | ------------------- | -------------------------------------- |
| C++ examples                             | gcovr               | 80% lines, 80% functions, 70% branches |
| Website generator (Python)               | coverage.py         | 90% statements, 85% branches           |
| Website script and CI tools (JavaScript) | Node.js test runner | 90% lines, 90% functions, 80% branches |

`make coverage` enforces the C++ targets on its own; override them locally with `COVERAGE_MIN`,
`COVERAGE_FUNCTION_MIN`, and `COVERAGE_BRANCH_MIN`. `npm run coverage` measures all three parts and then checks every
target. It writes:

- `coverage/index.html`: the C++ report from gcovr, with `coverage.xml` and `summary.json`
- `coverage/python/html/index.html` and `coverage/python/coverage.json`: the website generator report
- `coverage/js/lcov.info`: the JavaScript report
- `coverage/coverage-summary.json` and `coverage/coverage-report.md`: the combined summary and report

CI adds the combined report to the workflow run's summary and uploads the `coverage/` directory as an artifact. On pull
requests, a bot comment shows the same report, with 🔵 for metrics that meet their 🎯 target and 🔴 for metrics below
it, and a collapsible list of per-file coverage. Add tests for new behavior rather than lowering a target.

---

## Cleaning

Clean everything:

```bash
make clean
```

Or clean a single example:

```bash
cd thread-safe-queue
make clean
```

---

## Shared build configuration

Common compiler settings live in [common.mk](./common.mk):

```make
CXX      := g++-14
CXXFLAGS := -std=c++23 -Wall -Wextra -Werror
```

Individual examples may extend this, e.g.:

```make
CXXFLAGS += -pthread
```

---

## Sanitizers

AddressSanitizer is enabled by default to detect memory safety problems and leaks.

```bash
# Builds with AddressSanitizer automatically
make

# ThreadSanitizer
make SANITIZE=thread

# UndefinedBehaviorSanitizer
make SANITIZE=undefined

# Select the sanitizer matrix used by make sanitize and make check
make sanitize SANITIZERS="address thread undefined"

# No sanitizers
make SANITIZE=
```

Object files do not record which flags built them, so run `make clean` before switching sanitizers by hand;
`make sanitize` does that for you.

GCC ThreadSanitizer cannot reliably reserve its shadow-memory layout under WSL2 and may terminate before an example
starts with `FATAL: ThreadSanitizer: unexpected memory mapping`. On WSL2, `make sanitize` and `make check` therefore run
ASan and UBSan by default. Native Linux runs ASan, TSan, and UBSan. `SANITIZERS` can override either default.

The `parallel-transform` example uses libstdc++'s parallel STL backend, which delegates to oneTBB. TSan requires oneTBB
itself to be sanitizer-aware so that its internal synchronization is visible. The dedicated CI TSan job therefore builds
the pinned oneTBB release with `TBB_SANITIZE=thread` instead of using Ubuntu's ordinary runtime library.

---

## Clang Format

`clang-format` enforces the repository's C++ style.

```bash
make format            # Apply formatting
make lint              # Check all example directories
./clang-check.sh       # Equivalent recursive standalone check
```

Each example also exposes `make check-format` from its own directory. `npm run format` and `npm run lint` add Prettier
for JavaScript, CSS, JSON, YAML, and Markdown, ESLint for JavaScript, Ruff for Python, and ShellCheck for shell scripts.

---

## Learning website

The [website](https://doctorlai.github.io/cpp-coding-exercise/) turns every example into a lesson page with:

- what the example teaches, how the code works, and the pitfalls to avoid
- the complete, syntax-highlighted source files and test script, with copy buttons
- build commands and the program's real output, captured by running it when the site is built
- exercises, links to further reading, and a **Run in Compiler Explorer** button

The home page groups the lessons by topic and filters them by text and level. The interface comes in 25 languages,
including [Simplified Chinese](https://doctorlai.github.io/cpp-coding-exercise/zh-CN/),
[Traditional Chinese](https://doctorlai.github.io/cpp-coding-exercise/zh-TW/), and the right-to-left languages Arabic,
Persian, and Hebrew. Each language has its own URL and HTML; lesson text stays in English. The site follows the system's
light or dark theme until you choose one. The footer shows the build date and commit (for example,
`Version: 2026-12-17 (abc1234)`).

[website/build.py](./website/build.py) generates the site using only the Python standard library. It discovers examples
the same way the top-level `Makefile` does and reads each example's `lesson.toml`; see
[CONTRIBUTING.md](./CONTRIBUTING.md#lesson-metadata) for the format and [website/README.md](./website/README.md) for how
the generator, the translations, and the browser script fit together. Preview the site through a local web server:

```bash
make site-serve        # then open http://127.0.0.1:8000/
```

Run `npm run build:site` (or `python3 website/build.py`) to render quickly without building or running the examples;
the lesson pages then omit the sample output.

---

## Continuous Integration

| Workflow                                                     | Runs on                                       | What it does                                                                                      |
| ------------------------------------------------------------ | --------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| [CI](./.github/workflows/ci.yml)                             | pushes to `main` and pull requests            | lint; ASan and UBSan; TSan with a sanitizer-aware oneTBB; coverage of C++, Python, and JavaScript |
| [Coverage Comment](./.github/workflows/coverage-comment.yml) | after CI on a pull request                    | posts or updates the coverage report comment                                                      |
| [Deploy](./.github/workflows/deploy.yaml)                    | pushes to `main`, pull requests, and manually | tests the generator, builds and runs every example, and renders the site; deploys from `main`     |
| [Badges](./.github/workflows/badges.yaml)                    | pushes to `main`, weekly, and manually        | publishes the C++ share badge to the `badges` branch                                              |

The CI setup requires **no updates** when new example folders are added. Each sanitizer configuration starts from a
clean build so compiler flags cannot be silently reused from a previous configuration. The coverage comment workflow
never runs pull request code: it renders the uploaded summary with the trusted script from `main`. Because `main` is
protected, the badges workflow publishes generated files to the separate `badges` branch. Dependabot keeps the GitHub
Actions and the npm development tools up to date.

---

## Toolchain

- C++23
- GNU Make
- GCC 14
- clang-format
- gcovr
- Python 3.11+ (website generator) with coverage.py and Ruff
- Node.js (see [.nvmrc](./.nvmrc)) with Prettier, ESLint, and jsdom
- ShellCheck
- Linux (Ubuntu)

---

## Versioning

The repository does not publish packages, so it uses date-based versions: [CHANGELOG.md](./CHANGELOG.md) groups changes
under the date they were made, `package.json` carries the same date, and the website shows the date and commit of the
build it was generated from.

---

## Goals (non-goals)

- ✔ Correctness over cleverness
- ✔ Explicit concurrency semantics
- ✔ Minimal dependencies

- ✘ No frameworks
- ✘ No large abstractions
- ✘ No header‑only meta‑programming for its own sake

---

## Contributing and support

See [CONTRIBUTING.md](./CONTRIBUTING.md) before submitting a change, and follow the
[Code of Conduct](./CODE_OF_CONDUCT.md). For help, use the channels in [SUPPORT.md](./SUPPORT.md). Report security
concerns privately as described in [SECURITY.md](./SECURITY.md).

Project changes are recorded in [CHANGELOG.md](./CHANGELOG.md), and the repository's data practices are documented in
[PRIVACY.md](./PRIVACY.md).

## License

[MIT](./LICENSE) (unless otherwise stated in a specific example).

---

## Notes

Many examples intentionally focus on **edge cases** and **failure modes** such as data races, lifetime issues, and
ordering bugs. They are meant to be read, built, and experimented with.

Contributions and [discussions](https://github.com/DoctorLai/cpp-coding-exercise/discussions) are welcome.
