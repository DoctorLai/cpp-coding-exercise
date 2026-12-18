# Security Policy

## Supported versions

This repository does not publish versioned packages. Security fixes are applied to the latest commit on the `main` branch,
from which the website is also deployed.

## Reporting a vulnerability

Do not open a public issue for a suspected vulnerability. Use GitHub's private vulnerability reporting feature:

https://github.com/DoctorLai/cpp-coding-exercise/security/advisories/new

If that form is not available, contact the maintainer privately through the details on their
[GitHub profile](https://github.com/DoctorLai) and leave exploit details out of the first message.

Include the affected example or page, compiler and platform or browser details, reproduction steps, expected impact, and
any sanitizer output. Please allow a reasonable period for investigation before public disclosure.

## Scope

Reports involving memory safety, undefined behavior, data races, unsafe ownership, or workflow privilege escalation are
particularly useful. For the website, this includes script injection through lesson content or translations, a way
around its Content Security Policy, and anything that lets a pull request write to the repository, its comments, or the
`badges` branch. General correctness bugs that have no security impact should use the public bug report template.

## Safeguards

- CI builds and tests every example under AddressSanitizer, ThreadSanitizer, and UndefinedBehaviorSanitizer.
- The website is static. Every page has a Content Security Policy that allows only its own script, style sheet,
  images, and language files, plus Google Analytics, which loads through the Google tag shared by doctorlai.github.io
  sites. The generator escapes lesson text and rejects every link scheme
  except `https://`, and the browser script inserts translations as text, never as HTML.
- Workflows request the least permissions they need and pin every action to a full commit SHA. Pull request code runs
  without write access. The coverage comment workflow never runs pull request code: it validates the uploaded summary
  and renders it with the script from `main`. Only workflow runs on `main`, never pull requests, deploy the website or update the badge.
- Dependabot keeps the GitHub Actions and the npm development tools up to date.
