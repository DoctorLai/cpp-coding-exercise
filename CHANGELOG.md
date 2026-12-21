# Changelog

All notable changes to this repository are documented in this file.

The project uses date-based versions because it does not publish a package or release artifact.

## [2026-12-21]

### Changed

- The website renders each interface language at its own URL, with descriptions, keywords, canonical links,
  language alternates, and sitemap entries. The language picker preserves the current lesson, section, and filters.
- The README links to DeepWiki without loading its broken badge.

## [2026-12-18]

### Added

- Google Analytics on the website, through the Google tag that every doctorlai.github.io site shares
  (`https://doctorlai.github.io/ga.js`). It loads only over HTTPS, so local previews are not counted.
- Google AdSense on the website, configured by the `[adsense]` table in `website/site.toml`: `enabled` switches it on
  or off, and `client` is the publisher ID.

### Changed

- The inline script in each page's `<head>` loads the page's other scripts. While AdSense is enabled, the Content
  Security Policy follows Google's strict policy for AdSense; otherwise it allows Google Tag Manager and the Google
  Analytics hosts besides the site's own files.
- PRIVACY.md describes the data that Google Analytics collects, the advertising cookies, and how to opt out, and the
  README privacy badge links to the policy instead of claiming that the site does no tracking.

## [2026-12-17]

### Added

- A static learning website on GitHub Pages with a lesson page for every example: explanation, highlighted source,
  build commands, output captured from a real run, pitfalls, exercises, references, and a Compiler Explorer link.
- A dependency-free Python site generator in `website/`, and a `lesson.toml` for every example.
- An interface in 25 languages, including Simplified and Traditional Chinese and the right-to-left Arabic, Persian, and
  Hebrew. The site follows the browser's language until the reader picks one, and validates every translation at build
  time.
- Website features: light and dark themes (with yellow links in dark mode), copy buttons, lesson filters by text and
  level, a "Suggest an edit" link on each lesson, and the version (`Version: YYYY-MM-DD (sha)`) in the footer.
- npm scripts for the whole repository: `build`, `test`, `format`, `lint`, `coverage`, `check`, and narrower variants.
  Prettier, ESLint, Ruff, and ShellCheck join clang-format, and `.nvmrc` selects Node.js 26.
- Coverage for the website generator (coverage.py) and for the website script and CI tools (Node.js test runner). The
  targets for all three parts live in `coverage.config.json`.
- A pull request coverage comment in the style of the Vitest Coverage Report Action, with a status, 🎯 target, and
  covered/total for every metric, plus per-file coverage. CI also adds the report to the run's summary.
- A Badges workflow that publishes the C++ share badge to the `badges` branch, and README badges for deployment, the
  C++ share, Prettier, Node.js, and privacy.
- A Deploy workflow (`deploy.yaml`) that builds the site for pull requests and deploys it from `main`.
- `make sanitize`, `make site`, `make site-serve`, `make site-test`, and `make site-coverage`.
- Tests for `fold-left-fold-right`, `parallel-transform`, `thread-safe-queue`, `unique-ptr-basics`, and
  `virtual-interface`, and stronger tests for `integer-factorization`, `multithread-sum`, `oop-with-exception`,
  `smart-ptr`, and `views-zip-enumerate`.
- `CODE_OF_CONDUCT.md`, `website/README.md`, `.editorconfig`, issue template contact links, and Dependabot updates for
  the npm development tools.

### Changed

- `make check` runs `make lint` and then the new `make sanitize`. CI lints everything in a separate job.
- `make coverage` reads the C++ targets from `coverage.config.json`, and gcovr searches only the example directories.
- GitHub's language statistics leave out the website and CI tooling, so they keep describing the C++ examples.
- `make clean` also removes the generated website.
- README, contribution, support, security, privacy, and pull request documentation describe the website, the npm
  scripts, the coverage targets, and the translation format.

### Fixed

- `smart-ptr`: copying or moving a `WeakPtr` no longer releases the same weak reference twice, assigning a `SharedPtr`
  from an object that the old value keeps alive (`node = node->next`) no longer reads freed memory, and `lock()`
  returns the original pointer instead of reinterpreting the control block's.
- `integer-factorization`: invalid numbers and unreadable or unwritable files produce an error and exit status 1, and
  trial division no longer overflows `i * i` near the largest 64-bit values.
- `thread-safe-queue`: `dequeue` moves elements out instead of copying them, and concurrent output lines no longer
  interleave.
- `fold-left-fold-right`: the right fold that returns the last element is named `fold_right_last`, and its comments
  describe it correctly.
- `views-zip-enumerate`: the callback parameter no longer defaults to a null function.
- `multithread-sum`: a data size of exactly `INT_MAX` is refused, because `std::iota` would overflow `int` while
  filling it.
- The pull request coverage comment never ran: GitHub matches the workflow names in `workflow_run` triggers as
  patterns, in which `+` is special, so the "C++ CI" workflow could not be matched. It is now named "CI".

## [2026-07-16]

### Added

- Make targets for formatting, linting, testing, sanitizer checks, and coverage.
- Aggregate coverage gates of 80% for lines and functions and 70% for branches, with HTML, XML, JSON, and text reports.
- Secure pull request coverage comments and uploaded coverage artifacts.
- Immutable commit pins for third-party GitHub Actions used by CI.
- Contribution, support, security, privacy, pull request, and dependency update policies.

### Changed

- CI now performs clean builds for AddressSanitizer, ThreadSanitizer, and UndefinedBehaviorSanitizer.
- The CI ThreadSanitizer job now builds a pinned, sanitizer-aware oneTBB to avoid reports caused by an uninstrumented
  parallel STL backend.
- UndefinedBehaviorSanitizer findings now terminate the affected test immediately.
- Local WSL2 checks skip the unsupported GCC ThreadSanitizer runtime by default while native Linux CI retains it.
- Example link rules now honor shared linker flags.
- Pi tests validate numeric output without requiring `bc`.
- Sudoku and smart pointer examples print real line breaks instead of escaped text.
- README build instructions, CI documentation, project commands, and badges were expanded and corrected.
