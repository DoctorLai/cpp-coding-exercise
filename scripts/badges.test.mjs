import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { describe, it } from "node:test";

import { coverageBadge, languageBadge, languageShare, main } from "./badges.mjs";
import { buildSummary } from "./coverage.mjs";

const TARGETS = {
  cpp: { lines: 80, functions: 80, branches: 70 },
  python: { statements: 90, branches: 85 },
  javascript: { lines: 90, functions: 90, branches: 80 },
};

function metrics(names, covered, total) {
  return Object.fromEntries(names.map((name) => [name, { covered, total }]));
}

function summary({ cppBranches = 75 } = {}) {
  const cpp = { ...metrics(["lines", "functions"], 9363, 10000), branches: { covered: cppBranches, total: 100 } };
  return buildSummary(
    {
      cpp: { totals: cpp, files: [] },
      python: { totals: metrics(["statements", "branches"], 981, 1000), files: [] },
      javascript: { totals: metrics(["lines", "functions", "branches"], 95, 100), files: [] },
    },
    TARGETS,
  );
}

describe("language badge", () => {
  it("shows the share of C++ in GitHub's language statistics", () => {
    const languages = { "C++": 600, Python: 300, JavaScript: 100 };
    assert.equal(languageShare(languages, "C++"), 60);
    assert.equal(languageShare({ "C++": 1, Python: 2 }, "C++"), 33.3);
    assert.equal(languageShare({ Python: 2 }, "C++"), 0);
    assert.deepEqual(languageBadge(languages), { schemaVersion: 1, label: "C++", message: "60%", color: "f34b7d" });
  });

  it("rejects malformed statistics", () => {
    for (const languages of [{}, null, { "C++": -1 }, { "C++": "100" }]) {
      assert.throws(() => languageShare(languages, "C++"), /byte counts/);
    }
  });
});

describe("coverage badge", () => {
  it("lists every component and turns red when a target is missed", () => {
    assert.deepEqual(coverageBadge(summary()), {
      schemaVersion: 1,
      label: "coverage",
      message: "C++ 93.63% · Python 98.1% · JS 95%",
      color: "brightgreen",
    });
    assert.equal(coverageBadge(summary({ cppBranches: 69 })).color, "red");
    assert.throws(() => coverageBadge(buildSummary({}, TARGETS)), /no components/);
  });
});

describe("command line", () => {
  function run(args) {
    const stream = () => ({
      text: "",
      write(chunk) {
        this.text += chunk;
      },
    });
    const stdout = stream();
    const stderr = stream();
    return { status: main(args, { stdout, stderr }), stdout: stdout.text, stderr: stderr.text };
  }

  it("writes the endpoint files that Shields.io reads", () => {
    const directory = mkdtempSync(path.join(tmpdir(), "badges-test-"));
    try {
      const languages = path.join(directory, "languages.json");
      const coverage = path.join(directory, "coverage-summary.json");
      writeFileSync(languages, JSON.stringify({ "C++": 3, Python: 1 }));
      writeFileSync(coverage, JSON.stringify(summary()));
      const output = path.join(directory, "badges");
      const result = run(["--output", output, "--languages", languages, "--coverage", coverage]);
      assert.equal(result.status, 0, result.stderr);
      assert.equal(JSON.parse(readFileSync(path.join(output, "cpp.json"), "utf8")).message, "75%");
      assert.equal(JSON.parse(readFileSync(path.join(output, "coverage.json"), "utf8")).color, "brightgreen");
      assert.match(result.stdout, /^cpp\.json: C\+\+ 75%\ncoverage\.json: coverage C\+\+ 93\.63%/);

      writeFileSync(coverage, JSON.stringify({ schemaVersion: 1, components: { rust: {} } }));
      assert.equal(run(["--output", output, "--coverage", coverage]).status, 1);
    } finally {
      rmSync(directory, { recursive: true, force: true });
    }
  });

  it("explains its usage", () => {
    assert.equal(run([]).status, 2);
    assert.equal(run(["--output", "x"]).status, 2);
    assert.equal(run(["--output"]).status, 2);
    assert.equal(run(["--colour", "red"]).status, 2);
  });
});
