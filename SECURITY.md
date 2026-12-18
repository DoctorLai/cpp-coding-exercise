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
- The website is static, and every page has a Content Security Policy. The page's only inline script, which the
  policy allows by its hash, loads the other scripts. Without ads, the policy allows nothing but the site's own files
  and the hosts of Google Analytics. With Google AdSense enabled, it follows Google's strict policy for AdSense: scripts
  run only if the inline script loads them, directly or through the scripts that it loaded, and other resources are
  not restricted. The generator escapes lesson text and rejects every link scheme except `https://`, and the browser
  script inserts translations as text, never as HTML.
- Workflows request the least permissions they need and pin every action to a full commit SHA. Pull request code runs
  without write access. The coverage comment workflow never runs pull request code: it validates the uploaded summary
  and renders it with the script from `main`. Only workflow runs on `main`, never pull requests, deploy the website or update the badge.
- Dependabot keeps the GitHub Actions and the npm development tools up to date.
