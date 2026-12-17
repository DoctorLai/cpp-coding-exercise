#!/usr/bin/env node
/**
 * Combines the coverage reports of the C++ examples (gcovr), the website generator (coverage.py), and the website
 * script (Node.js test runner), and checks them against the targets in coverage.config.json.
 *
 *   node scripts/coverage.mjs report [--check]  write coverage/coverage-summary.json and coverage/coverage-report.md
 *   node scripts/coverage.mjs check             fail if a report is missing or below its targets
 *   node scripts/coverage.mjs markdown <summary.json> [--repository owner/name] [--commit sha]
 *                                      [--run-number n] [--run-url url]
 *                                               print the pull request comment for a summary
 *
 * The markdown command runs in a workflow that can write pull request comments, on a summary that a pull request
 * produced. It therefore validates the summary strictly and copies nothing from it into the comment except numbers
 * and file paths made of safe characters.
 */

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

export const SCHEMA_VERSION = 1;
export const COMPONENTS = Object.freeze([
  { id: "cpp", title: "C++ examples", metrics: ["lines", "functions", "branches"] },
  { id: "python", title: "Website generator (Python)", metrics: ["statements", "branches"] },
  { id: "javascript", title: "Website script and CI tools (JavaScript)", metrics: ["lines", "functions", "branches"] },
]);
const LABELS = { lines: "Lines", statements: "Statements", functions: "Functions", branches: "Branches" };
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const MAX_FILES = 2000;
// Relative paths whose segments do not start with a dot (so no ".."), without characters that Markdown or HTML treat
// specially.
const SAFE_PATH = /^[A-Za-z0-9_+-][A-Za-z0-9_.+-]*(?:\/[A-Za-z0-9_+-][A-Za-z0-9_.+-]*)*$/;
const SAFE_REPOSITORY = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const SAFE_COMMIT = /^[0-9a-f]{7,64}$/;
const SAFE_URL = /^https:\/\/[A-Za-z0-9.-]+(?::\d+)?(?:\/[A-Za-z0-9._~%/-]*)?$/;
const WORKFLOW = "C++ CI";

function isObject(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail(message) {
  throw new Error(message);
}

/** Returns a path relative to the repository root, with forward slashes. */
export function normalizePath(file, root = ROOT) {
  return path
    .relative(root, path.resolve(root, String(file)))
    .split(path.sep)
    .join("/");
}

/** Formats a percentage rounded down to two decimals, so that 99.999% never shows as 100%. */
export function formatPercent({ covered, total }) {
  return total === 0 ? "100%" : `${Math.floor((covered * 10000) / total) / 100}%`;
}

/** Whether a metric reaches its target percentage, compared without rounding. An empty metric always does. */
export function meetsTarget({ covered, total }, target) {
  return total === 0 || covered * 100 >= target * total;
}

function metric(covered, total) {
  return { covered: Number(covered ?? 0), total: Number(total ?? 0) };
}

/** Reads gcovr's --json-summary report. */
export function fromGcovr(report, root = ROOT) {
  const metrics = (entry) => ({
    lines: metric(entry.line_covered, entry.line_total),
    functions: metric(entry.function_covered, entry.function_total),
    branches: metric(entry.branch_covered, entry.branch_total),
  });
  const files = (report.files ?? []).map((file) => ({
    path: normalizePath(file.filename, root),
    metrics: metrics(file),
  }));
  return { totals: metrics(report), files };
}

/** Reads coverage.py's JSON report. */
export function fromCoveragePy(report, root = ROOT) {
  const metrics = (summary) => ({
    statements: metric(summary.covered_lines, summary.num_statements),
    branches: metric(summary.covered_branches, summary.num_branches),
  });
  const files = Object.entries(report.files ?? {}).map(([file, data]) => ({
    path: normalizePath(file, root),
    metrics: metrics(data.summary),
  }));
  return { totals: metrics(report.totals), files };
}

/** Reads an LCOV report, such as the one written by node --test --experimental-test-coverage. */
export function fromLcov(text, root = ROOT) {
  const counters = { LF: "lines", LH: "lines", FNF: "functions", FNH: "functions", BRF: "branches", BRH: "branches" };
  const names = ["lines", "functions", "branches"];
  const files = [];
  let current = null;
  for (const line of text.split(/\r?\n/)) {
    const separator = line.indexOf(":");
    const tag = separator < 0 ? line.trim() : line.slice(0, separator);
    const value = separator < 0 ? "" : line.slice(separator + 1).trim();
    if (tag === "SF") {
      const metrics = Object.fromEntries(names.map((name) => [name, { covered: 0, total: 0 }]));
      current = { path: normalizePath(value, root), metrics };
    } else if (tag === "end_of_record" && current) {
      files.push(current);
      current = null;
    } else if (current && Object.hasOwn(counters, tag)) {
      current.metrics[counters[tag]][tag.endsWith("H") ? "covered" : "total"] = Number(value);
    }
  }
  const totals = Object.fromEntries(
    names.map((name) => [
      name,
      {
        covered: files.reduce((sum, file) => sum + file.metrics[name].covered, 0),
        total: files.reduce((sum, file) => sum + file.metrics[name].total, 0),
      },
    ]),
  );
  return { totals, files };
}

function checkTarget(value, where) {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0 || value > 100) {
    fail(`${where} must be a percentage from 0 to 100`);
  }
  return value;
}

function checkMetric(value, where) {
  if (!isObject(value)) {
    fail(`${where} must be an object`);
  }
  const { covered, total } = value;
  if (!Number.isSafeInteger(covered) || !Number.isSafeInteger(total) || covered < 0 || covered > total) {
    fail(`${where} must hold whole numbers with 0 <= covered <= total`);
  }
  return { covered, total };
}

function checkMetrics(value, names, where, check) {
  if (!isObject(value)) {
    fail(`${where} must be an object`);
  }
  return Object.fromEntries(names.map((name) => [name, check(value[name], `${where}.${name}`)]));
}

/** Validates the targets read from coverage.config.json. */
export function validateTargets(config) {
  if (!isObject(config)) {
    fail("coverage.config.json must contain an object");
  }
  return Object.fromEntries(
    COMPONENTS.map(({ id, metrics }) => [
      id,
      checkMetrics(config[id], metrics, `coverage.config.json ${id}`, checkTarget),
    ]),
  );
}

/** Validates a coverage summary and returns a copy that holds only the known fields. */
export function validateSummary(data) {
  if (!isObject(data) || data.schemaVersion !== SCHEMA_VERSION || !isObject(data.components)) {
    fail(`the coverage summary must be an object with schemaVersion ${SCHEMA_VERSION} and components`);
  }
  const known = new Map(COMPONENTS.map((component) => [component.id, component]));
  const components = {};
  for (const [id, value] of Object.entries(data.components)) {
    const component = known.get(id) ?? fail(`unknown coverage component '${id}'`);
    if (!isObject(value) || !Array.isArray(value.files) || value.files.length > MAX_FILES) {
      fail(`coverage component '${id}' must have targets, totals, and at most ${MAX_FILES} files`);
    }
    const files = value.files.map((file, index) => {
      const where = `${id}.files[${index}]`;
      if (!isObject(file) || typeof file.path !== "string" || file.path.length > 300 || !SAFE_PATH.test(file.path)) {
        fail(`${where} must have a relative path made of letters, digits, and _ . + - /`);
      }
      return {
        path: file.path,
        metrics: checkMetrics(file.metrics, component.metrics, `${where}.metrics`, checkMetric),
      };
    });
    components[id] = {
      targets: checkMetrics(value.targets, component.metrics, `${id}.targets`, checkTarget),
      totals: checkMetrics(value.totals, component.metrics, `${id}.totals`, checkMetric),
      files,
    };
  }
  return { schemaVersion: SCHEMA_VERSION, components };
}

/** Builds the summary from parsed reports; components without a report are left out. */
export function buildSummary(reports, targets) {
  const components = {};
  for (const { id } of COMPONENTS) {
    if (reports[id]) {
      const files = [...reports[id].files].sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0));
      components[id] = { targets: targets[id], totals: reports[id].totals, files };
    }
  }
  return validateSummary({ schemaVersion: SCHEMA_VERSION, components });
}

/** Lists every missing report and every metric below its target. */
export function findShortfalls(summary, targets) {
  const problems = [];
  for (const { id, title, metrics } of COMPONENTS) {
    const component = summary.components[id];
    if (!component) {
      problems.push(`${title}: no coverage report`);
      continue;
    }
    for (const name of metrics) {
      const value = component.totals[name];
      const target = targets[id][name];
      if (!meetsTarget(value, target)) {
        problems.push(`${title}: ${LABELS[name].toLowerCase()} ${formatPercent(value)} is below the ${target}% target`);
      }
    }
  }
  return problems;
}

function checkContext({ repository, commit, runNumber, runUrl, serverUrl = "https://github.com" } = {}) {
  const context = { serverUrl: SAFE_URL.test(serverUrl) ? serverUrl.replace(/\/+$/, "") : "https://github.com" };
  if (repository && SAFE_REPOSITORY.test(repository)) {
    context.repository = repository;
  }
  if (commit && SAFE_COMMIT.test(commit)) {
    context.commit = commit;
  }
  if (/^[1-9]\d{0,9}$/.test(String(runNumber ?? ""))) {
    context.runNumber = String(runNumber);
  }
  if (runUrl && SAFE_URL.test(runUrl)) {
    context.runUrl = runUrl;
  }
  return context;
}

function fileCell(file, context) {
  const name = `\`${file}\``;
  if (!context.repository || !context.commit) {
    return name;
  }
  return `[${name}](${context.serverUrl}/${context.repository}/blob/${context.commit}/${file})`;
}

function footer(context) {
  const parts = ["Generated"];
  if (context.runNumber) {
    const run = `#${context.runNumber}`;
    parts.push(`in workflow ${context.runUrl ? `<a href="${context.runUrl}">${run}</a>` : run}`);
  }
  if (context.commit) {
    const short = context.commit.slice(0, 7);
    const url = context.repository ? `${context.serverUrl}/${context.repository}/commit/${context.commit}` : "";
    parts.push(`for commit ${url ? `<a href="${url}">${short}</a>` : short}`);
  }
  parts.push(`by the ${WORKFLOW} workflow`);
  return `<em>${parts.join(" ")}</em>`;
}

/** Renders the summary as Markdown in the layout of the Vitest Coverage Report Action. */
export function renderMarkdown(summary, options = {}) {
  const context = checkContext(options);
  const lines = ["## Coverage Report", ""];
  for (const { id, title, metrics } of COMPONENTS) {
    const component = summary.components[id];
    if (!component) {
      continue;
    }
    lines.push(`### ${title}`, "", "| Status | Category | Percentage | Covered / Total |", "| :-: | :-: | :-: | :-: |");
    for (const name of metrics) {
      const value = component.totals[name];
      const target = component.targets[name];
      const status = meetsTarget(value, target) ? "🔵" : "🔴";
      lines.push(
        `| ${status} | ${LABELS[name]} | ${formatPercent(value)} (🎯 ${target}%) | ${value.covered} / ${value.total} |`,
      );
    }
    if (component.files.length > 0) {
      lines.push("", "<details><summary>File Coverage</summary>", "");
      lines.push(`| File | ${metrics.map((name) => LABELS[name]).join(" | ")} |`);
      lines.push(`| :-- | ${metrics.map(() => "--:").join(" | ")} |`);
      for (const file of component.files) {
        const cells = metrics.map((name) => (file.metrics[name].total === 0 ? "–" : formatPercent(file.metrics[name])));
        lines.push(`| ${fileCell(file.path, context)} | ${cells.join(" | ")} |`);
      }
      lines.push("", "</details>");
    }
    lines.push("");
  }
  if (Object.keys(summary.components).length === 0) {
    lines.push("No coverage reports were found.", "");
  }
  lines.push(footer(context));
  return `${lines.join("\n")}\n`;
}

/** Renders the summary as a plain-text table for the terminal. */
export function renderText(summary) {
  const lines = [];
  for (const { id, title, metrics } of COMPONENTS) {
    const component = summary.components[id];
    if (!component) {
      continue;
    }
    lines.push(title);
    for (const name of metrics) {
      const value = component.totals[name];
      const target = component.targets[name];
      const status = meetsTarget(value, target) ? "ok" : "BELOW TARGET";
      const counts = `${value.covered} / ${value.total}`;
      lines.push(
        `  ${LABELS[name].padEnd(11)}${formatPercent(value).padStart(8)}  ${counts.padStart(13)}  target ${target}%  ${status}`,
      );
    }
  }
  return `${lines.join("\n")}\n`;
}

function parseOptions(args) {
  const options = { positional: [] };
  for (let index = 0; index < args.length; index++) {
    const arg = args[index];
    if (arg === "--check") {
      options.check = true;
    } else if (arg.startsWith("--")) {
      if (index + 1 >= args.length) {
        fail(`${arg} needs a value`);
      }
      options[arg.slice(2).replace(/-([a-z])/g, (_, letter) => letter.toUpperCase())] = args[++index];
    } else {
      options.positional.push(arg);
    }
  }
  return options;
}

function readJson(file) {
  return JSON.parse(readFileSync(file, "utf8"));
}

/** Describes the current GitHub Actions run, for links in the job summary. */
function githubContext(env) {
  if (!env.GITHUB_REPOSITORY) {
    return {};
  }
  const serverUrl = env.GITHUB_SERVER_URL || "https://github.com";
  return {
    repository: env.GITHUB_REPOSITORY,
    commit: env.GITHUB_SHA,
    runNumber: env.GITHUB_RUN_NUMBER,
    runUrl: env.GITHUB_RUN_ID ? `${serverUrl}/${env.GITHUB_REPOSITORY}/actions/runs/${env.GITHUB_RUN_ID}` : undefined,
    serverUrl,
  };
}

function check(summary, targets, io) {
  const problems = findShortfalls(summary, targets);
  for (const problem of problems) {
    io.stderr.write(`error: ${problem}\n`);
  }
  if (problems.length === 0) {
    io.stdout.write("Coverage meets every target in coverage.config.json.\n");
  }
  return problems.length === 0 ? 0 : 1;
}

function report(root, options, io, env) {
  const directory = path.join(root, "coverage");
  const targets = validateTargets(readJson(path.join(root, "coverage.config.json")));
  const sources = [
    ["cpp", "summary.json", "coverage:cpp", (file) => fromGcovr(readJson(file), root)],
    ["python", "python/coverage.json", "coverage:site", (file) => fromCoveragePy(readJson(file), root)],
    ["javascript", "js/lcov.info", "coverage:js", (file) => fromLcov(readFileSync(file, "utf8"), root)],
  ];
  const reports = {};
  for (const [id, name, script, parse] of sources) {
    const file = path.join(directory, name);
    if (existsSync(file)) {
      reports[id] = parse(file);
    } else {
      io.stderr.write(`warning: coverage/${name} not found; run npm run ${script}\n`);
    }
  }
  const summary = buildSummary(reports, targets);
  mkdirSync(directory, { recursive: true });
  writeFileSync(path.join(directory, "coverage-summary.json"), `${JSON.stringify(summary, null, 2)}\n`);
  writeFileSync(path.join(directory, "coverage-report.md"), renderMarkdown(summary, githubContext(env)));
  io.stdout.write(renderText(summary));
  return options.check ? check(summary, targets, io) : 0;
}

/** Runs the command line and returns the exit status. */
export function main(args, { root = ROOT, stdout = process.stdout, stderr = process.stderr, env = process.env } = {}) {
  const io = { stdout, stderr };
  try {
    const [command, ...rest] = args;
    const options = parseOptions(rest);
    if (command === "report") {
      return report(root, options, io, env);
    }
    if (command === "check") {
      const targets = validateTargets(readJson(path.join(root, "coverage.config.json")));
      return check(validateSummary(readJson(path.join(root, "coverage", "coverage-summary.json"))), targets, io);
    }
    if (command === "markdown" && options.positional.length === 1) {
      stdout.write(renderMarkdown(validateSummary(readJson(options.positional[0])), options));
      return 0;
    }
    stderr.write("usage: node scripts/coverage.mjs report [--check] | check | markdown <summary.json> [options]\n");
    return 2;
  } catch (error) {
    stderr.write(`error: ${error.message}\n`);
    return 1;
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}
