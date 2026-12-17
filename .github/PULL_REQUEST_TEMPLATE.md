## Summary

Describe the problem and the approach taken.

## Validation

- [ ] `npm run check` passes, or any check that could not run is explained below
- [ ] Relevant example tests pass under the sanitizers (`make sanitize`)
- [ ] Coverage meets the targets in `coverage.config.json` (`npm run coverage`)
- [ ] `make site-test` passes, and new or changed examples have an accurate `lesson.toml`
- [ ] Website changes were checked in a browser (`make site-serve`), including dark mode and a right-to-left language

## Checklist

- [ ] The change is focused and follows the existing style (`npm run format`)
- [ ] New behavior has meaningful tests
- [ ] Documentation and `CHANGELOG.md` are updated when appropriate
- [ ] New interface text is in `website/lang/en.json`, and translations keep its placeholders
- [ ] No generated binaries, coverage reports, or `_site/` files are included

## Additional context

Include sanitizer output, screenshots of website changes, performance notes, or follow-up work when relevant.
