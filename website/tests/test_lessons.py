"""Tests for lesson discovery, validation, amalgamation, Compiler Explorer links, and output capture."""

import base64
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zlib
from pathlib import Path

WEBSITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBSITE))

from lessons import (  # noqa: E402
    LEVELS,
    LessonError,
    amalgamate,
    capture_output,
    compiler_explorer_url,
    discover_example_dirs,
    load_lesson,
    load_lessons,
    load_site_config,
    parse_makefile_flags,
)

REPO_ROOT = WEBSITE.parent
CONFIG = load_site_config(WEBSITE / "site.toml")
# CloudFront, which serves godbolt.org, rejects URLs longer than 8192 bytes.
MAX_EXPLORER_URL = 8000
MINIMAL_LESSON = """
title = "Example"
summary = "A summary."
category = "oop"
level = "beginner"
standard = "C++17"
tags = ["tag"]
learn = ["Something."]
explanation = "How it works."
"""


def decode_explorer_state(url: str) -> dict:
    payload = url.removeprefix("https://godbolt.org/clientstate/")
    data = base64.urlsafe_b64decode(payload)
    # Compiler Explorer recognizes a zlib stream by the compression method in the low nibble.
    assert data[0] & 0x0F == 0x8
    return json.loads(zlib.decompress(data))


class ExampleDir:
    """A temporary example directory with a Makefile, sources, and lesson.toml."""

    def __init__(self, lesson: str = MINIMAL_LESSON, files: dict[str, str] | None = None, makefile: str = "") -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / "example"
        self.path.mkdir()
        (self.path / "Makefile").write_text(makefile or "include ../common.mk\n")
        (self.path / "lesson.toml").write_text(textwrap.dedent(lesson))
        for name, text in (files or {"main.cpp": "int main() {}\n"}).items():
            (self.path / name).write_text(text)

    def __enter__(self) -> "ExampleDir":
        return self

    def __exit__(self, *exc) -> None:
        self.tmp.cleanup()

    def load(self):
        return load_lesson(self.path, CONFIG)


class RepositoryLessonsTest(unittest.TestCase):
    def test_every_example_has_a_valid_lesson(self):
        lessons = load_lessons(REPO_ROOT, CONFIG)
        self.assertCountEqual(
            [lesson.slug for lesson in lessons], [path.name for path in discover_example_dirs(REPO_ROOT)]
        )

    def test_lessons_follow_category_order_then_level(self):
        lessons = load_lessons(REPO_ROOT, CONFIG)
        ranks = [(CONFIG.categories.index(lesson.category), LEVELS.index(lesson.level)) for lesson in lessons]
        self.assertEqual(ranks, sorted(ranks))

    def test_explorer_links_decode_and_stay_short(self):
        for lesson in load_lessons(REPO_ROOT, CONFIG):
            with self.subTest(lesson=lesson.slug):
                url = compiler_explorer_url(lesson, CONFIG.compiler_explorer)
                self.assertLess(len(url), MAX_EXPLORER_URL)
                executor = decode_explorer_state(url)["sessions"][0]["executors"][0]
                self.assertEqual(executor["compiler"]["id"], CONFIG.compiler_explorer.compiler)
                self.assertEqual(shlex.split(executor["arguments"]), list(lesson.args))
                options = executor["compiler"]["options"].split()
                for flag in lesson.cxxflags:
                    self.assertIn(flag, options)
                self.assertFalse(any(option.startswith("-l") for option in options))

    def test_tbb_is_selected_as_a_library_instead_of_a_linker_flag(self):
        lesson = load_lesson(REPO_ROOT / "parallel-transform", CONFIG)
        executor = decode_explorer_state(compiler_explorer_url(lesson, CONFIG.compiler_explorer))["sessions"][0][
            "executors"
        ][0]
        self.assertEqual(executor["compiler"]["libs"], [{"name": "tbb", "ver": "202113"}])

    @unittest.skipUnless(shutil.which("g++-14"), "g++-14 is required to compile amalgamated sources")
    def test_amalgamated_multi_file_examples_compile(self):
        multi_file = [lesson for lesson in load_lessons(REPO_ROOT, CONFIG) if len(lesson.sources) > 1]
        self.assertTrue(multi_file)
        for lesson in multi_file:
            with self.subTest(lesson=lesson.slug):
                result = subprocess.run(
                    ["g++-14", "-std=c++23", "-Wall", "-Wextra", "-Werror", "-fsyntax-only", "-x", "c++", "-"],
                    input=amalgamate(lesson),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)


class ValidationTest(unittest.TestCase):
    def assert_invalid(self, lesson: str, message: str, files: dict[str, str] | None = None) -> None:
        with ExampleDir(lesson, files) as example, self.assertRaisesRegex(LessonError, message):
            example.load()

    def test_minimal_lesson_uses_defaults(self):
        with ExampleDir() as example:
            lesson = example.load()
        self.assertEqual(lesson.slug, "example")
        self.assertEqual(lesson.args, ())
        self.assertEqual([source.name for source in lesson.sources], ["main.cpp"])
        self.assertIsNone(lesson.test_script)

    def test_unknown_key_is_rejected(self):
        self.assert_invalid(MINIMAL_LESSON + 'colour = "blue"\n', "unknown key.*colour")

    def test_missing_key_is_rejected(self):
        self.assert_invalid(MINIMAL_LESSON.replace('summary = "A summary."', ""), "missing required key 'summary'")

    def test_level_category_and_standard_are_checked(self):
        self.assert_invalid(MINIMAL_LESSON.replace('"beginner"', '"expert"'), "'level' must be one of")
        self.assert_invalid(MINIMAL_LESSON.replace('"oop"', '"cooking"'), "'category' must be one of")
        self.assert_invalid(MINIMAL_LESSON.replace('"C++17"', '"C++18"'), "'standard' must be one of")

    def test_lists_must_hold_non_empty_strings(self):
        self.assert_invalid(MINIMAL_LESSON.replace('["tag"]', "[]"), "'tags' must not be empty")
        self.assert_invalid(MINIMAL_LESSON.replace('["tag"]', "[1]"), "'tags' must be an array of strings")
        self.assert_invalid(MINIMAL_LESSON.replace('["tag"]', '[" "]'), "must not contain empty strings")

    def test_reference_urls_must_use_https(self):
        lesson = MINIMAL_LESSON + '[[references]]\ntitle = "x"\nurl = "http://example.com"\n'
        self.assert_invalid(lesson, "https://")

    def test_file_order_must_name_existing_sources(self):
        self.assert_invalid(MINIMAL_LESSON + 'files = ["missing.cpp"]\n', "missing source file")

    def test_invalid_toml_is_reported_with_its_path(self):
        self.assert_invalid("title = ", "invalid TOML")

    def test_all_invalid_lessons_are_reported_together(self):
        with ExampleDir("title = 1") as first:
            second = first.root / "second"
            second.mkdir()
            (second / "Makefile").write_text("")
            (second / "main.cpp").write_text("int main() {}\n")
            with self.assertRaises(LessonError) as raised:
                load_lessons(first.root, CONFIG)
        self.assertIn("example", str(raised.exception))
        self.assertIn("second", str(raised.exception))

    def test_source_order_puts_main_first_unless_files_overrides_it(self):
        files = {"a.h": "", "main.cpp": "int main() {}\n", "z.cpp": ""}
        with ExampleDir(files=files) as example:
            self.assertEqual([s.name for s in example.load().sources], ["main.cpp", "a.h", "z.cpp"])
        with ExampleDir(MINIMAL_LESSON + 'files = ["z.cpp"]\n', files) as example:
            self.assertEqual([s.name for s in example.load().sources], ["z.cpp", "a.h", "main.cpp"])


class SiteConfigTest(unittest.TestCase):
    def test_adsense_is_optional_and_validated(self):
        config = (WEBSITE / "site.toml").read_text(encoding="utf-8").split("[adsense]")[0]
        client = 'client = "ca-pub-0123456789012345"\n'
        valid = [
            ("", ""),
            ("[adsense]\nenabled = false\n" + client, ""),
            ("[adsense]\nenabled = true\n" + client, "ca-pub-0123456789012345"),
        ]
        invalid = [
            ("[adsense]\nenabled = 1\n" + client, "true or false"),
            ('[adsense]\nenabled = true\nclient = "pub-0123456789012345"\n', "publisher ID"),
            ("[adsense]\nenabled = true\n", "missing required key 'client'"),
            ("[adsense]\nenabled = true\nslot = 1\n" + client, "unknown key"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "site.toml"
            for table, expected in valid:
                with self.subTest(table=table):
                    path.write_text(config + table, encoding="utf-8")
                    self.assertEqual(load_site_config(path).adsense_client, expected)
            for table, message in invalid:
                with self.subTest(table=table):
                    path.write_text(config + table, encoding="utf-8")
                    with self.assertRaisesRegex(LessonError, message):
                        load_site_config(path)

    def test_category_ids_must_be_unique_lowercase_words(self):
        config = (WEBSITE / "site.toml").read_text(encoding="utf-8")
        for categories, message in (('["oop", "Data Structures"]', "lowercase"), ('["oop", "oop"]', "unique")):
            with self.subTest(categories=categories), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "site.toml"
                path.write_text(
                    re.sub(r"(?m)^categories = .*$", f"categories = {categories}", config), encoding="utf-8"
                )
                with self.assertRaisesRegex(LessonError, message):
                    load_site_config(path)


class MakefileFlagsTest(unittest.TestCase):
    def test_reads_additions_and_ignores_comments(self):
        makefile = (
            "CXXFLAGS += -pthread -DX=1\n# CXXFLAGS += -O3\nLDLIBS += -ltbb # parallel STL\nCXXFLAGS := ignored\n"
        )
        self.assertEqual(parse_makefile_flags(makefile), (("-pthread", "-DX=1"), ("-ltbb",)))


class AmalgamateTest(unittest.TestCase):
    def test_local_headers_are_inlined_once_and_main_comes_last(self):
        files = {
            "main.cpp": '#include <cstdio>\n#include "a.h"\n#include "b.h"\nint main() { return f() + g(); }\n',
            "a.h": "#pragma once\nint f();\n",
            "b.h": '#pragma once\n#include "a.h"\ninline int g() { return 1; }\n',
            "a.cpp": '#include "a.h"\nint f() { return 0; }\n',
        }
        with ExampleDir(files=files) as example:
            source = amalgamate(example.load())
        self.assertEqual(source.count("int f();"), 1)
        self.assertNotIn('\n#include "', source)
        self.assertLess(source.index("int f() { return 0; }"), source.index("int main()"))
        self.assertIn("#include <cstdio>", source)

    def test_single_file_example_is_unchanged(self):
        with ExampleDir(files={"main.cpp": "int main() { return 0; }\n"}) as example:
            self.assertEqual(amalgamate(example.load()), "int main() { return 0; }\n")

    def test_unknown_libraries_need_a_mapping(self):
        with (
            ExampleDir(makefile="LDLIBS += -lfmt\n") as example,
            self.assertRaisesRegex(LessonError, "no Compiler Explorer library for '-lfmt'"),
        ):
            compiler_explorer_url(example.load(), CONFIG.compiler_explorer)


class CaptureOutputTest(unittest.TestCase):
    def make_binary(self, example: ExampleDir, script: str) -> None:
        binary = example.path / "example"
        binary.write_text("#!/bin/sh\n" + script)
        binary.chmod(0o755)

    def test_output_merges_stdout_and_stderr_and_passes_arguments(self):
        with ExampleDir(MINIMAL_LESSON + 'args = ["a b", "c"]\n') as example:
            self.make_binary(example, 'echo "out:$1|$2"\necho err >&2\n')
            self.assertEqual(capture_output(example.load(), timeout=10), "out:a b|c\nerr\n")

    def test_failing_or_missing_binary_is_an_error(self):
        with ExampleDir() as example:
            with self.assertRaisesRegex(LessonError, "not found"):
                capture_output(example.load(), timeout=10)
            self.make_binary(example, "echo broken\nexit 3\n")
            with self.assertRaisesRegex(LessonError, "status 3"):
                capture_output(example.load(), timeout=10)

    def test_slow_binary_times_out(self):
        with ExampleDir() as example:
            self.make_binary(example, "exec sleep 5\n")
            with self.assertRaisesRegex(LessonError, "timed out"):
                capture_output(example.load(), timeout=0.2)


if __name__ == "__main__":
    unittest.main()
