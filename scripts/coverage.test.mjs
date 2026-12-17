import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";

import {
  buildSummary,
  findShortfalls,
  formatPercent,
  fromCoveragePy,
  fromGcovr,
  fromLcov,
  main,
  meetsTarget,
  renderMarkdown,
  renderText,
  validateSummary,
  validateTargets,
} from "./coverage.mjs";

const TARGETS = {
  cpp: { lines: 80, functions: 80, branches: 70 },
  python: { statements: 90, branches: 85 },
  javascript: { lines: 90, functions: 90, branches: 80 },
};
const GCOVR = {
  line_covered: 9,
  line_total: 10,
  function_covered: 2,
  function_total: 2,
  branch_covered: 3,
  branch_total: 4,
  files: [
    {
      filename: "rot47/main.cpp",
      line_covered: 9,
      line_total: 10,
      function_covered: 2,
      function_total: 2,
      branch_covered: 3,
      branch_total: 4,
    },
  ],
};
const COVERAGE_PY = {
  totals: { covered_lines: 95, num_statements: 100, covered_branches: 17, num_branches: 20 },
  files: {
    "website/build.py": { summary: { covered_lines: 95, num_statements: 100, covered_branches: 17, num_branches: 20 } },
  },
};

function lcov(root) {
  return [
    "TN:",
    `SF:${path.join(root, "website", "assets", "site.js")}`,
    "FN:1,init",
    "FNDA:1,init",
    "FNF:4",
    "FNH:4",
    "DA:1,1",
    "LF:100",
    "LH:96",
    "BRF:10",
    "BRH:9",
    "end_of_record",
    "SF:scripts/coverage.mjs",
    "FNF:2",
    "FNH:2",
    "LF:50",
    "LH:40",
    "BRF:0",
    "BRH:0",
    "end_of_record",
    "",
  ].join("\n");
}

function output() {
  const stream = { text: "", write: (chunk) => (stream.text += chunk) };
  return stream;
}

function summary(overrides = {}) {
  return buildSummary(
    {
      cpp: fromGcovr(GCOVR, "/repo"),
      python: fromCoveragePy(COVERAGE_PY, "/repo"),
      javascript: fromLcov(lcov("/repo"), "/repo"),
      ...overrides,
    },
    TARGETS,
  );
}

describe("report parsers", () => {
  it("read gcovr, coverage.py, and LCOV reports into the same shape", () => {
    assert.deepEqual(fromGcovr(GCOVR, "/repo"), {
      totals: {
        lines: { covered: 9, total: 10 },
        functions: { covered: 2, total: 2 },
        branches: { covered: 3, total: 4 },
      },
      files: [
        {
          path: "rot47/main.cpp",
          metrics: {
            lines: { covered: 9, total: 10 },
            functions: { covered: 2, total: 2 },
            branches: { covered: 3, total: 4 },
          },
        },
      ],
    });
    const python = fromCoveragePy(COVERAGE_PY, "/repo");
    assert.deepEqual(python.totals, { statements: { covered: 95, total: 100 }, branches: { covered: 17, total: 20 } });
    assert.equal(python.files[0].path, "website/build.py");
  });

  it("sums LCOV records and makes absolute paths relative to the repository", () => {
    const report = fromLcov(lcov("/repo"), "/repo");
    assert.deepEqual(
      report.files.map((file) => file.path),
      ["website/assets/site.js", "scripts/coverage.mjs"],
    );
    assert.deepEqual(report.totals, {
      lines: { covered: 136, total: 150 },
      functions: { covered: 6, total: 6 },
      branches: { covered: 9, total: 10 },
    });
  });
});

describe("percentages", () => {
  it("round down so that incomplete coverage never shows as 100%", () => {
    assert.equal(formatPercent({ covered: 99999, total: 100000 }), "99.99%");
    assert.equal(formatPercent({ covered: 2, total: 3 }), "66.66%");
    assert.equal(formatPercent({ covered: 29, total: 100 }), "29%");
    assert.equal(formatPercent({ covered: 0, total: 0 }), "100%");
  });

  it("compare with targets exactly", () => {
    assert.equal(meetsTarget({ covered: 7, total: 10 }, 70), true);
    assert.equal(meetsTarget({ covered: 69999, total: 100000 }, 70), false);
    assert.equal(meetsTarget({ covered: 0, total: 0 }, 100), true);
  });
});

describe("validateSummary", () => {
  it("accepts a summary built from reports and drops unknown fields", () => {
    const data = { ...summary(), extra: "<script>" };
    data.components.cpp.files[0].note = "ignored";
    const checked = validateSummary(data);
    assert.equal(checked.extra, undefined);
    assert.equal(checked.components.cpp.files[0].note, undefined);
  });

  it("rejects summaries that could inject content or lie about numbers", () => {
    const cases = [
      [(data) => (data.schemaVersion = 2), /schemaVersion/],
      [(data) => (data.components.rust = data.components.cpp), /unknown coverage component 'rust'/],
      [(data) => (data.components.cpp.files[0].path = "../secret"), /relative path/],
      [(data) => (data.components.cpp.files[0].path = "/etc/passwd"), /relative path/],
      [(data) => (data.components.cpp.files[0].path = ".github/x.js"), /relative path/],
      [(data) => (data.components.cpp.files[0].path = "a|b<img src=x>"), /relative path/],
      [(data) => (data.components.cpp.totals.lines = { covered: 11, total: 10 }), /covered <= total/],
      [(data) => (data.components.cpp.totals.lines = { covered: 1.5, total: 10 }), /whole numbers/],
      [(data) => delete data.components.python.totals.branches, /python.totals.branches must be an object/],
      [(data) => (data.components.cpp.targets.lines = 101), /percentage from 0 to 100/],
      [(data) => (data.components.cpp.files = Array(2001).fill(data.components.cpp.files[0])), /at most 2000 files/],
    ];
    for (const [change, message] of cases) {
      const data = structuredClone(summary());
      change(data);
      assert.throws(() => validateSummary(data), message);
    }
  });

  it("checks the targets in coverage.config.json", () => {
    assert.deepEqual(validateTargets(TARGETS), TARGETS);
    assert.throws(() => validateTargets({ ...TARGETS, python: { statements: 90 } }), /python.branches/);
  });
});

describe("renderMarkdown", () => {
  it("shows each metric with its status, target, and counts", () => {
    const markdown = renderMarkdown(summary());
    assert.match(markdown, /^## Coverage Report\n\n### C\+\+ examples\n/);
    for (const row of [
      "| 🔵 | Lines | 90% (🎯 80%) | 9 / 10 |",
      "| 🔵 | Branches | 75% (🎯 70%) | 3 / 4 |",
      "| 🔵 | Statements | 95% (🎯 90%) | 95 / 100 |",
      "| 🔵 | Branches | 85% (🎯 85%) | 17 / 20 |",
      "| 🔵 | Lines | 90.66% (🎯 90%) | 136 / 150 |",
      "| `scripts/coverage.mjs` | 80% | 100% | – |",
    ]) {
      assert.ok(markdown.includes(`\n${row}\n`), row);
    }
    assert.equal(markdown.match(/<details><summary>File Coverage<\/summary>/g).length, 3);
    assert.ok(markdown.endsWith("\n<em>Generated by the C++ CI workflow</em>\n"));
  });

  it("marks metrics below their target", () => {
    const markdown = renderMarkdown(summary({ cpp: fromGcovr({ ...GCOVR, branch_covered: 2 }, "/repo") }));
    assert.match(markdown, /\| 🔴 \| Branches \| 50% \(🎯 70%\) \| 2 \/ 4 \|/);
  });

  it("links files, the workflow run, and the commit", () => {
    const commit = "c75b153c2a5e6f7d8e9f0a1b2c3d4e5f6a7b8c9d";
    const markdown = renderMarkdown(summary(), {
      repository: "DoctorLai/cpp-coding-exercise",
      commit,
      runNumber: "9",
      runUrl: "https://github.com/DoctorLai/cpp-coding-exercise/actions/runs/123",
    });
    const blob = `https://github.com/DoctorLai/cpp-coding-exercise/blob/${commit}/rot47/main.cpp`;
    assert.ok(markdown.includes(`| [\`rot47/main.cpp\`](${blob}) |`));
    assert.ok(
      markdown.endsWith(
        '<em>Generated in workflow <a href="https://github.com/DoctorLai/cpp-coding-exercise/actions/runs/123">#9</a> ' +
          `for commit <a href="https://github.com/DoctorLai/cpp-coding-exercise/commit/${commit}">c75b153</a> ` +
          "by the C++ CI workflow</em>\n",
      ),
    );
  });

  it("drops unsafe link values", () => {
    const markdown = renderMarkdown(summary(), {
      repository: "evil/repo) [x](https://evil.example",
      commit: "not-a-sha",
      runNumber: "1; rm",
      runUrl: 'javascript:alert(1)"',
    });
    assert.ok(markdown.endsWith("<em>Generated by the C++ CI workflow</em>\n"));
    assert.ok(!markdown.includes("evil"));
    assert.ok(!markdown.includes("javascript:"));
  });

  it("explains an empty summary", () => {
    assert.match(renderMarkdown(buildSummary({}, TARGETS)), /No coverage reports were found\./);
  });
});

describe("findShortfalls", () => {
  it("lists missing reports and metrics below target", () => {
    const low = summary({
      javascript: undefined,
      python: fromCoveragePy({ ...COVERAGE_PY, totals: { ...COVERAGE_PY.totals, covered_lines: 80 } }, "/repo"),
    });
    assert.deepEqual(findShortfalls(low, TARGETS), [
      "Website generator (Python): statements 80% is below the 90% target",
      "Website script and CI tools (JavaScript): no coverage report",
    ]);
    assert.deepEqual(findShortfalls(summary(), TARGETS), []);
    assert.match(renderText(low), /Statements +80% +80 \/ 100 +target 90% +BELOW TARGET/);
  });
});

describe("command line", () => {
  let root;

  beforeEach(() => {
    root = mkdtempSync(path.join(tmpdir(), "coverage-test-"));
    mkdirSync(path.join(root, "coverage", "python"), { recursive: true });
    mkdirSync(path.join(root, "coverage", "js"), { recursive: true });
    writeFileSync(path.join(root, "coverage.config.json"), JSON.stringify(TARGETS));
    writeFileSync(path.join(root, "coverage", "summary.json"), JSON.stringify(GCOVR));
    writeFileSync(path.join(root, "coverage", "python", "coverage.json"), JSON.stringify(COVERAGE_PY));
    writeFileSync(path.join(root, "coverage", "js", "lcov.info"), lcov(root));
  });

  afterEach(() => rmSync(root, { recursive: true, force: true }));

  function run(args, env = {}) {
    const stdout = output();
    const stderr = output();
    const status = main(args, { root, stdout, stderr, env });
    return { status, stdout: stdout.text, stderr: stderr.text };
  }

  it("writes the summary and report, and checks the targets", () => {
    const env = { GITHUB_REPOSITORY: "o/r", GITHUB_SHA: "abcdef1234567", GITHUB_RUN_NUMBER: "5", GITHUB_RUN_ID: "77" };
    const result = run(["report", "--check"], env);
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /Coverage meets every target/);
    const written = JSON.parse(readFileSync(path.join(root, "coverage", "coverage-summary.json"), "utf8"));
    assert.deepEqual(written, validateSummary(written));
    const markdown = readFileSync(path.join(root, "coverage", "coverage-report.md"), "utf8");
    assert.match(markdown, /<a href="https:\/\/github\.com\/o\/r\/actions\/runs\/77">#5<\/a>/);
    assert.equal(run(["check"]).status, 0);
  });

  it("fails when coverage is below a target or a report is missing", () => {
    rmSync(path.join(root, "coverage", "js", "lcov.info"));
    const result = run(["report", "--check"]);
    assert.equal(result.status, 1);
    assert.match(result.stderr, /warning: coverage\/js\/lcov\.info not found; run npm run coverage:js/);
    assert.match(result.stderr, /error: Website script and CI tools \(JavaScript\): no coverage report/);
    assert.equal(run(["report"]).status, 0);
  });

  it("renders a comment from a summary file and rejects bad input", () => {
    run(["report"]);
    const file = path.join(root, "coverage", "coverage-summary.json");
    const result = run(["markdown", file, "--repository", "o/r", "--commit", "abcdef1", "--run-number", "3"]);
    assert.equal(result.status, 0);
    assert.match(result.stdout, /for commit <a href="https:\/\/github\.com\/o\/r\/commit\/abcdef1">abcdef1<\/a>/);
    writeFileSync(file, "{");
    assert.equal(run(["markdown", file]).status, 1);
    assert.equal(run(["markdown"]).status, 2);
    assert.equal(run(["markdown", file, "--commit"]).status, 1);
    assert.equal(run(["unknown"]).status, 2);
  });
});
