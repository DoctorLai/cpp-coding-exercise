import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { describe, it } from "node:test";

import { languageBadge, languageShare, main } from "./badges.mjs";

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

  it("writes the endpoint file that Shields.io reads", () => {
    const directory = mkdtempSync(path.join(tmpdir(), "badges-test-"));
    try {
      const languages = path.join(directory, "languages.json");
      writeFileSync(languages, JSON.stringify({ "C++": 3, Python: 1 }));
      const output = path.join(directory, "badges");
      const result = run(["--output", output, "--languages", languages]);
      assert.equal(result.status, 0, result.stderr);
      assert.equal(JSON.parse(readFileSync(path.join(output, "cpp.json"), "utf8")).message, "75%");
      assert.equal(result.stdout, "cpp.json: C++ 75%\n");

      writeFileSync(languages, JSON.stringify({}));
      assert.equal(run(["--output", output, "--languages", languages]).status, 1);
    } finally {
      rmSync(directory, { recursive: true, force: true });
    }
  });

  it("explains its usage", () => {
    assert.equal(run([]).status, 2);
    assert.equal(run(["--output", "x"]).status, 2);
    assert.equal(run(["--output"]).status, 2);
    assert.equal(run(["--coverage", "summary.json"]).status, 2);
  });
});
