#!/usr/bin/env node
/**
 * Writes the Shields.io endpoint file behind the README's C++ badge: the share of C++ in GitHub's language statistics.
 * The Badges workflow publishes it to the badges branch, so that the protected main branch never receives generated
 * commits.
 *
 *   node scripts/badges.mjs --output <directory> --languages <languages.json>
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

// GitHub Linguist's color for C++, as in the repository's language bar.
const CPP_COLOR = "f34b7d";
const USAGE = "usage: node scripts/badges.mjs --output <directory> --languages <languages.json>\n";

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

/** Runs the command line and returns the exit status. */
export function main(args, { stdout = process.stdout, stderr = process.stderr } = {}) {
  const options = {};
  for (let index = 0; index < args.length; index += 2) {
    const name = args[index];
    if (!["--output", "--languages"].includes(name) || index + 1 >= args.length) {
      stderr.write(USAGE);
      return 2;
    }
    options[name.slice(2)] = args[index + 1];
  }
  if (!options.output || !options.languages) {
    stderr.write(USAGE);
    return 2;
  }
  try {
    const badge = languageBadge(JSON.parse(readFileSync(options.languages, "utf8")));
    mkdirSync(options.output, { recursive: true });
    writeFileSync(path.join(options.output, "cpp.json"), `${JSON.stringify(badge, null, 2)}\n`);
    stdout.write(`cpp.json: ${badge.label} ${badge.message}\n`);
    return 0;
  } catch (error) {
    stderr.write(`error: ${error.message}\n`);
    return 1;
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}
