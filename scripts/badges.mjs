#!/usr/bin/env node
/**
 * Writes the Shields.io endpoint files behind the README's dynamic badges. The Badges workflow publishes them to the
 * badges branch, so that the protected main branch never receives generated commits.
 *
 *   cpp.json       the share of C++ in the repository, from GitHub's language statistics
 *   coverage.json  the coverage of each part of the repository, from coverage/coverage-summary.json
 *
 *   node scripts/badges.mjs --output <directory> [--languages <languages.json>] [--coverage <coverage-summary.json>]
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

import { COMPONENTS, formatPercent, meetsTarget, validateSummary } from "./coverage.mjs";

// GitHub Linguist's color for C++, as in the repository's language bar.
const CPP_COLOR = "f34b7d";
const SHORT_NAMES = { cpp: "C++", python: "Python", javascript: "JS" };

/** Returns a language's share of the repository in percent, rounded to one decimal. */
export function languageShare(languages, name) {
  const sizes = Object.values(languages ?? {});
  if (sizes.length === 0 || !sizes.every((size) => Number.isSafeInteger(size) && size >= 0)) {
    throw new Error("language statistics must map language names to byte counts");
  }
  const total = sizes.reduce((sum, size) => sum + size, 0);
  const size = Object.hasOwn(languages, name) ? languages[name] : 0;
  return total === 0 ? 0 : Math.round((size / total) * 1000) / 10;
}

/** Badge with the share of C++ in GitHub's language statistics (GET /repos/{owner}/{repo}/languages). */
export function languageBadge(languages, name = "C++", color = CPP_COLOR) {
  return { schemaVersion: 1, label: name, message: `${languageShare(languages, name)}%`, color };
}

/** Badge with the first metric of every component, red when any metric misses its target. */
export function coverageBadge(summary) {
  const parts = [];
  let healthy = true;
  for (const { id, metrics } of COMPONENTS) {
    const component = summary.components[id];
    if (!component) {
      continue;
    }
    parts.push(`${SHORT_NAMES[id]} ${formatPercent(component.totals[metrics[0]])}`);
    healthy &&= metrics.every((name) => meetsTarget(component.totals[name], component.targets[name]));
  }
  if (parts.length === 0) {
    throw new Error("the coverage summary has no components");
  }
  return { schemaVersion: 1, label: "coverage", message: parts.join(" · "), color: healthy ? "brightgreen" : "red" };
}

function readJson(file) {
  return JSON.parse(readFileSync(file, "utf8"));
}

/** Runs the command line and returns the exit status. */
export function main(args, { stdout = process.stdout, stderr = process.stderr } = {}) {
  const options = {};
  for (let index = 0; index < args.length; index += 2) {
    const name = args[index];
    if (!["--output", "--languages", "--coverage"].includes(name) || index + 1 >= args.length) {
      stderr.write("usage: node scripts/badges.mjs --output <dir> [--languages <file>] [--coverage <file>]\n");
      return 2;
    }
    options[name.slice(2)] = args[index + 1];
  }
  if (!options.output || !(options.languages || options.coverage)) {
    stderr.write("error: give --output and at least one of --languages and --coverage\n");
    return 2;
  }
  try {
    const badges = {};
    if (options.languages) {
      badges["cpp.json"] = languageBadge(readJson(options.languages));
    }
    if (options.coverage) {
      badges["coverage.json"] = coverageBadge(validateSummary(readJson(options.coverage)));
    }
    mkdirSync(options.output, { recursive: true });
    for (const [name, badge] of Object.entries(badges)) {
      writeFileSync(path.join(options.output, name), `${JSON.stringify(badge, null, 2)}\n`);
      stdout.write(`${name}: ${badge.label} ${badge.message}\n`);
    }
    return 0;
  } catch (error) {
    stderr.write(`error: ${error.message}\n`);
    return 1;
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}
